import json
from pathlib import Path
import socketserver
import tempfile
import threading
from unittest.mock import patch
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

    def test_tcp_sweep(self):
        instrument = self
        instrument.state[':SOUR:FUNC:MODE?'] = 'WAV'
        instrument.state[cc.lan.CODES[1]] = '1,0'

        class Handler(socketserver.StreamRequestHandler):
            def handle(self):
                for raw in self.rfile:
                    instrument.assertTrue(raw.endswith(b'\r\n'))
                    cmd = raw.decode('ascii').strip()
                    if cmd == ':SOUR:FUNC CURR':
                        continue
                    reply = instrument.io(cmd)
                    if reply is not None:
                        self.wfile.write((reply + '\n').encode('ascii'))

        with socketserver.TCPServer(('127.0.0.1', 0), Handler) as server, tempfile.TemporaryDirectory() as tmp:
            host, port = server.server_address
            thread = threading.Thread(target=server.handle_request, daemon=True)
            thread.start()
            log = Path(tmp) / 'capture.json'
            with patch.object(cc, 'Path', return_value=log), patch.object(cc.time, 'sleep'), \
                    patch('sys.argv', ['sweep_cc.py', host, '--port', str(port)]):
                cc.main()
            thread.join(2)
            result = json.loads(log.read_text())
            self.assertTrue(result['complete'])
            self.assertEqual(len(result['samples']), 5)
            for sample in result['samples']:
                values = sample['values']
                self.assertEqual(values[cc.lan.CODES[0]], [123456, 0])
                self.assertEqual(values[cc.lan.CODES[1]], [1, 0])
                self.assertEqual([values[q] for q in cc.lan.RANGES], ['HIGH', 'HIGH'])
            self.assertEqual(self.state[cc.RANGE+'?'], '60')
            self.assertEqual(self.state[cc.LEVEL+'?'], '0')

    def test_detailed(self):
        self.state[cc.lan.CODES[1]] = '0,0'
        cc.sweep(self.io, 0, self.report, detailed=True)
        points = [(s['range_A'], s['set_point']) for s in self.report['samples']]
        self.assertEqual(points, cc.DETAILED)
        self.assertIn((60, 60), points)
        self.assertIn((6, 5.999), points)
        self.assertIn((60, 6.001), points)
        self.assertTrue(all(0 <= level <= r for r, level in points))
        self.assertEqual(self.state[cc.LEVEL+'?'], '0')
        self.assertEqual(self.state[cc.RANGE+'?'], '60')
        self.assertEqual(self.report['dac_reference_1035_counts_per_A']['60']['signed_peak_counts'],
                         -62100)

    def test_interrupt(self):
        def interrupt(cmd):
            if cmd == cc.LEVEL + ' 5.999':
                raise KeyboardInterrupt
            return self.io(cmd)
        self.assertRaises(KeyboardInterrupt, cc.sweep, interrupt, 0, self.report, True)
        self.assertFalse(self.report.get('complete'))
        self.assertEqual(self.report['samples'][-1]['set_point'], 5.99)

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
