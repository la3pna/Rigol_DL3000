import binascii
from pathlib import Path
import struct
import tempfile
import unittest
import cal_backup as c


class Records(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.z = self.root/'backup.zip'
        self.out = self.root/'staged'
        b = bytearray(c.SIZE)
        struct.pack_into('<HH', b, 0xcfe, 32961, 32898)
        struct.pack_into('<H', b, 0xd02, binascii.crc_hqx(b[:0xd02], 0xebcc))
        self.raw = bytes(b)
        (self.root/c.NAMES[0]).write_bytes(b)

    def test_round_trip(self):
        m = c.backup(self.root, self.z, 'test')
        self.assertEqual(m['missing'], [c.NAMES[1]])
        self.assertRaises(ValueError, c.stage, self.z, self.out, 'other')
        c.stage(self.z, self.out, 'test')
        self.assertEqual((self.out/c.NAMES[0]).read_bytes(), self.raw)
        self.assertRaises(FileExistsError, c.stage, self.z, self.out, 'test')
        self.assertRaises(FileExistsError, c.backup, self.root, self.z, 'test')

    def test_bad_backup(self):
        (self.root/c.NAMES[1]).write_bytes(b'x'+self.raw[1:])
        m = c.backup(self.root, self.z, 'test')
        self.assertFalse(m['identical'])
        self.assertFalse(m['files'][c.NAMES[1]]['valid'])
        self.assertRaises(ValueError, c.stage, self.z, self.out, 'test')

    def test_readback(self):
        second = self.root/c.NAMES[1]
        second.write_bytes(self.raw)
        c.backup(self.root, self.z, 'test')
        self.assertTrue(c.readback(self.z, self.root, 'test')['both_verified'])
        second.write_bytes(self.raw[:-1])
        r = c.readback(self.z, self.root, 'test')
        self.assertFalse(r['both_verified'])
        self.assertEqual(r['files'][c.NAMES[1]]['different_bytes'], 1)
        second.unlink()
        self.assertFalse(c.readback(self.z, self.root, 'test')['both_verified'])

    def test_find(self):
        image = self.root/'image'
        image.write_bytes(b'prefix'+self.raw+b'x'+self.raw[1:]+self.raw)
        rows = c.find(image, (32961,32898), self.out)
        self.assertEqual([r['offset'] for r in rows], ['0x6',hex(6+2*c.SIZE)])
