import unittest
import sweep_cv as cv


class TestCV(unittest.TestCase):
    def setUp(self):
        self.state = {'*IDN?': 'RIGOL,DL3031A,TEST,1.05', ':SOUR:INP:STAT?': '0',
                      ':SOUR:TRAN:STAT?': '0', ':SOUR:FUNC:MODE?': 'WAV',
                      ':SOUR:FUNC?': 'CC', cv.CURRENT: '0.0000',
                      cv.RANGE+'?': '150', cv.LEVEL+'?': '1',
                      **dict.fromkeys(cv.lan.CODES, '123,456')}
        self.writes = []

    def io(self, cmd):
        if cmd in self.state:
            return self.state[cmd]
        key, value = cmd.split()
        self.writes.append(cmd)
        self.assertIn(key, (cv.LEVEL, cv.RANGE, ':SOUR:FUNC'))
        if key == ':SOUR:FUNC':
            value = {'VOLT': 'CV', 'CURR': 'CC'}[value]
        if key == cv.RANGE:
            self.assertEqual(float(self.state[cv.LEVEL+'?']), 0)
        self.state[key+'?'] = value

    def test_both_ranges(self):
        for initial in ('15', '150'):
            self.state[cv.RANGE+'?'] = initial
            report = {'samples': []}
            cv.sweep(self.io, 0, report)
            self.assertTrue(report['complete'])
            self.assertEqual(len(report['samples']), 27)
            self.assertEqual(self.state[cv.RANGE+'?'], initial)
            self.assertEqual(self.state[':SOUR:FUNC?'], 'CC')
            self.assertEqual(self.state[cv.LEVEL+'?'], '0')

    def test_detailed(self):
        report = {'samples': []}
        cv.sweep(self.io, 0, report, detailed=True)
        for r, levels in cv.detailed_points().items():
            seen = [s['set_point'] for s in report['samples'] if s['range_V'] == r]
            self.assertEqual(seen, levels)
            self.assertTrue(set(cv.POINTS[r]).issubset(seen))
            self.assertEqual(seen[-3:], [r/2, 1, 0])
            self.assertEqual(max(seen), r)
        self.assertTrue(report['complete'])

    def test_validation(self):
        report = {'samples': []}
        cv.sweep(self.io, 0, report, validate=True)
        for r, levels in cv.validation_points().items():
            self.assertEqual(set(levels) & set(cv.detailed_points()[r]), {0, r})
            self.assertEqual(levels[-2:], [r, 0])
            self.assertEqual([s['set_point'] for s in report['samples'] if s['range_V'] == r], levels)
        self.assertEqual(len(report['samples']), 76)
        self.assertTrue(report['complete'])

    def test_blocked(self):
        for key in (cv.CURRENT, ':SOUR:INP:STAT?', ':SOUR:TRAN:STAT?'):
            self.state[key] = '1'
            self.assertRaises(ValueError, cv.sweep, self.io, 0, {})
            self.assertFalse(self.writes)
            self.state[key] = '0'

    def test_range_ignored(self):
        def ignore(cmd):
            if cmd != cv.RANGE+' 15':
                return self.io(cmd)
        self.assertRaises(ValueError, cv.sweep, ignore, 0, {})
        self.assertEqual(self.writes, [':SOUR:FUNC VOLT', cv.LEVEL+' 0'])
