"""Plan the next input-off batch using all minimum-piece partitions."""
from fractions import Fraction
from analyze_cc import segments


def partitions(points):
    """Return minimum piece count, number of optimal fits and possible cut indices."""
    n = len(points)
    # For each end, find the earliest feasible start. Removing left points
    # preserves feasibility, so every later start is feasible too.
    starts = []
    # bounds[i] covers pairs starting at i up to the current end.
    bounds = [None] * n
    for end, (u, v) in enumerate(points):
        low = high = None
        first = end
        for i in range(end - 1, -1, -1):
            x, y = points[i]
            lo = Fraction(v - y - 1, u - x)
            hi = Fraction(v - y + 1, u - x)
            if bounds[i] is not None:
                a, b = bounds[i]
                lo, hi = max(a, lo), min(b, hi)
            bounds[i] = lo, hi
            low = lo if low is None else max(low, lo)
            high = hi if high is None else min(high, hi)
            # An infeasible start stays infeasible as the end advances.
            if low >= high:
                break
            first = i
        starts.append(first)
    cost, ways, parents = [0], [1], [[]]
    for end, first in enumerate(starts, 1):
        best = min(cost[first:end])
        choices = [i for i in range(first, end) if cost[i] == best]
        parents.append(choices)
        ways.append(sum(ways[i] for i in choices))
        cost.append(best + 1)
    cuts = {}
    todo = {n}
    seen = set()
    while todo:
        end = todo.pop()
        seen.add(end)
        for i in parents[end]:
            if i:
                cuts.setdefault(cost[i], set()).add(i)
                if i not in seen:
                    todo.add(i)
    return cost[n], ways[n], cuts


def pivotal_levels(points, count):
    """Return levels whose removal reduces the minimum affine piece count."""
    return [x for i, (x, _) in enumerate(points)
            if len(list(segments(points[:i] + points[i+1:]))) < count]


def neighbors(anchors, known):
    """Probe both sides of influential levels on the 1 mA grid."""
    result = set()
    for step in (1, 2, 5, 10, 20):
        for x in sorted(anchors):
            pair = {x - step, x + step}
            if min(pair) > 0 and max(pair) < 60000:
                if len(result | (pair - known)) > 10:
                    continue
                result.update(pair - known)
                if len(result) >= 10:
                    return result
    return result


def unique_gap_probes(points, cuts, limit=12):
    """Fill narrow unanimous cut gaps first, bisect larger ones."""
    gaps = sorted((points[i][0] - points[i-1][0], points[i-1][0])
                  for indices in cuts.values() if len(indices) == 1 for i in indices)
    result = set()
    for width, start in gaps:
        if len(result) >= limit:
            break
        if width - 1 <= limit - len(result):
            result.update(range(start + 1, start + width))
        else:
            result.add(start + width // 2)
    return result


def plan(data, verbose=True):
    if not data.get('complete') or not data.get('identity'):
        raise ValueError('A complete identified DL3031A sweep is required')
    codes = {}
    for s in data.get('prior_samples', []) + data['samples']:
        if s['range_A'] != 60:
            continue
        ma = Fraction(str(s['set_point'])) * 1000
        code = s['values'][':DEB:DAC:COD? BOTH'][0]
        if ma.denominator != 1 or not 0 <= ma <= 60000 or type(code) is not int or not 0 <= code <= 65535:
            raise ValueError('Invalid level or code')
        if codes.setdefault(int(ma), code) != code:
            raise ValueError(f'Conflicting DAC codes at {ma} mA')
    if not {0, 60000}.issubset(codes):
        raise ValueError('Run --detailed first to cover 0 and 60 A')
    points = sorted(codes.items())
    count, ways, cuts = partitions(points)
    if verbose:
        print(f'60 A: {len(points)} levels, {count} pieces, {ways} minimum partitions')
    gaps = set()
    for k, indices in sorted(cuts.items()):
        intervals = [(points[i-1][0], points[i][0]) for i in sorted(indices)]
        gaps.update(intervals)
        if verbose:
            print(f'Cut {k} candidate gaps (mA):', intervals)
    # Prioritize possible boundaries, then check wide interiors for missed curvature.
    all_gaps = [(a[0], b[0]) for a, b in zip(points, points[1:])]
    rational = [(Fraction(x), y) for x, y in points]
    selected = {int(x) for x in pivotal_levels(rational, count) if 0 < x < 60000}
    selected = set(sorted(selected)[:8])
    if verbose:
        print('Repeat influential levels (mA):', sorted(selected))
    selected.update(neighbors(selected, set(codes)))
    selected.update(unique_gap_probes(points, cuts))
    for a, b in sorted(all_gaps, key=lambda g: (g not in gaps, g[0]-g[1])):
        if b-a >= 2:
            selected.add((a+b)//2)
        if len(selected) >= 32:
            break
    return [(60, x/1000) for x in [0, *sorted(selected), 60000, 0]]
