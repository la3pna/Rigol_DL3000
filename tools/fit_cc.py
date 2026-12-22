"""Offline candidate CC coefficients and last-batch validation. No device writes."""
import argparse
from fractions import Fraction as F
import json
import struct
from pathlib import Path

from analyze_cc import segments
from cc_refine import pivotal_levels

SCALE = 65535 / F('63.37877')


def levels(samples):
    result = {}
    for s in samples:
        if s['range_A'] != 60:
            continue
        x = F(str(s['set_point']))
        y = s['values'][':DEB:DAC:COD? BOTH'][0]
        if result.setdefault(x, y) != y:
            raise ValueError(f'Inconsistent DAC at {x} A')
    return result


def fit(data, scale=SCALE):
    points = sorted(data.items())
    model = []
    for left, right, lo, hi in segments(points):
        if lo is None or lo + hi <= 0:
            raise ValueError('Cannot infer a positive slope for this segment')
        m = (lo + hi) / 2
        offsets = [y - m*x for x, y in points if left <= x <= right]
        c = (max(offsets) + min(offsets) + 1) / 2
        model.append((left, right, scale/m, -c/m))
    return model


def predict(model, x):
    for i, (left, right, a, b) in enumerate(model):
        if i == len(model)-1 or x <= (right + model[i+1][0])/2:
            return int(SCALE * (x-b) / a)


def binary32(value):
    return struct.unpack('<f', struct.pack('<f', float(value)))[0]


def sensitivity(points, margin):
    """Minimum pieces if code y permits [y-margin, y+1+margin)."""
    if margin < 0:
        raise ValueError('Expected a nonnegative margin')
    width = 1 + 2 * F(margin)
    # Normalize to unit-width bins. The intercept absorbs the common shift.
    normalized = [(x, (y - F(margin)) / width) for x, y in points]
    return sum(1 for _ in segments(normalized))


def diagnostics(model, levels):
    """Test arithmetic sensitivity and identify levels supporting the piece count."""
    points = sorted(levels.items())
    print('Minimum pieces by hypothetical margin (counts per side):',
          {e: sensitivity(points, F(e)) for e in ('0', '0.0001', '0.01', '0.05', '0.1')})
    pivotal = [float(x) for x in pivotal_levels(points, len(model))]
    print('Levels reducing minimum piece count when omitted (A):', pivotal)
    errors = []
    for left, right, a, b in model:
        for x, y in points:
            if left <= x <= right:
                delta = binary32(binary32(x) - binary32(b))
                code = int((binary32(delta / binary32(a)) / 63.37877) * 65535) & 0xffff
                if code != y:
                    errors.append((float(x), code-y))
    print('Binary32 replay misses (A, predicted minus observed):', errors)


def analyze(d):
    if not d['complete']:
        raise ValueError('Incomplete capture')
    prior = d.get('prior_samples', [])
    old = levels(prior)
    all_levels = levels(prior + d['samples'])
    if not all_levels:
        raise ValueError('No 60 A data')
    if old:
        previous = fit(old)
        unseen = sorted(all_levels.keys() - old.keys())
        errors = [(float(x), predict(previous, x)-all_levels[x]) for x in unseen]
        misses = [(x, e) for x, e in errors if e]
        print(f'New levels matched: {len(errors)-len(misses)}/{len(errors)}')
        print('Misses (A, predicted minus observed):', misses)
    model = fit(all_levels)
    print('Candidate only: first A, last A, a, b (A)')
    for row in model:
        print(*(f'{float(v):.12g}' for v in row))
    if any(predict(model, x) != y for x, y in all_levels.items()):
        raise ValueError('Fit failed replay')
    print('In-sample matches:', len(all_levels))
    diagnostics(model, all_levels)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('capture', type=Path)
    analyze(json.loads(parser.parse_args().capture.read_text(encoding='utf8')))
