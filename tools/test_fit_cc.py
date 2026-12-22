import unittest
from fractions import Fraction as F
from fit_cc import sensitivity


class SensitivityTests(unittest.TestCase):
    def test_open_endpoint(self):
        # Equal outer codes below 1 cannot average to a middle code >= 1.
        points = [(F(0), 0), (F(1), 1), (F(2), 0)]
        self.assertEqual(sensitivity(points, 0), 2)
        self.assertEqual(sensitivity(points, F('0.0001')), 1)
        self.assertRaises(ValueError, sensitivity, points, -1)

    def test_constant_slope(self):
        points = [(F(x), 2*x + 3) for x in range(8)]
        self.assertEqual(sensitivity(points, 0), 1)
