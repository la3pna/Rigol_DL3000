from fractions import Fraction
from itertools import product
import unittest

from analyze_cc import segments
from cc_refine import partitions, plan
import sweep_cc as cc


class Refinement(unittest.TestCase):
    def test_exhaustive(self):
        for codes in product(range(3), repeat=5):
            points = list(zip(map(Fraction, range(5)), codes))
            valid = []
            for mask in range(16):
                edges = [0] + [i for i in range(1, 5) if mask & (1 << (i-1))] + [5]
                if all(len(list(segments(points[a:b]))) == 1 for a, b in zip(edges, edges[1:])):
                    valid.append(edges)
            size = min(map(len, valid))
            best = [v for v in valid if len(v) == size]
            cuts = {k: {v[k] for v in best} for k in range(1, size-1)}
            self.assertEqual(partitions(points), (size-1, len(best), cuts))

    def setUp(self):
        self.data = dict(complete=True, identity='RIGOL,DL3031A,TEST,1.05',
                         samples=[dict(range_A=60, set_point=x, values={cc.lan.CODES[1]: [x, 0]})
                                  for x in (0, 30, 60)])

    def test_unique_gaps(self):
        from cc_refine import unique_gap_probes
        points = [(x, 0) for x in (56, 62, 177, 180, 181, 500)]
        cuts = {1: {1}, 2: {2, 3}, 3: {3}, 4: {4}, 5: {5}}
        self.assertEqual(unique_gap_probes(points, cuts),
                         {57, 58, 59, 60, 61, 178, 179, 340})

    def test_neighbors(self):
        from cc_refine import neighbors
        self.assertEqual(neighbors({175}, {175, 174}),
                         {155, 165, 170, 173, 176, 177, 180, 185, 195})
        levels = neighbors({1, 59999, 100, 200, 300, 400, 500, 600}, {101})
        self.assertLessEqual(len(levels), 10)
        self.assertTrue(all(0 < x < 60000 and x != 101 for x in levels))

    def test_batch(self):
        self.assertEqual(plan(self.data, False), [(60, x) for x in (0, 15, 45, 60, 0)])

    def test_conflict(self):
        self.data['prior_samples'] = [dict(range_A=60, set_point=30, values={cc.lan.CODES[1]: [40, 0]})]
        self.assertRaises(ValueError, plan, self.data)

    def test_wrong_device(self):
        def query(cmd):
            self.assertEqual(cmd, '*IDN?')
            return 'RIGOL,DL3031A,OTHER,1.05'
        self.assertRaises(ValueError, cc.sweep, query, 0, {}, prior=self.data)
