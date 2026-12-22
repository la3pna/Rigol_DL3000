"""Compare cached voltage DAC codes with an endpoint line and the firmware scale."""
import argparse
from fractions import Fraction
import json
from pathlib import Path
from analyze_cc import segments


def analyze(data):
    if not data.get('complete'):
        raise ValueError('Incomplete capture')
    groups = {15: {}, 150: {}}
    for sample in data['samples']:
        r = sample['range_V']
        x = Fraction(str(sample['set_point']))
        y = sample['values'][':DEB:DAC:COD? BOTH'][1]
        if r not in groups or not 0 <= x <= r or type(y) is not int or not 0 <= y <= 65535:
            raise ValueError('Invalid voltage sample')
        groups[r].setdefault(x, set()).add(y)
    for r, group in groups.items():
        if not {0, r}.issubset(group):
            raise ValueError('Missing endpoint')
        conflicts = [float(x) for x, codes in group.items() if len(codes) > 1]
        if conflicts:
            print(f'{r} V: conflicting repeats at {conflicts}, skipping fit')
            continue
        codes = {x: next(iter(y)) for x, y in group.items()}
        slope = (codes[r] - codes[0]) / r
        nominal = 65535 / 155.523397 * (150 / r)
        residual = {x: y - codes[0] - slope * float(x) for x, y in codes.items()}
        peak = max(residual, key=lambda x: abs(residual[x]))
        print(f'{r} V: {len(codes)} levels, zero {codes[0]}, full scale {codes[r]}')
        print(f'Endpoint slope {slope:.6f} counts/V, uncorrected {nominal:.6f}')
        print(f'Peak endpoint residual {residual[peak]:+.3f} counts at {float(peak)} V')
        print('Minimum independent affine pieces:', len(list(segments(sorted(codes.items())))))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('capture', type=Path)
    analyze(json.loads(parser.parse_args().capture.read_text(encoding='utf8')))
