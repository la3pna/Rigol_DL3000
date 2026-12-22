"""Series-connected HP3457A current measurement. --run enables BOTH CH1 and load."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
from statistics import mean, pstdev
import time

from bench_adc import Meter, tcp, supply_link, utc, number, require_off, OUT
from read_adc import STATE, VOLTAGE, CURRENT
import read_cal_lan as lan

LEVEL = ':SOUR:CURR:LEV:IMM'
RANGE = ':SOUR:CURR:RANG'
INPUT = ':SOUR:INP:STAT'
POINTS_MA = (0, 1, 2, 5, 10, 15, 20, 25, 30, 40, 50, 60, 75, 100)


def bench(supply, load, hp, args, log):
    def traced(name, link):
        def send(cmd):
            event = dict(utc=utc(), instrument=name, command=cmd)
            log.setdefault('traffic', []).append(event)
            event['reply'] = link(cmd)
            return event['reply']
        return send

    dp, dl = traced('DP', supply), traced('DL', load)

    def state(reply, on):
        if not on:
            require_off(reply)
        elif reply.upper() not in ('ON', '1'):
            raise ValueError(f'Expected ON, got {reply!r}')

    def check_load(on, level):
        state(dl(STATE), on)
        require_off(dl(':SOUR:TRAN:STAT?'))
        require_off(dl(':SOUR:INP:SHOR:STAT?'))
        if dl(':SOUR:FUNC?').upper() != 'CC' or dl(':SOUR:FUNC:MODE?').upper() not in ('FIX', 'FIXED', 'WAV'):
            raise ValueError('Require ordinary CC mode')
        if number(dl(RANGE+'?')) != 6 or number(dl(LEVEL+'?')) != level:
            raise ValueError('Expected 6 A range and requested setpoint')

    def check_supply(on):
        state(dp(OUT), on)
        fields = dp(':APPL? CH1').split(',')
        if len(fields) == 3 and fields[0].strip().upper().startswith('CH1:'):
            fields = fields[1:]
        if len(fields) != 2 or number(fields[0]) != 5 or number(fields[1]) != .15:
            raise ValueError('CH1 must read back 5 V and 150 mA')

    def amps():
        value = number(hp.read('TRIG SGL'))
        if not -.002 <= value <= .115:
            raise ValueError(f'Unexpected meter current {value} A')
        return value

    ids = [dp('*IDN?'), lan.parse(lan.ID, dl(lan.ID)), hp.read('ID?')]
    log['identity'] = ids
    print(*ids, sep='\n')
    for reply, model in zip(ids, ('DP832A', 'DL3031A')):
        fields = reply.upper().split(',')
        if len(fields) < 2 or 'RIGOL' not in fields[0] or fields[1].strip() != model:
            raise ValueError('Unexpected instrument identity')
    if '3457A' not in ids[2].upper().replace(' ', ''):
        raise ValueError('Expected HP3457A')
    require_off(dp(OUT))
    for ch in (1, 2):
        require_off(dp(f':OUTP:TRAC? CH{ch}'))
    require_off(dl(STATE))
    require_off(dl(':SOUR:TRAN:STAT?'))
    require_off(dl(':SOUR:INP:SHOR:STAT?'))
    if dl(':SOUR:FUNC?').upper() != 'CC' or number(dl(LEVEL+'?')) != 0:
        raise ValueError('Start in CC at 0 A')
    if dl(':SOUR:FUNC:MODE?').upper() not in ('FIX', 'FIXED', 'WAV'):
        raise ValueError('Start in ordinary CC mode')
    for cmd in ('TRIG HOLD', 'DCI 0.3', 'NPLC 10', 'TRIG HOLD'):
        hp.write(cmd)
    error = number(hp.read('ERR?'))
    if error:
        raise ValueError(f'HP error {error}')
    log['zero_A'] = amps()
    print('HP initial current (A):', log['zero_A'])
    if abs(log['zero_A']) > .001:
        raise ValueError('Check meter zero and wiring')
    if not args.run:
        print('Preflight passed. Series wiring cannot be verified with power off.')
        return
    try:
        require_off(dp(OUT))
        require_off(dl(STATE))
        dl(RANGE+' 6')
        time.sleep(.5)
        check_load(False, 0)
        dp(':APPL CH1,5,0.15')
        check_supply(False)
        dp(':OUTP CH1,ON')
        time.sleep(args.delay)
        check_supply(True)
        check_load(False, 0)
        log['open_V'] = number(dl(VOLTAGE))
        if not 4.5 <= log['open_V'] <= 5.5 or abs(amps()) > .001:
            raise ValueError('Expected about 5 V at load and negligible current before enabling')
        dl(INPUT+' ON')
        previous = 0
        for ma in POINTS_MA:
            if ma > args.max_ma:
                break
            target = ma / 1000
            if ma:
                check_load(True, previous)
                dl(f'{LEVEL} {target:.3f}')
            time.sleep(args.delay)
            check_supply(True)
            check_load(True, target)
            rows = []
            for _ in range(args.count):
                state(dl(STATE), True)
                ref = amps()
                before = lan.parse(lan.CODES[0], dl(lan.CODES[0]))
                current = number(dl(CURRENT))
                voltage = number(dl(VOLTAGE))
                after = lan.parse(lan.CODES[0], dl(lan.CODES[0]))
                dac = lan.parse(lan.CODES[1], dl(lan.CODES[1]))
                row = dict(utc=utc(), set_point=target, reference_A=ref, current_A=current,
                           voltage_V=voltage, before_CV=before, after_CV=after, dac_CV=dac,
                           same_C=before[0] == after[0], delta_A=current-ref)
                log['samples'].append(row)
                rows.append(row)
                if not 3.5 <= voltage <= 5.5 or abs(ref-target) > .003 + .05*target:
                    raise ValueError('Voltage or reference current outside expected limits')
            summary = dict(set_point=target, mean_reference_A=mean(r['reference_A'] for r in rows),
                           mean_delta_A=mean(r['delta_A'] for r in rows),
                           adc_mean=mean(r['before_CV'][0] for r in rows),
                           adc_sd=pstdev(r['before_CV'][0] for r in rows))
            log.setdefault('summary', []).append(summary)
            print(f"{ma} mA: HP {summary['mean_reference_A']*1000:.5f} mA, "
                  f"DL-HP {summary['mean_delta_A']*1e6:+.2f} uA", flush=True)
            previous = target
    finally:
        errors = []
        for link, command in ((dp, ':OUTP CH1,OFF'), (dl, INPUT+' OFF')):
            try:
                link(command)
            except Exception as exc:
                errors.append(str(exc))
        for link, query, reset in ((dp, OUT, ':APPL CH1,0,0.15'), (dl, STATE, LEVEL+' 0')):
            try:
                require_off(link(query))
                link(reset)
            except Exception as exc:
                errors.append(str(exc))
        log['cleanup_errors'] = errors
        log['off_verified'] = not errors
        if errors:
            print('Check BOTH outputs manually:', errors)
    if not log['off_verified']:
        raise ValueError('Shutdown not verified')


def main():
    import serial
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dp', default='192.168.1.46')
    parser.add_argument('--dl', default='192.168.1.186')
    parser.add_argument('--port', default='COM3')
    parser.add_argument('--addr', type=int, choices=range(31), default=22)
    parser.add_argument('--vxi11', action='store_true')
    parser.add_argument('--run', action='store_true')
    parser.add_argument('--max-ma', type=int, choices=(10, 50, 100), default=100)
    parser.add_argument('--delay', type=float, default=3)
    parser.add_argument('--count', type=int, default=5)
    args = parser.parse_args()
    args.auto_read = True
    if not 1 <= args.delay <= 60 or not 1 <= args.count <= 100:
        parser.error('Invalid delay or count')
    path = Path(datetime.now(timezone.utc).strftime('current_%Y%m%dT%H%M%S%fZ.json'))
    print('Log:', path)
    log = dict(settings=vars(args), complete=False, samples=[])
    with path.open('x', encoding='utf8') as out:
        try:
            with serial.Serial(args.port, 115200, timeout=5, write_timeout=3) as port:
                time.sleep(2)
                hp = Meter(port, args.addr, log)
                with tcp(args.dl, 5555) as dl, supply_link(args) as dp:
                    bench(dp, dl, hp, args, log)
            log['complete'] = True
        except (Exception, KeyboardInterrupt) as exc:
            log['error'] = str(exc) or 'Interrupted'
            raise SystemExit(f"Stopped: {log['error']}. Verify CH1 and load OFF manually.")
        finally:
            json.dump(log, out, indent=2, allow_nan=False)


if __name__ == '__main__':
    main()
