import unittest
import sweep_cc as cc


class SweepTest(unittest.TestCase):
    def setUp(self):
        self.state = {'*IDN?': 'RIGOL,DL3031A,TEST,1.05', ':SOUR:INP:STAT?': 'OFF',
                      ':SOUR:TRAN:STAT?': '0', ':SOUR:FUNC:MODE?': 'FIX', ':SOUR:FUNC?': 'CC',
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

    def test_wav(self):
        self.state[':SOUR:FUNC:MODE?'] = 'WAV'
        self.state[':SOUR:FUNC?'] = 'CV'
        def select(cmd):
            if cmd == ':SOUR:FUNC CURR':
                self.writes.append(cmd)
                self.state[':SOUR:FUNC?'] = 'CC'
                return
            return self.io(cmd)
        cc.sweep(select, 0, self.report)
        self.assertEqual(self.writes.count(':SOUR:FUNC CURR'), 1)
        self.assertTrue(self.report['complete'])

    def test_blocked_modes(self):
        for q, value in [(':SOUR:FUNC:MODE?', 'LIST'), (':SOUR:FUNC:MODE?', 'BATT'),
                         (':SOUR:TRAN:STAT?', '1')]:
            self.state[':SOUR:FUNC:MODE?'] = 'WAV'
            self.state[q] = value
            self.assertRaises(ValueError, cc.sweep, self.io, 0, self.report)
            self.assertFalse(self.writes)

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
