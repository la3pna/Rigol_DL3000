"""Offline DL3000 CC/CV DAC replay from a calibration record and complete sweep logs."""
import argparse
import json
import math
from pathlib import Path

from dl3000_read import calibration, f32, select


def profile(cal):
    result = {}
    for name, g in cal['groups'].items():
        triples = list(zip(g['a'], g['b'], g['t']))
        result[name] = dict(slots=len(triples),
                            identity_slots=triples.count((1, 0, 0)),
                            nonzero_thresholds=sum(t != 0 for t in g['t']),
                            distinct_lines=len(set(zip(g['a'], g['b']))))
    return result


def replay(cal, logs):
    if cal['control']:
        raise ValueError('Expected correction enabled')
    result = {}
    for path in logs:
        data = json.loads(path.read_text(encoding='utf-8-sig'))
        if not data.get('complete') or not data.get('samples'):
            raise ValueError(f'Incomplete or empty sweep in {path}')
        for row in data['samples']:
            cv = 'range_V' in row
            if cv == ('range_A' in row):
                raise ValueError('Expected one range per sample')
            r = row['range_V' if cv else 'range_A']
            x = f32(row['set_point'])
            if r not in ((15, 150) if cv else (6, 60)) or not 0 <= x <= r:
                raise ValueError('Invalid range or level')
            actual = row['values'][':DEB:DAC:COD? BOTH'][int(cv)]
            if type(actual) is not int or not 0 <= actual <= 65535:
                raise ValueError('Invalid DAC code')
            name = f'V_set_{int(r)}' if cv else 'I_set'
            g = cal['groups'][name]
            i = select(x, g['t'])
            u = f32(f32(x - g['b'][i]) / g['a'][i])
            if not math.isfinite(u) or (not cv and u < 0):
                raise ValueError('Unsupported corrected level')
            scaled = f32(max(0, u) * (150 // r)) if cv else u
            predicted = int(scaled / (155.523397 if cv else 63.37877) * 65535) & 65535
            key = f'{r} V' if cv else f'{r} A'
            group = result.setdefault(key, dict(table=name, samples=0, mismatches=0,
                                                 peak_counts=0, slots=[]))
            group['samples'] += 1
            group['mismatches'] += predicted != actual
            group['peak_counts'] = max(group['peak_counts'], abs(predicted - actual))
            if i not in group['slots']:
                group['slots'].append(i)
                group['slots'].sort()
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('record', type=Path)
    parser.add_argument('logs', type=Path, nargs='*')
    args = parser.parse_args()
    try:
        cal = calibration(args.record.read_bytes())
        results = replay(cal, args.logs)
    except (OSError, ValueError, KeyError, TypeError, ArithmeticError, IndexError) as exc:
        parser.error(str(exc))
    print(json.dumps(dict(profile=profile(cal), sweeps=results), indent=2))
    return int(any(g['mismatches'] for g in results.values()))


if __name__ == '__main__':
    raise SystemExit(main())
