"""Verify the ten segment calculations using a local v1.05 image."""
import csv
import hashlib
import sys
from pathlib import Path
from analyze_runtime import read_input, decode, GEL_SHA, u32
from dl3000_read import GROUPS

# Address of the zero-delta comparison call for each group in record order.
SITES = [0x405730e8,0x40572db0,0x4057382c,0x405734c0,0x4057401c,
         0x40573ce4,0x4057474c,0x405743e0,0x40574f20,0x40574be8]


def verify(path):
    raw = read_input(path)
    if hashlib.sha256(raw).hexdigest() != GEL_SHA or not __debug__:
        raise ValueError('Requires v1.05 and enabled assertions')
    image = decode(raw)
    for j, (site,(name,base,n)) in enumerate(zip(SITES,GROUPS)):
        def word(delta):
            return u32(image,site+delta)

        def displacement(delta, opcode):
            ins = word(delta)
            assert ins & 0xff7ff000 == opcode & 0xff7ff000, hex(site+delta)
            return (ins & 4095)*(1 if ins & 0x800000 else -1)

        def literal(delta):
            return u32(image,site+delta+8+displacement(delta,0xe59f0000))

        assert literal(-64)==0x40a020a8 and literal(0xb0)==0x40a37b2c
        assert u32(image,site-60+8+displacement(-60,0xe59f1000))==0x40c0a154
        assert word(-56)==0xe5d1100e+2*j
        for delta,target in [(-16,0x4058a8a0),(0,0x4056ac7c),(56,0x4058a8a0),
                             (64,0x4056bf78),(100,0x4056ba80),(132,0x4058a8a0)]:
            assert word(delta)==(0xeb000000|(((target-site-delta-8)//4)&0xffffff))
        x = displacement(-20,0xe5911000)+8
        y = displacement(52,0xe5911000)+8
        assert displacement(-44,0xe5900000)==x-4
        assert displacement(28,0xe5900000)==y-4
        for k,(delta,op) in enumerate([(196,0xe5805000),(220,0xe5802000),(268,0xe5801000)]):
            assert displacement(delta,op)+8==base+4*n*k, name
        yield [name,n,hex(site),hex(14+2*j),hex(x),hex(y),hex(base),hex(base+4*n),hex(base+8*n)]


if __name__ == '__main__':
    rows = list(verify(Path(sys.argv[1])))
    writer = csv.writer(sys.stdout,lineterminator='\n')
    writer.writerow('group,slots,comparison_ram,counter_offset,work_x,work_y,slope,intercept,threshold'.split(','))
    writer.writerows(rows)
