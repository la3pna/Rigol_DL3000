"""Loopback tests. No physical instrument required."""
import json
import socketserver
import tempfile
import threading
import unittest
from pathlib import Path
import read_cal_lan as lan


class Handler(socketserver.StreamRequestHandler):
    def handle(self):
        for line in self.rfile:
            self.server.commands.append(line)
            if line == b'*IDN?\r\n':
                reply = self.server.identity
            elif line == b':CAL:BIAS:CCOF?\r\n':
                reply = '123,456'
            elif line == b':CAL:OFFS?\r\n':
                reply = self.server.offset
            elif line == b':CAL:DATA:GET?\r\n':
                reply = ','.join(['1']*12)
            else:
                reply = '0.125'
            self.wfile.write(reply.encode()+b'\n')


class Test(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)/'read.json'
        self.s = socketserver.TCPServer(('127.0.0.1',0),Handler)
        self.s.commands = []
        self.s.identity = 'RIGOL TECHNOLOGIES,DL3021A,TEST,00.01.05.00.01'
        self.s.offset = '123'
        threading.Thread(target=self.s.serve_forever, args=(0.01,), daemon=True).start()
        self.addCleanup(self.s.server_close)
        self.addCleanup(self.s.shutdown)

    def read(self):
        return lan.capture(*self.s.server_address,2,self.path,True,True)

    def test_read(self):
        r = self.read()
        self.assertEqual(len(self.s.commands),24)
        self.assertTrue(all(b'?' in q and q.endswith(b'\r\n') for q in self.s.commands))
        self.assertEqual(r['values'][lan.PAIR],[123,456])
        self.assertTrue(r['complete'])
        self.assertRaises(FileExistsError,self.read)

    def test_identity(self):
        self.s.identity = 'OTHER,MODEL,TEST,1'
        self.assertRaises(ValueError,self.read)
        self.assertEqual(self.s.commands,[b'*IDN?\r\n'])

    def test_mismatch(self):
        self.s.offset = '124'
        self.assertRaises(ValueError,self.read)
        self.assertFalse(json.loads(self.path.read_text())['complete'])
        self.assertEqual(len(self.s.commands),3)

    def test_bad_values(self):
        for q,v in [(lan.PAIR,'1'),(lan.SINGLE,'-1'),(lan.DIAG,'nan,'*11+'1')]:
            self.assertRaises(ValueError,lan.parse,q,v)


if __name__ == '__main__':
    unittest.main()
