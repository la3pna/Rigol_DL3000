"""Compare cached voltage DAC codes with an endpoint line and the firmware scale."""
import argparse
from fractions import Fraction
import json
from pathlib import Path
from analyze_cc import segments
from fit_cc import fit, binary32


def candidate(codes, r):
    return fit(codes, 65535 * (150 // r) / Fraction('155.523397'))


def replay(model, x, r):
    for i, (_, right, a, b) in enumerate(model):
        if i == len(model)-1 or x <= (right + model[i+1][0])/2:
            delta = binary32(binary32(x) - binary32(b))
            u = binary32(delta / binary32(a))
            scaled = binary32(max(0, u) * (150 // r))
            return int(scaled / 155.523397 * 65535) & 0xffff



def analyze(data, reference=None):
    if not data.get('complete'):
        raise ValueError('Incomplete capture')
    if reference is not None and (not reference.get('complete') or
                                  reference['identity'] != data['identity']):
        raise ValueError('Expected a complete reference from the same instrument')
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
        try:
            if reference is not None:
                old = {}
                for s in reference['samples']:
                    if s['range_V'] == r:
                        x = Fraction(str(s['set_point']))
                        y = s['values'][':DEB:DAC:COD? BOTH'][1]
                        if old.setdefault(x, y) != y:
                            raise ValueError('Conflicting reference codes')
                previous = candidate(old, r)
                unseen = sorted(codes.keys() - old.keys())
                errors = [replay(previous, x, r)-codes[x] for x in unseen]
                print('Shared level mismatches:', sum(codes[x] != old[x] for x in codes.keys() & old.keys()))
                print('Unseen exact / total:', errors.count(0), '/', len(errors),
                      'peak absolute error:', max(map(abs, errors), default=None))
            model = candidate(codes, r)
        except ValueError as exc:
            print('Fit unavailable:', exc)
            continue
        print('Candidate span (V), a, b (V)')
        for row in model:
            print(*(f'{float(z):.10g}' for z in row))
        print('Binary32 replay misses:', [(float(x), replay(model, x, r)-y)
                                         for x, y in codes.items() if replay(model, x, r) != y])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('capture', type=Path)
    parser.add_argument('--reference', type=Path)
    args = parser.parse_args()
    data = json.loads(args.capture.read_text(encoding='utf8'))
    reference = json.loads(args.reference.read_text(encoding='utf8')) if args.reference else None
    analyze(data, reference)
    if reference:
        print('Combined fit including reference samples')
        analyze(dict(data, samples=reference['samples'] + data['samples']))
