"""Loopback tests. No physical instrument required."""
import json
import socketserver
import tempfile
import threading
import unittest
from pathlib import Path
import read_cal_lan as lan
import read_adc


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
            if line.strip() == b':DEB:TEMP?':
                reply = '22.25,23.50'
            if line.startswith(b':CAL:VAL? '):
                reply = '1'
            if line.strip() == b':CAL:ADC:RANG? C':
                reply = 'LOW'
            if line.strip() == b':CAL:ADC:RANG? V':
                reply = 'HIGH'
            if line.strip() == b':SOUR:CURR:RANG?':
                reply = '60'
            if line.strip() == b':DEB:ADC:COD? BOTH':
                reply = '1234567, 89'
            if line.strip() == b':DEB:DAC:COD? BOTH':
                reply = '0,65535'
            if line.strip() == b':SOUR:INP:STAT?':
                reply = getattr(self.server, 'state', '0')
            if line.startswith(b':DEB:CALADC:DATA? CH'):
                reply = '1.000,-0.200'
            if line.strip() == b':DEB:SELF:NAND?':
                reply = '1'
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

    def test_adc(self):
        r = read_adc.capture(*self.s.server_address, 2, 0, self.path, 0.124)
        self.assertTrue(r['complete'])
        self.assertEqual(len(r['samples']), 2)
        self.assertEqual(r['samples'][0]['voltage_V'], 0.125)
        self.assertEqual(self.s.commands[1:], [b':SOUR:INP:STAT?\r\n',
            b':DEB:ADC:COD? BOTH\r\n', b':FETC:CURR:DC?\r\n', b':FETC:VOLT:DC?\r\n',
            b':DEB:ADC:COD? BOTH\r\n', b':SOUR:INP:STAT?\r\n'] * 2)

    def test_adc_on(self):
        self.s.state = '1'
        self.assertRaises(ValueError, read_adc.capture, *self.s.server_address, 1, 0, self.path)
        self.assertFalse(json.loads(self.path.read_text())['complete'])
        self.assertEqual(len(self.s.commands), 2)

    def test_service(self):
        r = lan.capture(*self.s.server_address, 2, self.path, service=True)
        self.assertFalse(r['full_backup'])
        self.assertEqual(r['values'][lan.NAND_STATE], 1)
        self.assertEqual([r['values'][q] for q in lan.CALADC], [[1, -.2]]*3)
        self.assertTrue(all(b'?' in q for q in self.s.commands))
        self.assertRaises(ValueError, lan.parse, lan.NAND_STATE, '256')
        self.assertRaises(ValueError, lan.parse, lan.CALADC[0], '1')

    def test_read(self):
        r = self.read()
        self.assertEqual(len(self.s.commands),24)
        self.assertTrue(all(b'?' in q and q.endswith(b'\r\n') for q in self.s.commands))
        self.assertEqual(r['values'][lan.PAIR],[123,456])
        self.assertTrue(r['complete'])
        self.assertRaises(FileExistsError,self.read)

    def test_flags(self):
        r = lan.capture(*self.s.server_address,2,self.path,flags=True)
        self.assertEqual(self.s.commands[3:], [b':CAL:VAL? CC,DAC\r\n', b':CAL:VAL? CC,ADC\r\n',
                                               b':CAL:VAL? CV,DAC\r\n', b':CAL:VAL? CV,ADC\r\n'])
        self.assertEqual([r['values'][q] for q in lan.FLAGS], [1]*4)
        self.assertRaises(ValueError,lan.parse,lan.FLAGS[0],'2')

    def test_temperature(self):
        r = lan.capture(*self.s.server_address,2,self.path,thermal=2,interval=0.1)
        self.assertEqual(self.s.commands[3:], [b':CAL:DATA:GET?\r\n',b':DEB:TEMP?\r\n']*2)
        self.assertEqual(len(r['temperature_samples']),2)
        self.assertEqual(r['temperature_samples'][0]['runtime_C'],[22.25,23.5])
        self.assertEqual(r['temperature_samples'][1]['diagnostic_C'],[1,1])
        self.assertRaises(ValueError,lan.parse,lan.TEMP,'20.5')

    def test_ranges(self):
        r = lan.capture(*self.s.server_address,2,self.path,ranges=True)
        self.assertEqual(r['adc_range_bytes'], {'0xCEA':1,'0xCEB':0})
        self.assertEqual(r['inferred_range_code'], 2)
        self.assertEqual(len(self.s.commands),5)
        self.assertRaises(ValueError,lan.parse,lan.RANGES[0],'AUTO')

    def test_operating(self):
        r = lan.capture(*self.s.server_address,2,self.path,ranges=True,operating_range=True)
        self.assertEqual(r['values'][lan.OPERATING],60)
        self.assertEqual(lan.parse(lan.OPERATING,'6'),6)
        self.assertEqual(self.s.commands[-1],b':SOUR:CURR:RANG?\r\n')
        self.assertRaises(ValueError,lan.parse,lan.OPERATING,'HIGH')

    def test_codes(self):
        r = lan.capture(*self.s.server_address,2,self.path,operating_range=True,codes=True,thermal=1)
        self.assertEqual(self.s.commands[4:6], [b':DEB:ADC:COD? BOTH\r\n', b':DEB:DAC:COD? BOTH\r\n'])
        self.assertEqual([r['values'][q] for q in lan.CODES], [[1234567,89],[0,65535]])
        self.assertEqual(len(r['temperature_samples']),1)
        self.assertEqual(lan.parse(lan.CODES[0],'-1,2'),[-1,2])
        for bad in ('1','1,2,3','1.0,2','2147483648,1','1_0,2'):
            self.assertRaises(ValueError,lan.parse,lan.CODES[0],bad)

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
