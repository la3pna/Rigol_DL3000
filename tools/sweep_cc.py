"""Run an input-off CC sweep on a DL3031A. Changes range and level."""
import argparse
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import socket
import time

import read_cal_lan as lan
from cc_refine import plan

POINTS = [(6, 0), (6, 1), (6, 5), (60, 1), (60, 5)]
# Use integer milliamps to avoid cumulative floating-point step errors.
COMMON_MA = (0, 1, 2, 3, 4, 5, 10, 14, 15, 20, 28, 29, 30, 50, 100, 250,
             500, 1000, 2000, 3000, 4000, 5000, 5900, 5990, 5999, 6000)
HIGH_MA = (6001, 6010, 6100, 7500, 10000, 15000, 20000, 25000, 30000,
           35000, 40000, 45000, 50000, 55000, 59000, 59999, 60000)
DETAILED = ([(6, m / 1000) for m in COMMON_MA] +
            [(60, m / 1000) for m in COMMON_MA + HIGH_MA] +
            [(60, 30), (60, 6), (60, 1), (60, 0),
             (6, 6), (6, 1), (6, 0)])
LEVEL = ':SOUR:CURR:LEV:IMM'
RANGE = ':SOUR:CURR:RANG'


def summarize(samples):
    """Compare cached DAC values with the earlier 1 A to 5 A slope."""
    result = {}
    for r in (6, 60):
        points = [s for s in samples if s['range_A'] == r]
        if not points:
            continue
        errors = [s['values'][lan.CODES[1]][0] - 1035 * s['set_point'] for s in points]
        peak = max(range(len(points)), key=lambda i: abs(errors[i]))
        result[str(r)] = dict(count=len(points), peak_at_A=points[peak]['set_point'],
                              signed_peak_counts=round(errors[peak], 4))
    return result


def sweep(io, delay, report, detailed=False, prior=None):
    def guard(prepare=False):
        for q, expected in [(':SOUR:INP:STAT?', ('0', 'OFF')),
                            (':SOUR:TRAN:STAT?', ('0', 'OFF')),
                            (':SOUR:FUNC:MODE?', ('FIX', 'FIXED', 'WAV', 'WAVE'))]:
            value = io(q)
            if value.upper() not in expected:
                raise ValueError(f'{q} returned {value!r}. Require input and transient OFF, no LIST or battery mode')
        if prepare and value.upper() in ('WAV', 'WAVE'):
            # v1.05 reports WAV for every mode except LIST and BATT.
            io(':SOUR:FUNC CURR')
            time.sleep(delay)
            return guard()
        function = io(':SOUR:FUNC?')
        if function.upper() not in ('CC', 'CURR', 'CURRENT'):
            raise ValueError(f'Expected CC, received {function!r}')

    def verify(r, level):
        guard()
        actual = [float(io(RANGE+'?')), float(io(LEVEL+'?'))]
        if actual != [r, level]:
            raise ValueError(f'Expected range and level {[r, level]}, received {actual}')

    identity = lan.parse(lan.ID, io(lan.ID))
    if identity.split(',')[1].strip().upper() != 'DL3031A':
        raise ValueError('Expected DL3031A')
    report['identity'] = identity
    points = DETAILED if detailed else POINTS
    if prior is not None:
        if prior.get('identity') != identity:
            raise ValueError('Previous capture identity does not match the connected instrument')
        points = plan(prior)
        report['prior_samples'] = prior.get('prior_samples', []) + prior['samples']
    guard(prepare=True)
    original = float(io(RANGE+'?'))
    if original not in (6, 60):
        raise ValueError('Unexpected initial range')
    report['initial_range_A'] = int(original)
    report['initial_level_A'] = io(LEVEL+'?')
    active = int(original)
    report['planned_points'] = len(points)
    for index, (r, level) in enumerate(points, 1):
        print(f'[{index}/{len(points)}] Range {r} A, setpoint {level} A', flush=True)
        if active != r:
            guard()
            io(f'{LEVEL} 0')
            time.sleep(delay)
            verify(active, 0)
            io(f'{RANGE} {r}')
            time.sleep(delay)
            verify(r, 0)
            active = r
        guard()
        if float(io(RANGE+'?')) != r or not 0 <= level <= r:
            raise ValueError('Range changed or setpoint outside range')
        io(f'{LEVEL} {level}')
        time.sleep(delay)
        verify(r, level)
        values = {q: lan.parse(q, io(q)) for q in (*lan.CODES, lan.PAIR, lan.SINGLE, *lan.RANGES)}
        verify(r, level)
        report['samples'].append(dict(utc=datetime.now(timezone.utc).isoformat(),
                                      range_A=r, set_point=level, values=values,
                                      dac_delta_counts=round(values[lan.CODES[1]][0] - 1035 * level, 4)))
        print('ADC', values[lan.CODES[0]], 'DAC', values[lan.CODES[1]])
    io(f'{LEVEL} 0')
    time.sleep(delay)
    verify(active, 0)
    if original != active:
        io(f'{RANGE} {int(original)}')
        time.sleep(delay)
        verify(original, 0)
    report['dac_reference_1035_counts_per_A'] = summarize(report['samples'])
    report['complete'] = True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('host')
    profile = parser.add_mutually_exclusive_group()
    profile.add_argument('--refine', type=Path, metavar='JSON',
                         help='Refine a completed sweep up to 60 A. Disconnect the source first.')
    profile.add_argument('--detailed', action='store_true',
                        help='Program up to 60 A with input OFF. Disconnect the source first.')
    parser.add_argument('--delay', type=float, default=3, help='Seconds after each change')
    parser.add_argument('--port', type=int, default=5555)
    args = parser.parse_args()
    if not math.isfinite(args.delay) or not 0.5 <= args.delay <= 300:
        parser.error('Delay must be 0.5 to 300 seconds')
    prior = None
    if args.refine:
        try:
            prior = json.loads(args.refine.read_text(encoding='utf8'))
            plan(prior, verbose=False)
        except (OSError, ValueError, KeyError, TypeError, AttributeError, IndexError) as exc:
            parser.error(f'Invalid prior sweep: {exc}')
    path = Path(datetime.now(timezone.utc).strftime('cc_%Y%m%dT%H%M%S%fZ.json'))
    report = dict(complete=False, delay_s=args.delay, samples=[], traffic=[])
    print('Log:', path)
    with path.open('x', encoding='utf8') as log:
        try:
            with socket.create_connection((args.host, args.port), 5) as sock, sock.makefile('rb') as stream:
                def io(command):
                    event = dict(utc=datetime.now(timezone.utc).isoformat(), command=command)
                    report['traffic'].append(event)
                    sock.sendall((command+'\r\n').encode('ascii'))
                    if command.split(maxsplit=1)[0].endswith('?'):
                        raw = stream.readline(4097)
                        if len(raw) > 4096 or not raw.endswith(b'\n'):
                            raise ValueError(f'Invalid reply to {command}')
                        event['reply'] = raw.decode('ascii').strip()
                        return event['reply']
                sweep(io, args.delay, report, args.detailed, prior)
        except (OSError, ValueError, KeyboardInterrupt) as exc:
            report['error'] = str(exc) or 'Interrupted'
            raise SystemExit(f"Stopped: {report['error']}. Check range and level before enabling input.")
        finally:
            json.dump(report, log, indent=2)
    for r, stats in report['dac_reference_1035_counts_per_A'].items():
        print(f"{r} A range: largest deviation from 1035 counts/A "
              f"{stats['signed_peak_counts']:+g} counts at {stats['peak_at_A']} A")
    print('Done. Input OFF, setpoint 0 A, original range restored.')


if __name__ == '__main__':
    main()
