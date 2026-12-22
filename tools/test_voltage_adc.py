import unittest
from fit_voltage_adc import threshold_bits


class ThresholdTests(unittest.TestCase):
    def test_adjacent(self):
        self.assertEqual(threshold_bits(1446091, 1446092), range(0x41AB9E33, 0x41AB9E3B))

    def test_conflict(self):
        self.assertRaises(ValueError, threshold_bits, 10, 10)
