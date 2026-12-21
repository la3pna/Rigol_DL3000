"""Run an input-off CC sweep on a DL3031A. Changes range and level."""
import argparse
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import socket
import time

import read_cal_lan as lan

POINTS = [(6, 0), (6, 1), (6, 5), (60, 1), (60, 5)]
LEVEL = ':SOUR:CURR:LEV:IMM'
RANGE = ':SOUR:CURR:RANG'


def sweep(io, delay, report):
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
    guard(prepare=True)
    original = float(io(RANGE+'?'))
    if original not in (6, 60):
        raise ValueError('Unexpected initial range')
    report['initial_range_A'] = int(original)
    report['initial_level_A'] = io(LEVEL+'?')
    active = int(original)
    for r, level in POINTS:
        print(f'Range {r} A, setpoint {level} A', flush=True)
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
        io(f'{LEVEL} {level}')
        time.sleep(delay)
        verify(r, level)
        values = {q: lan.parse(q, io(q)) for q in (*lan.CODES, lan.PAIR, lan.SINGLE, *lan.RANGES)}
        verify(r, level)
        report['samples'].append(dict(utc=datetime.now(timezone.utc).isoformat(),
                                      range_A=r, set_point=level, values=values))
        print('ADC', values[lan.CODES[0]], 'DAC', values[lan.CODES[1]])
    io(f'{LEVEL} 0')
    time.sleep(delay)
    verify(active, 0)
    if original != active:
        io(f'{RANGE} {int(original)}')
        time.sleep(delay)
        verify(original, 0)
    report['complete'] = True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('host')
    parser.add_argument('--delay', type=float, default=3, help='Seconds after each change')
    parser.add_argument('--port', type=int, default=5555)
    args = parser.parse_args()
    if not math.isfinite(args.delay) or not 0.5 <= args.delay <= 300:
        parser.error('Delay must be 0.5 to 300 seconds')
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
                sweep(io, args.delay, report)
        except (OSError, ValueError, KeyboardInterrupt) as exc:
            report['error'] = str(exc) or 'Interrupted'
            raise SystemExit(f"Stopped: {report['error']}. Check range and level before enabling input.")
        finally:
            json.dump(report, log, indent=2)
    print('Done. Input OFF, setpoint 0 A, original range restored.')


if __name__ == '__main__':
    main()
