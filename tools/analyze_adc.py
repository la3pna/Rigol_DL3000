"""Summarize one or more read_adc logs without treating paired reads as independent."""
import argparse
import json
from pathlib import Path
from statistics import mean, stdev


def summarize(data):
    rows = data['samples']
    if not data.get('complete') or not rows:
        raise ValueError('Expected a complete nonempty ADC capture')
    for i, key in enumerate(('current_A', 'voltage_V')):
        before = [row['before_CV'][i] for row in rows]
        after = [row['after_CV'][i] for row in rows]
        values = [row[key] for row in rows]
        changed = sum(a != b for a, b in zip(before, after))
        sd = f'{stdev(before):.3f}' if len(rows) > 1 else 'n/a'
        print(f'{key}: first codes {min(before)}..{max(before)}, mean {mean(before):.3f}, '
              f'sample SD {sd}, changed pairs {changed}/{len(rows)}, '
              f'fetch {min(values)}..{max(values)}')
        if i == 1 and data.get('reference_V') is not None:
            print(f"Mean fetch minus reference: {mean(values)-data['reference_V']:+.6f} V")


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('logs', nargs='+', type=Path)
    for path in parser.parse_args().logs:
        print(path)
        summarize(json.loads(path.read_text(encoding='utf8')))
