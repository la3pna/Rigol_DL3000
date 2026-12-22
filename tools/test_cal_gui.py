"""Offline tests using synthetic records and a simulated LAN stream."""
import io
import struct
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

from openpyxl import load_workbook
import cal_gui as gui


class TestViewer(unittest.TestCase):
    def setUp(self):
        buf = bytearray(0xd02)
        for offset, count in gui.LAYOUT.values():
            struct.pack_into(f'<{count}f', buf, offset, *([1.0]*count))
        self.raw = bytes(buf) + gui.crc(buf)

    def test_edit(self):
        for name, (base, n) in gui.LAYOUT.items():
            copy = gui.edit(self.raw, name, 0, (1.25, -0.5, 2))
            self.assertEqual(gui.rows(copy, name)[0], (1.25, -0.5, 2))
            allowed = {base+4*j*n+k for j in range(3) for k in range(4)}
            self.assertTrue(all(i in allowed or i >= 0xd02 for i,_,_ in gui.differences(copy,self.raw)))
            self.assertRaises(ValueError, gui.edit, copy, name, 1, (1,0,1))
            self.assertRaises(ValueError, gui.edit, copy, name, 0, (0,0,2))
            self.assertRaises(ValueError, gui.edit, copy, name, 0, (1,float('nan'),2))

    def test_curve(self):
        for name, expected in [('V0',1000),('I_set',-500)]:
            raw = gui.edit(self.raw, name, 0, (2,0,1))
            raw = gui.edit(raw, name, 1, (1,0,2))
            self.assertEqual(gui.curve(raw,name)[0][1][0],expected)
            self.assertEqual(gui.curve(raw,name,True)[0][1][0],1000*expected)

    def test_files(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)/'candidate.bin'
            gui.save_new(path,self.raw)
            self.assertRaises(FileExistsError,gui.save_new,path,self.raw)
            self.assertRaises(ValueError,gui.save_new,Path(d)/'bad.bin',self.raw[:-2]+b'xx')
            book = Path(d)/'output.xlsx'
            gui.export(book,self.raw,self.raw)
            wb = load_workbook(book)
            self.assertEqual(len(wb.sheetnames),12)
            self.assertEqual(wb['Byte differences'].max_row,1)
            self.assertEqual(sum(wb[n].max_row-1 for n in gui.LAYOUT),275)
            wb.close()

    @patch('cal_gui.socket.create_connection')
    def test_identity(self, connect):
        model = b'DL3031A'.ljust(10,b'\0') + b'SERIAL'.ljust(20,b'\0')
        self.assertRaises(ValueError,gui.identity,model+b'xx')
        pair = gui.identity(model+gui.crc(model))
        sock = connect.return_value.__enter__.return_value
        for serial, offsets in [('SERIAL','0,0'),('OTHER','0,0'),('SERIAL','0,1')]:
            sock.reset_mock()
            sock.makefile.return_value = io.BytesIO(f'RIGOL,DL3031A,{serial},1\r\n{offsets}\r\n'.encode())
            if serial=='SERIAL' and offsets=='0,0':
                gui.check_lan('fake',pair,self.raw)
            else:
                self.assertRaises(ValueError,gui.check_lan,'fake',pair,self.raw)
            sent = [call.args[0] for call in sock.sendall.call_args_list]
            expected = [b'*IDN?\r\n',b':CAL:BIAS:CCOF?\r\n']
            self.assertEqual(sent,expected if serial=='SERIAL' else expected[:1])


if __name__ == '__main__':
    unittest.main()
