"""Input-off DL3031A voltage DAC experiment. Disconnect source first."""
import argparse
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import socket
import time

import read_cal_lan as lan

RANGE = ':SOUR:VOLT:RANG'
LEVEL = ':SOUR:VOLT:LEV:IMM'
CURRENT = ':SOUR:CURR:LEV:IMM?'
COMMON = (0, 0.01, 0.1, 0.5, 1, 2, 5, 10, 14, 15)
POINTS = {15: COMMON, 150: COMMON + (20, 30, 50, 75, 100, 125, 150)}


def detailed_points():
    # Sample equal fractions of each range and retain the original checks.
    result = {}
    for r, levels in POINTS.items():
        grid = {r * k / 30 for k in range(31)}
        result[r] = sorted(grid.union(levels, (0.02, 0.05, 0.2, 0.25, 0.75))) + [r/2, 1, 0]
    return result


def validation_points():
    result = {}
    for r, levels in detailed_points().items():
        grid = sorted(set(levels))
        mids = [round((x+y)/2, 3) for x, y in zip(grid, grid[1:])]
        if r == 150:
            mids = [x for x in mids if round(x * 1000) % 10 == 0]
        result[r] = [0, *mids, r, 0]
    return result


def sweep(io, delay, report, detailed=False, validate=False):
    def guard(mode):
        for q, allowed in [(':SOUR:INP:STAT?', ('0', 'OFF')),
                           (':SOUR:TRAN:STAT?', ('0', 'OFF')),
                           (':SOUR:FUNC:MODE?', ('FIX', 'FIXED', 'WAV', 'WAVE')),
                           (':SOUR:FUNC?', (mode,))]:
            value = io(q)
            if value.upper() not in allowed:
                raise ValueError(f'{q} returned {value!r}, expected {allowed}')

    def change(cmd, mode='CV'):
        guard(mode)
        io(cmd)
        time.sleep(delay)
        guard('CC' if cmd == ':SOUR:FUNC CURR' else 'CV')

    def verify(r, level):
        actual = float(io(RANGE+'?')), float(io(LEVEL+'?'))
        if actual != (r, level):
            raise ValueError(f'Expected {(r, level)} V, received {actual}')

    identity = lan.parse(lan.ID, io(lan.ID))
    if identity.split(',')[1].strip().upper() != 'DL3031A':
        raise ValueError('Expected DL3031A')
    report['identity'] = identity
    guard('CC')
    if float(io(CURRENT)) != 0:
        raise ValueError('Start in CC at 0 A')
    change(':SOUR:FUNC VOLT', 'CC')
    original = float(io(RANGE+'?'))
    if original not in POINTS:
        raise ValueError(f'Unexpected CV range {original}')
    active = int(original)
    report['initial_range_V'] = active
    report['initial_level_V'] = io(LEVEL+'?')

    def select(r):
        nonlocal active
        change(f'{LEVEL} 0')
        verify(active, 0)
        if active != r:
            change(f'{RANGE} {r}')
            verify(r, 0)
            active = r

    profile = detailed_points() if detailed else POINTS
    if validate:
        profile = validation_points()
    for r, levels in profile.items():
        select(r)
        for index, level in enumerate(levels):
            print(f'Range {r} V, setpoint {level} V', flush=True)
            if index:
                if float(io(RANGE+'?')) != r:
                    raise ValueError('Unexpected voltage range change')
                change(f'{LEVEL} {level}')
            verify(r, level)
            values = {q: lan.parse(q, io(q)) for q in lan.CODES}
            guard('CV')
            verify(r, level)
            report['samples'].append(dict(utc=datetime.now(timezone.utc).isoformat(),
                                          range_V=r, set_point=level, values=values))
            print('ADC', values[lan.CODES[0]], 'DAC', values[lan.CODES[1]])
    select(int(original))
    change(':SOUR:FUNC CURR')
    if float(io(CURRENT)) != 0:
        raise ValueError('Check CC level before connecting a source')
    report['complete'] = True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('host')
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument('--validate', action='store_true', help='Measure midpoints between detailed levels')
    modes.add_argument('--detailed', action='store_true', help='Add matched fractions and descending checks')
    parser.add_argument('--delay', type=float, default=3)
    parser.add_argument('--port', type=int, default=5555)
    args = parser.parse_args()
    if not math.isfinite(args.delay) or not 0.5 <= args.delay <= 300:
        parser.error('Delay must be 0.5 to 300 seconds')
    path = Path(datetime.now(timezone.utc).strftime('cv_%Y%m%dT%H%M%S%fZ.json'))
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
                sweep(io, args.delay, report, args.detailed, args.validate)
        except (OSError, ValueError, KeyboardInterrupt) as exc:
            report['error'] = str(exc) or 'Interrupted'
            raise SystemExit(f"Stopped: {report['error']}. Check range and level before enabling input.")
        finally:
            json.dump(report, log, indent=2)
    print('Done. Input OFF, CC at 0 A. CV level cleared.')


if __name__ == '__main__':
    main()
