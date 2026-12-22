"""DL3031A input-off voltage comparison. Only --run energizes DP832A CH1."""
import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import json
import math
from pathlib import Path
from statistics import mean, pstdev
import socket
import time

import read_cal_lan as lan
from read_adc import STATE, VOLTAGE, CURRENT

OUT = ':OUTP? CH1'
V = ':SOUR1:VOLT'
I = ':SOUR1:CURR'
POINTS = (0, .05, .1, .2, .5, 1, 2, 5, 10, 12, 14, 15, 16, 20, 25, 30)


def utc():
    return datetime.now(timezone.utc).isoformat()


def number(reply):
    value = float(reply)
    if not math.isfinite(value) or abs(value) > 1000:
        raise ValueError(f'Invalid reading {reply!r}')
    return value


@contextmanager
def tcp(host, port):
    with socket.create_connection((host, port), 5) as sock, sock.makefile('rb') as stream:
        def send(cmd):
            sock.sendall((cmd+'\r\n').encode('ascii'))
            if '?' in cmd:
                raw = stream.readline(4097)
                if len(raw) > 4096 or not raw.endswith(b'\n'):
                    raise ValueError(f'Incomplete reply to {cmd}')
                return raw.decode('ascii').strip()
        yield send


@contextmanager
def supply_link(args):
    if not args.vxi11:
        with tcp(args.dp, 5555) as send:
            yield send
        return
    import vxi11
    device = vxi11.Instrument(args.dp)
    device.timeout = 5
    try:
        yield lambda cmd: device.ask(cmd).strip() if '?' in cmd else device.write(cmd)
    finally:
        device.close()


class Meter:
    def __init__(self, port, address, log):
        self.port = port
        self.log = log
        self.automatic = log.get("settings", {}).get("auto_read", True)
        for attempt in range(2):
            port.reset_input_buffer()
            self.write('++ver')
            try:
                version = self.line('Prologix ++ver')
                break
            except TimeoutError:
                if attempt:
                    raise
                print('Retrying adapter identification...')
        log['adapter'] = version
        if 'PROLOGIX' not in version.upper():
            raise ValueError(f'Expected Prologix, got {version!r}')
        print(version)
        for cmd in ('++mode 1', '++auto 0', '++eoi 1',
                    '++eos 0' if self.automatic else '++eos 2',
                    '++eot_enable 0', '++read_tmo_ms 3000', f'++addr {address}'):
            self.write(cmd)
        self.write('++addr')
        if self.line('Prologix ++addr').split()[0:1] != [str(address)]:
            raise ValueError('GPIB address mismatch')

    def write(self, command):
        self.port.write((command+'\r\n').encode('ascii'))

    def line(self, stage):
        print('Reading', stage, flush=True)
        event = dict(utc=utc(), stage=stage)
        self.log.setdefault('serial_reads', []).append(event)
        raw = self.port.read_until(b'\n', 512)
        event['raw'] = repr(raw)
        if not raw:
            raise TimeoutError(f'{stage}: no serial data')
        if not raw.endswith(b'\n'):
            raise ValueError(f'{stage}: incomplete reply: {raw!r}')
        return raw.decode('ascii').strip()

    def check_meter(self, address):
        self.write(f'++spoll {address}')
        try:
            status = self.line(f'GPIB serial poll {address}')
            self.log['poll_reply'] = status
            print('Serial poll reply:', repr(status))
        except TimeoutError:
            print('No serial poll reply. Trying ID? separately.')
        try:
            identity = self.read('ID?')
        except TimeoutError:
            if self.automatic:
                raise
            print('Trying CR LF and automatic read')
            identity = self.auto_read('ID?')
        print('Meter reply:', repr(identity))
        if '3457A' not in identity.upper().replace(' ', ''):
            raise ValueError('Expected HP3457A')
        self.log['meter_identity'] = identity

    def auto_read(self, command):
        self.write('++eos 0')
        self.write('++auto 1')
        try:
            self.write(command)
            return self.line(f'HP3457A auto {command}')
        finally:
            self.write('++auto 0')
            if not self.automatic:
                self.write('++eos 2')

    def read(self, command):
        if self.automatic:
            return self.auto_read(command)
        self.write(command)
        self.write('++read 10')
        return self.line(f'HP3457A {command}')


def require_off(value):
    if value.upper() not in ('OFF', '0'):
        raise ValueError(f'Expected OFF, got {value!r}')


def bench(link, dl, hp, args, log):
    def dp(cmd):
        event = dict(utc=utc(), command=cmd)
        log.setdefault('supply_traffic', []).append(event)
        try:
            event['reply'] = link(cmd)
            return event['reply']
        except Exception as exc:
            event['error'] = str(exc)
            raise OSError(f'DP832A {cmd}: {exc}') from exc

    def apply(level):
        dp(f':APPL CH1,{level},0.05')


    def guard():
        require_off(dl(STATE))

    def verify(level):
        guard()
        fields = dp(':APPL? CH1').split(',')
        if len(fields) == 3 and fields[0].strip().upper().startswith('CH1:'):
            fields = fields[1:]
        if len(fields) != 2 or abs(number(fields[0])-level) > .0005 or abs(number(fields[1])-.05) > .0005:
            raise ValueError('CH1 voltage or current limit readback mismatch')

    supply = dp('*IDN?')
    if len(supply.split(',')) < 2 or supply.split(',')[1].strip().upper() != 'DP832A':
        raise ValueError(f'Unexpected supply: {supply}')
    load = lan.parse(lan.ID, dl(lan.ID))
    if load.split(',')[1].strip().upper() != 'DL3031A':
        raise ValueError(f'Unexpected load: {load}')
    guard()
    require_off(dp(OUT))
    for ch in (1, 2):
        require_off(dp(f':OUTP:TRAC? CH{ch}'))
    meter = hp.read('ID?')
    if '3457A' not in meter.upper().replace(' ', ''):
        raise ValueError(f'Unexpected meter: {meter!r}')
    log['identity'] = [supply, load, meter]
    print(*log['identity'], sep='\n')
    for cmd in ('TRIG HOLD', 'DCV 30', 'NPLC 10', 'TRIG HOLD'):
        hp.write(cmd)
    log['meter_error'] = number(hp.read('ERR?'))
    if log['meter_error'] != 0:
        raise ValueError(f"HP3457A ERR? returned {log['meter_error']:g} during setup")
    initial = number(hp.read('TRIG SGL'))
    print('Initial HP reading:', initial, 'V')
    log['initial_V'] = initial
    if abs(initial) > .1:
        raise ValueError('Unexpected voltage with CH1 off')
    if getattr(args, 'check_ch1', False):
        require_off(dp(OUT))
        apply(0)
        verify(0)
        require_off(dp(OUT))
        log['off_verified'] = True
        print('CH1 verified OFF, 0 V and 50 mA')
        return
    if not args.run:
        print('Connection check passed. CH1 remains OFF.')
        return
    require_off(dp(OUT))
    try:
        apply(0)
        verify(0)
        dp(':OUTP CH1,ON')
        levels = POINTS
        if getattr(args, 'transition', False):
            levels = (0, 5, 10, 12, *(k/2 for k in range(28, 61)), 25, 20, 16, 14)
        if getattr(args, 'boundaries', False):
            up = [k/20 for start in (390, 470) for k in range(start, start+11)]
            levels = [0, 10, *up, 24.1, *reversed(up)]
        if getattr(args, 'fine', False):
            up = [mv/1000 for start in (19950, 23800) for mv in range(start, start+51, 5)]
            levels = [0, 10, *up, 23.9, *reversed(up)]
        if getattr(args, 'millivolt', False):
            up = [mv/1000 for start in (19969, 23824) for mv in range(start, start+8)]
            levels = [0, 10, *up, 23.84, *reversed(up)]
        if getattr(args, 'dwell', False):
            levels = (19.972, 23.825, 23.826, 19.972)
        for level in levels:
            if level > args.max_v:
                break
            guard()
            apply(level)
            time.sleep(args.delay)
            verify(level)
            if dp(OUT).upper() not in ('1', 'ON'):
                raise ValueError('CH1 is not enabled')
            rows = []
            for _ in range(args.count):
                guard()
                ref = number(hp.read('TRIG SGL'))
                if abs(ref-level) > .1 + .01*level:
                    raise ValueError(f'HP measured {ref} V at {level} V setpoint. Check wiring.')
                before = lan.parse(lan.CODES[0], dl(lan.CODES[0]))
                volts = number(dl(VOLTAGE))
                amps = number(dl(CURRENT))
                after = lan.parse(lan.CODES[0], dl(lan.CODES[0]))
                guard()
                row = dict(utc=utc(), set_point=level, reference_V=ref, voltage_V=volts,
                           current_A=amps, before_CV=before, after_CV=after,
                           delta_V=volts-ref, same_V=before[1] == after[1])
                log['samples'].append(row)
                rows.append(row)
                print(f'{level:g} V  HP {ref:.7f}  DL {volts:.6f}  ADC {before[1]} -> {after[1]}', flush=True)
                if abs(volts-ref) > .2 + .02*level:
                    raise ValueError('Unexpected DL voltage. Check wiring.')
            stats = dict(set_point=level, mean_reference_V=mean(r['reference_V'] for r in rows),
                         mean_delta_V=mean(r['delta_V'] for r in rows),
                         adc_mean=mean(r['before_CV'][1] for r in rows),
                         adc_sd=pstdev(r['before_CV'][1] for r in rows),
                         changed_pairs=sum(not r['same_V'] for r in rows))
            log.setdefault('summary', []).append(stats)
            print(f"Mean DL minus HP: {1000*stats['mean_delta_V']:+.3f} mV")
    except BaseException as exc:
        log['primary_error'] = str(exc) or 'Interrupted'
        raise
    finally:
        print('Switching CH1 off', flush=True)
        try:
            dp(':OUTP CH1,OFF')
            require_off(dp(OUT))
            log['off_verified'] = True
            apply(0)
        except Exception as exc:
            log['cleanup_error'] = str(exc)
            print('Cleanup failed. Verify CH1 OFF manually:', exc)
            if 'primary_error' not in log:
                raise


def main():
    import serial
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--vxi11', action='store_true', help='Use python-vxi11 for DP832A')
    parser.add_argument('--dp', default='192.168.1.46')
    parser.add_argument('--dl', default='192.168.1.186')
    parser.add_argument('--port', default='COM3')
    parser.add_argument('--addr', type=int, choices=range(31), default=22)
    action = parser.add_mutually_exclusive_group()
    action.add_argument('--check-ch1', action='store_true', help='Set 0 V and 50 mA and verify with CH1 OFF')
    action.add_argument('--run', action='store_true')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--auto-read', action='store_true', default=True, help='Use CR LF and automatic HP reads (default)')
    mode.add_argument('--manual-read', action='store_false', dest='auto_read', help='Use LF and explicit ++read 10')
    action.add_argument('--meter-only', action='store_true', help='Poll the selected address and identify the meter without LAN')
    action.add_argument('--adapter-only', action='store_true',
                        help='Check adapter version and address without contacting instruments')
    action.add_argument('--list-ports', action='store_true', help='List serial ports without opening them')
    profile = parser.add_mutually_exclusive_group()
    profile.add_argument('--dwell', action='store_true', help='Repeat measurements at the observed voltage transitions, peak 23.826 V')
    profile.add_argument('--millivolt', action='store_true', help='Probe both narrow windows at 1 mV steps, peak 23.84 V')
    profile.add_argument('--fine', action='store_true', help='Probe both transitions at 5 mV intervals, peak 23.9 V')
    profile.add_argument('--boundaries', action='store_true', help='Probe 19.5–20 and 23.5–24 V in both directions, peak 24.1 V')
    profile.add_argument('--transition', action='store_true', help='Dense 14 to 30 V sweep with descending checks, requires --run --max-v 30')
    parser.add_argument('--max-v', type=int, choices=(5, 10, 30), default=10)
    parser.add_argument('--count', type=int, default=5)
    parser.add_argument('--delay', type=float, default=3)
    args = parser.parse_args()
    if (args.transition or args.boundaries or args.fine or args.millivolt or args.dwell) and (not args.run or args.max_v != 30):
        parser.error('Selected profile requires --run --max-v 30')
    if args.list_ports:
        from serial.tools import list_ports
        for item in list_ports.comports():
            print(item.device, item.description)
        return
    if not 1 <= args.count <= 100 or not 1 <= args.delay <= 60:
        parser.error('Use 1..100 readings and 1..60 seconds')
    path = Path(datetime.now(timezone.utc).strftime('bench_%Y%m%dT%H%M%S%fZ.json'))
    log = dict(complete=False, settings=vars(args), samples=[])
    print('Log:', path)
    with path.open('x', encoding='utf8') as out:
        try:
            with serial.Serial(args.port, 115200, timeout=5, write_timeout=3) as port:
                time.sleep(2)
                hp = Meter(port, args.addr, log)
                print(f'Adapter OK on {args.port}, selected address {args.addr}')
                if args.meter_only:
                    hp.check_meter(args.addr)
                elif not args.adapter_only:
                    with tcp(args.dl, 5555) as dl, supply_link(args) as dp:
                        bench(dp, dl, hp, args, log)
            log['complete'] = True
        except (OSError, ValueError, KeyboardInterrupt) as exc:
            log['error'] = str(exc) or 'Interrupted'
            warning = ' Verify CH1 OFF manually.' if args.run else ''
            raise SystemExit(f"Stopped: {log['error']}.{warning}")
        finally:
            json.dump(log, out, indent=2, allow_nan=False)


if __name__ == '__main__':
    main()
