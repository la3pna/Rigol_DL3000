import unittest
from types import SimpleNamespace
import bench_adc as b


class Bench(unittest.TestCase):
    def setUp(self):
        self.args = SimpleNamespace(run=True, count=2, delay=0, max_v=10)
        self.log = {'samples': []}
        self.state = {'*IDN?': 'RIGOL,DP832A,TEST,1', b.OUT: 'OFF',
                      ':OUTP:TRAC? CH1': 'OFF', ':OUTP:TRAC? CH2': 'OFF'}
        self.commands = []
        self.input = '0'
        self.identity = 'HP3457A'

    def dp(self, cmd):
        self.commands.append(cmd)
        if cmd.startswith(':APPL CH1,'):
            _, self.state[b.V+'?'], self.state[b.I+'?'] = cmd.split(',')
            return
        if cmd == ':APPL? CH1':
            return 'CH1:30V/3A,' + self.state[b.V+'?'] + ',' + self.state[b.I+'?']
        if '?' in cmd:
            return self.state[cmd]
        if cmd.startswith(':OUTP '):
            self.state[b.OUT] = cmd.split(',')[1]
        else:
            key, value = cmd.split()
            self.state[key+'?'] = value

    def dl(self, cmd):
        return {'*IDN?': 'RIGOL,DL3031A,T,1', b.STATE: self.input, b.CURRENT: '0',
                b.VOLTAGE: self.state.get(b.V+'?', '0'), b.lan.CODES[0]: '130000,99000'}[cmd]

    def write(self, cmd):
        pass

    def read(self, cmd):
        if cmd == 'ID?':
            return self.identity
        if cmd == 'ERR?':
            return '0'
        return self.state.get(b.V+'?', '0')

    def execute(self):
        b.bench(self.dp, self.dl, self, self.args, self.log)

    def test_sweep(self):
        self.execute()
        self.assertEqual(len(self.log['samples']), 18)
        self.assertEqual(self.log['samples'][-1]['set_point'], 10)
        self.assertTrue(self.log['off_verified'])
        self.assertEqual(self.state[b.V+'?'], '0')

    def test_dwell(self):
        self.args.dwell = True
        self.args.max_v = 30
        self.execute()
        self.assertEqual([r['set_point'] for r in self.log['summary']],
                         [19.972, 23.825, 23.826, 19.972])
        self.assertTrue(self.log['off_verified'])

    def test_millivolt(self):
        self.args.millivolt = True
        self.args.max_v = 30
        self.execute()
        v = [r['set_point'] for r in self.log['summary']]
        self.assertEqual(len(v), 35)
        self.assertEqual(v[2:18], v[19:][::-1])
        self.assertEqual(v[2:5], [19.969, 19.97, 19.971])
        self.assertEqual(max(v), 23.84)
        self.assertTrue(self.log['off_verified'])

    def test_fine(self):
        self.args.fine = True
        self.args.max_v = 30
        self.execute()
        v = [r['set_point'] for r in self.log['summary']]
        self.assertEqual(len(v), 47)
        self.assertEqual(v[2:24], v[25:][::-1])
        self.assertEqual(v[2:5], [19.95, 19.955, 19.96])
        self.assertEqual(v[21:25], [23.84, 23.845, 23.85, 23.9])
        self.assertTrue(self.log['off_verified'])

    def test_boundaries(self):
        self.args.boundaries = True
        self.args.max_v = 30
        self.execute()
        levels = [r['set_point'] for r in self.log['summary']]
        self.assertEqual(len(levels), 47)
        self.assertEqual(levels[2:24], levels[25:][::-1])
        self.assertEqual(max(levels), 24.1)
        self.assertTrue(self.log['off_verified'])

    def test_transition(self):
        self.args.transition = True
        self.args.max_v = 30
        self.execute()
        levels = [r['set_point'] for r in self.log['summary']]
        self.assertEqual(len(levels), 41)
        self.assertEqual(levels[-5:], [30, 25, 20, 16, 14])
        self.assertEqual(max(levels), 30)
        self.assertTrue(self.log['off_verified'])

    def test_off_check(self):
        self.args.check_ch1 = True
        self.args.run = False
        self.execute()
        self.assertNotIn(':OUTP CH1,ON', self.commands)
        self.assertTrue(self.log['off_verified'])

    def test_timeout(self):
        def fail(cmd):
            if cmd == ':APPL? CH1':
                raise TimeoutError('timeout')
            if cmd == ':OUTP CH1,OFF':
                raise OSError('cleanup')
            return self.dp(cmd)
        self.assertRaisesRegex(OSError, 'APPL', b.bench, fail, self.dl, self, self.args, self.log)
        self.assertIn('cleanup', self.log['cleanup_error'])
        self.assertNotIn(':OUTP CH1,ON', self.commands)

    def test_check(self):
        self.args.run = False
        self.execute()
        self.assertTrue(all('?' in c for c in self.commands))

    def test_block(self):
        self.input = '1'
        self.assertRaises(ValueError, self.execute)
        self.input = '0'
        self.identity = 'other'
        self.assertRaises(ValueError, self.execute)
        self.assertTrue(all('?' in c for c in self.commands))

    def test_interrupt(self):
        def interrupt(cmd):
            if self.state[b.OUT] == 'ON':
                raise KeyboardInterrupt
            return Bench.read(self, cmd)
        self.read = interrupt
        self.assertRaises(KeyboardInterrupt, self.execute)
        self.assertTrue(self.log['off_verified'])

    def test_wrong_voltage(self):
        self.read = lambda cmd: self.identity if cmd == 'ID?' else '0'
        self.assertRaises(ValueError, self.execute)
        self.assertEqual(self.state[b.OUT], 'OFF')


class SerialTests(unittest.TestCase):
    def test_startup_retry_and_meter_timeout(self):
        from unittest.mock import Mock
        port = Mock()
        port.read_until.side_effect = [b'', b'Prologix GPIB-USB 6.0\r\n', b'22\r\n', b'']
        log = {}
        meter = b.Meter(port, 22, log)
        self.assertRaisesRegex(TimeoutError, 'HP3457A auto ID', meter.read, 'ID?')
        self.assertEqual(log['serial_reads'][-1]['stage'], 'HP3457A auto ID?')
        self.assertEqual(port.write.call_args_list[0].args, (b'++ver\r\n',))
        self.assertEqual(port.write.call_args_list[1].args, (b'++ver\r\n',))

    def test_adapter_timeout(self):
        from unittest.mock import Mock
        port = Mock()
        port.read_until.return_value = b''
        log = {}
        self.assertRaisesRegex(TimeoutError, 'Prologix', b.Meter, port, 22, log)
        self.assertEqual(len(log['serial_reads']), 2)

    def test_meter_fallback(self):
        from unittest.mock import Mock
        port = Mock()
        port.read_until.side_effect = [b'Prologix 6.95\r\n', b'22\r\n', b'0\r\n', b'', b'HP3457A\r\n']
        log = {'settings': {'auto_read': False}}
        b.Meter(port, 22, log).check_meter(22)
        self.assertEqual(log['meter_identity'], 'HP3457A')
        self.assertEqual(log['poll_reply'], '0')
        self.assertEqual(port.write.call_args_list[-2].args, (b'++auto 0\r\n',))

    def test_auto_default(self):
        from unittest.mock import Mock
        port = Mock()
        port.read_until.side_effect = [b'Prologix 6.95\r\n', b'22\r\n', b'HP3457A\r\n', b'0\r\n', b'1.000000E+00\r\n']
        meter = b.Meter(port, 22, {})
        self.assertEqual(meter.read('ID?'), 'HP3457A')
        meter.write('TRIG HOLD')
        self.assertEqual(meter.read('ERR?'), '0')
        self.assertEqual(float(meter.read('TRIG SGL')), 1)
        writes = [c.args[0].decode().strip() for c in port.write.call_args_list]
        self.assertNotIn('++read 10', writes)
        self.assertNotIn('++eos 2', writes)
        self.assertEqual(writes.count('++auto 1'), 3)
        self.assertEqual(writes[-1], '++auto 0')
