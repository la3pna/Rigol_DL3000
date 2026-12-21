import unittest
import sweep_cc as cc


class SweepTest(unittest.TestCase):
    def setUp(self):
        self.state = {'*IDN?': 'RIGOL,DL3031A,TEST,1.05', ':SOUR:INP:STAT?': 'OFF',
                      ':SOUR:FUNC:MODE?': 'FIX', ':SOUR:FUNC?': 'CC',
                      cc.RANGE+'?': '60', cc.LEVEL+'?': '2', cc.lan.PAIR: '3,4',
                      cc.lan.SINGLE: '3', **dict.fromkeys(cc.lan.CODES, '123456,0'),
                      **dict.fromkeys(cc.lan.RANGES, 'HIGH')}
        self.writes = []
        self.report = {'samples': []}

    def io(self, command):
        if command in self.state:
            return self.state[command]
        key, value = command.split()
        self.assertIn(key, (cc.LEVEL, cc.RANGE))
        self.writes.append(command)
        self.state[key+'?'] = value

    def test_sequence(self):
        for initial in ('6', '60'):
            self.state[cc.RANGE+'?'] = initial
            report = {'samples': []}
            cc.sweep(self.io, 0, report)
            self.assertEqual([(s['range_A'], s['set_point']) for s in report['samples']], cc.POINTS)
            self.assertEqual(self.state[cc.RANGE+'?'], initial)
            self.assertEqual(self.state[cc.LEVEL+'?'], '0')
            self.assertTrue(report['complete'])

    def test_on(self):
        self.state[':SOUR:INP:STAT?'] = '1'
        self.assertRaises(ValueError, cc.sweep, self.io, 0, self.report)
        self.assertFalse(self.writes)

    def test_ignored_range(self):
        def ignore(cmd):
            if not cmd.startswith(cc.RANGE+' '):
                return self.io(cmd)
        self.assertRaises(ValueError, cc.sweep, ignore, 0, self.report)
        self.assertEqual(self.writes, [cc.LEVEL+' 0'])


if __name__ == '__main__':
    unittest.main()
