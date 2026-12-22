"""Offline voltage fits for completed bench_adc sweeps. No instrument writes."""
import argparse
import json
from pathlib import Path
from statistics import mean


def fit(x, y):
    mid = mean(x)
    denom = sum((v-mid)**2 for v in x)
    if not denom:
        raise ValueError('Need distinct input levels')
    a = sum((u-mid)*(v-mean(y)) for u,v in zip(x,y))/denom
    b = mean(y)-a*mid
    return a, b, max(abs(a*u+b-v) for u,v in zip(x,y))


def compare(data, baseline):
    if not baseline.get('complete') or baseline.get('identity') != data.get('identity'):
        raise ValueError('Expected a completed baseline from the same instruments')
    rows = [r for r in baseline['samples'] if r['same_V']]
    a, b, _ = fit([r['before_CV'][1] for r in rows], [r['voltage_V'] for r in rows])
    print('Set V   DL minus baseline code model (uV)   matching pairs')
    from itertools import groupby
    for level, group in groupby(data['samples'], key=lambda r: r['set_point']):
        errors = [(r['voltage_V'] - (a*r['before_CV'][1]+b))*1e6 for r in group if r['same_V']]
        if errors:
            print(f'{level:5g}  {mean(errors):+12.3f}  {len(errors)}')
        else:
            print(f'{level:5g}  no matching pairs')


def analyze(data):
    if not data.get('complete') or not data.get('off_verified'):
        raise ValueError('Expected a completed run with CH1 verified OFF')
    groups = {}
    for row in data['samples']:
        groups.setdefault(row['set_point'], []).append(row)
    if len(groups) < 3:
        raise ValueError('Need at least three measured levels')
    codes, reference, load = [], [], []
    print('Set V   HP V        DL V       DL-HP mV    ADC mean     V pairs changed')
    for level, rows in sorted(groups.items()):
        codes.append(mean(r['before_CV'][1] for r in rows))
        reference.append(mean(r['reference_V'] for r in rows))
        load.append(mean(r['voltage_V'] for r in rows))
        changes = sum(r['before_CV'][1] != r['after_CV'][1] for r in rows)
        print(f'{level:5g}  {reference[-1]:10.6f}  {load[-1]:10.6f}  '
              f'{1000*(load[-1]-reference[-1]):9.4f}  {codes[-1]:11.2f}  {changes}/{len(rows)}')
    for name, y in [('HP', reference), ('DL', load)]:
        a,b,peak = fit(codes,y)
        if a <= 0:
            raise ValueError('Nonpositive slope, inspect range changes')
        print(f'{name}: {a*1e6:.8f} uV/count, zero code {-b/a:.4f}, peak residual {peak*1e6:.3f} uV')
    delta = [v-u for u,v in zip(reference,load)]
    a,b,peak = fit(reference,delta)
    print(f'DL-HP: {b*1e6:+.3f} uV and {a*1e6:+.3f} ppm, peak residual {peak*1e6:.3f} uV')
    errors = []
    for i,x in enumerate(codes):
        a,b,_ = fit(codes[:i]+codes[i+1:],reference[:i]+reference[i+1:])
        errors.append(a*x+b-reference[i])
    print(f'HP prediction, leave one level out: peak {max(map(abs,errors))*1e6:.3f} uV')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('log', type=Path)
    parser.add_argument('--baseline', type=Path)
    args = parser.parse_args()
    data = json.loads(args.log.read_text(encoding='utf8'))
    analyze(data)
    if args.baseline:
        compare(data, json.loads(args.baseline.read_text(encoding='utf8')))
