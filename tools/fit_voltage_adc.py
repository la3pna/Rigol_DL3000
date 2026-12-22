"""Fit the three observed DL3031A regions and classify a separate sweep."""
import argparse
import struct
import json
from pathlib import Path
from statistics import mean
from itertools import groupby
from analyze_bench import fit
from dl3000_read import f32, SCALE

V0_SCALE = SCALE[2] / 16777215


def stable(data):
    if not data.get('complete') or not data.get('off_verified'):
        raise ValueError('Expected a complete bench log with output verified OFF')
    return [r for r in data['samples'] if r['before_CV'][1] == r['after_CV'][1]]


def models(data):
    rows = stable(data)
    result = []
    for lo, hi in ((0, 19.5), (20, 23.5), (24, 30)):
        part = [r for r in rows if lo <= r['set_point'] <= hi]
        if len(set(r['set_point'] for r in part)) < 3:
            raise ValueError('Use the completed --transition run as the first file')
        a, b, peak = fit([r['before_CV'][1] for r in part], [r['voltage_V'] for r in part])
        print(f'{lo}..{hi} V: n={len(part)}, V = {a:.12g} q {b:+.10f}, peak {peak*1e6:.3f} uV')
        print(f'Conditional V0 coefficients: gain {a/V0_SCALE:.10f}, intercept {b:.10f}')
        result.append((a,b))
    return result


def threshold_bits(lo, hi):
    """Positive binary32 encodings satisfying x(lo) < threshold <= x(hi)."""
    if not 0 <= lo < hi:
        raise ValueError('Expected ordered nonnegative codes')
    def bits(q):
        return struct.unpack('<I', struct.pack('<f', q * V0_SCALE))[0]
    return range(bits(lo) + 1, bits(hi) + 1)


def classify(model, data):
    codes = {i: [] for i in range(1, len(model)+1)}
    print('Set V, HP mean V, branch numbers (0 = ambiguous), peak nearest residual uV')
    for level, group in groupby(stable(data), key=lambda r: r['set_point']):
        rows = list(group)
        labels, errors = [], []
        for row in rows:
            q = row['before_CV'][1]
            distances = [abs(row['voltage_V']-(a*q+b))*1e6 for a,b in model]
            matches = [i+1 for i,d in enumerate(distances) if d <= 5]
            labels.append(matches[0] if len(matches) == 1 else 0)
            if labels[-1]:
                codes[labels[-1]].append(q)
            errors.append(min(distances))
        print(level, round(mean(r['reference_V'] for r in rows), 7), labels, round(max(errors), 3))


    for i in range(1, len(model)):
        if codes[i] and codes[i+1]:
            lo, hi = max(codes[i]), min(codes[i+1])
            if lo < hi:
                print(f'Branches {i}/{i+1}: last lower code {lo}, first upper code {hi}')
                print(f'Possible first upper code: {lo+1} through {hi} (count: {hi-lo})')
                candidates = threshold_bits(lo, hi)
                if candidates:
                    print(f'Conditional V0 float32 thresholds: {len(candidates)} '
                          f'(0x{candidates[0]:08X} to 0x{candidates[-1]:08X})')
                mid = (lo+hi)/2
                a,b = model[i-1]
                c,d = model[i]
                print(f'Fitted correction change at gap midpoint: {1e6*((c-a)*mid+d-b):+.2f} uV')
                print(f'Assuming V0 and one common threshold: {f32(lo*V0_SCALE):.9f} < t <= {f32(hi*V0_SCALE):.9f}')
            else:
                print(f'Branches {i}/{i+1}: overlapping codes, no single threshold inferred')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('transition', type=Path)
    parser.add_argument('check', type=Path, nargs='*')
    args = parser.parse_args()
    training = json.loads(args.transition.read_text(encoding='utf8'))
    model = models(training)
    if args.check:
        pooled = []
        for path in args.check:
            check = json.loads(path.read_text(encoding='utf8'))
            if training['identity'] != check['identity']:
                parser.error('Instrument identity mismatch')
            pooled.extend(stable(check))
        classify(model, dict(complete=True, off_verified=True, samples=pooled))
