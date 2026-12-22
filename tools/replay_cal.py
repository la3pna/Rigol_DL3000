"""Replay stable high-range voltage samples offline and optionally export all slots."""
import argparse
import csv
import json
from collections import Counter
from pathlib import Path

from dl3000_read import SCALE, calibration, f32, select


def replay(cal, logs):
    g = cal['groups']['V0']
    counts = Counter()
    errors = []
    skipped = 0
    for log in logs:
        for row in json.loads(log.read_text(encoding='utf-8-sig'))['samples']:
            q = row['before_CV'][1]
            if q != row['after_CV'][1]:
                skipped += 1
                continue
            x = f32(q * (SCALE[2] / 16777215))
            i = select(x, g['t'])
            y = max(0.0, f32(f32(g['a'][i] * x) + g['b'][i]))
            errors.append(abs(y - row['voltage_V']))
            counts[i] += 1
    if not errors:
        raise ValueError('No stable samples')
    return dict(stable=len(errors), skipped=skipped, segments=dict(counts),
                peak_error_uV=max(errors)*1e6,
                within_half_uV=sum(e <= 0.500001e-6 for e in errors))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('record', type=Path)
    p.add_argument('logs', nargs='*', type=Path)
    p.add_argument('--csv', type=Path)
    args = p.parse_args()
    cal = calibration(args.record.read_bytes())
    if args.csv:
        with args.csv.open('x', newline='', encoding='utf-8') as f:
            writer = csv.writer(f)
            writer.writerow(['group', 'index', 'gain', 'intercept', 'threshold'])
            for name, g in cal['groups'].items():
                for i, values in enumerate(zip(g['a'], g['b'], g['t'])):
                    writer.writerow([name, i, *values])
    if args.logs:
        print(json.dumps(replay(cal, args.logs), indent=2))
    elif not args.csv:
        p.error('Provide high-range bench logs or --csv')


if __name__ == '__main__':
    main()
