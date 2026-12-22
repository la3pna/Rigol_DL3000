import unittest
from types import SimpleNamespace
from unittest.mock import patch
import bench_current as c


class Current(unittest.TestCase):
    def setUp(self):
        self.args = SimpleNamespace(run=True, count=5, max_ma=100, delay=0)
        self.log = {'samples': []}
        self.writes = []
        self.data = {c.STATE:'0', c.OUT:'OFF', c.RANGE+'?':'60', c.LEVEL+'?':'0',
                     ':SOUR:TRAN:STAT?':'0', ':SOUR:INP:SHOR:STAT?':'0',
                     ':SOUR:FUNC?':'CC', ':SOUR:FUNC:MODE?':'WAV',
                     ':OUTP:TRAC? CH1':'OFF', ':OUTP:TRAC? CH2':'OFF',
                     c.VOLTAGE:'5', c.lan.CODES[0]:'123,456', c.lan.CODES[1]:'1,2'}

    def dp(self, cmd):
        if cmd == '*IDN?':
            return 'RIGOL,DP832A,TEST,1'
        if '?' in cmd:
            return self.data[cmd]
        self.writes.append(cmd)
        if cmd.startswith(':APPL'):
            self.data[':APPL? CH1'] = cmd.split(' ')[1].replace('CH1','CH1:30V/3A')
        else:
            self.data[c.OUT] = cmd.split(',')[1]

    def dl(self, cmd):
        if cmd == '*IDN?':
            return 'RIGOL,DL3031A,TEST,1'
        if cmd == c.CURRENT:
            return self.data[c.LEVEL+'?']
        if '?' in cmd:
            return self.data[cmd]
        self.writes.append(cmd)
        key, value = cmd.split()
        self.data[key+'?'] = value

    def write(self, cmd):
        pass

    def read(self, cmd):
        if cmd == 'ID?':
            return 'HP3457A'
        if cmd == 'ERR?':
            return '0'
        return self.data[c.LEVEL+'?']

    def execute(self):
        with patch.object(c.time, 'sleep'):
            c.bench(self.dp, self.dl, self, self.args, self.log)

    def test_preflight(self):
        self.args.run = False
        self.execute()
        self.assertFalse(self.writes)

    def test_sweep(self):
        self.execute()
        self.assertEqual(len(self.log['samples']), 70)
        self.assertEqual(self.log['samples'][-1]['set_point'], .1)
        self.assertTrue(self.log['off_verified'])
        self.assertEqual(self.data[c.STATE], 'OFF')
        self.assertEqual(self.data[c.OUT], 'OFF')

    def test_open_circuit(self):
        self.data[c.VOLTAGE] = '0'
        self.assertRaises(ValueError, self.execute)
        self.assertNotIn(c.INPUT+' ON', self.writes)
        self.assertTrue(self.log['off_verified'])

    def test_short(self):
        self.data[':SOUR:INP:SHOR:STAT?'] = '1'
        self.assertRaises(ValueError, self.execute)
        self.assertFalse(self.writes)

    def test_link_failure(self):
        original = self.dp
        def fail(cmd):
            if self.data[c.OUT] == 'ON' and self.data[c.STATE] == 'ON':
                raise TimeoutError('supply timeout')
            return original(cmd)
        self.dp = fail
        self.assertRaises(TimeoutError, self.execute)
        self.assertEqual(self.data[c.STATE], 'OFF')
        self.assertFalse(self.log['off_verified'])
