"""Bound piecewise affine DAC models from a completed sweep_cc JSON capture."""
import argparse
from fractions import Fraction
import json
from pathlib import Path


def segments(points):
    """Longest feasible prefixes for y <= slope*x + intercept < y+1."""
    start = 0
    while start < len(points):
        low = high = None
        stop = start + 1
        while stop < len(points):
            x, y = points[stop]
            bounds = [((y-v-1)/(x-u), (y-v+1)/(x-u)) for u, v in points[start:stop]]
            lo = max(a for a, b in bounds)
            hi = min(b for a, b in bounds)
            if low is not None:
                lo, hi = max(low, lo), min(high, hi)
            if lo >= hi:
                break
            low, high = lo, hi
            stop += 1
        yield points[start][0], points[stop-1][0], low, high
        start = stop


def analyze(data):
    if not data.get('complete') or not data['samples']:
        raise ValueError('Expected a completed sweep')
    groups = {}
    for sample in data.get('prior_samples', []) + data['samples']:
        x = Fraction(str(sample['set_point']))
        y = sample['values'][':DEB:DAC:COD? BOTH'][0]
        groups.setdefault(sample['range_A'], {}).setdefault(x, set()).add(y)
    common = set.intersection(*(set(g) for g in groups.values()))
    pooled = {}
    for group in groups.values():
        for x, codes in group.items():
            pooled.setdefault(x, set()).update(codes)
    if len(groups) > 1:
        print('Shared levels:', len(common), 'with identical codes:',
              sum(len(pooled[x]) == 1 for x in common))
    for label, group in list(groups.items()) + [('Pooled', pooled)]:
        if any(len(v) != 1 for v in group.values()):
            print(label, 'conflicting codes at equal levels, skipping deterministic fit')
            continue
        points = sorted((x, next(iter(v))) for x, v in group.items())
        parts = list(segments(points))
        print(f'{label}: {len(points)} levels, minimum {len(parts)} independent affine pieces')
        for left, right, lo, hi in parts:
            slope = 'unconstrained' if lo is None else f'({float(lo):.6f}, {float(hi):.6f})'
            print(f'  {float(left):g} to {float(right):g} A, slope {slope} counts/A')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('capture', type=Path)
    args = parser.parse_args()
    data = json.loads(args.capture.read_text(encoding='utf8'))
    analyze(data)
    from cc_refine import plan
    try:
        print('Next batch (range, setpoint):', plan(data))
    except ValueError as exc:
        print('Refinement unavailable:', exc)
