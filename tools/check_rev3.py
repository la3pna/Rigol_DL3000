"""Verify v1.05 anchors, tables, and offline decoder. No instrument access."""
import sys,csv,struct,binascii,hashlib,math
from pathlib import Path
from analyze_runtime import read_input,decode,GEL_SHA,gel_slice,u32,startup
from dl3000_read import *
from tempfile import TemporaryDirectory
def run(source,out):
    if not __debug__:raise RuntimeError('Run without -O')
    raw=read_input(source)
    assert hashlib.sha256(raw).hexdigest()==GEL_SHA
    b=decode(raw)
    out.mkdir(exist_ok=True,parents=True)
    with TemporaryDirectory() as tmp:
        ram=startup(b,Path(tmp),False)[0x40a01900]
    tab=struct.unpack_from('<256H',ram,0x1290)
    assert all(t==binascii.crc_hqx(bytes([i]),0) for i,t in enumerate(tab))
    assert binascii.crc_hqx(b'123456789',0xebcc)==0x6809
    assert gel_slice(b,0x40793934,7)==b'/user/\0'
    for ptr,s in [(0x40815e48,b'CalData.txt\0'),(0x408139ac,b'CalDataBack.txt\0'),(0x40815e54,b'2016/11/2\0')]:
        assert gel_slice(b,ptr,len(s))==s
    for a,expected in [(0x4057134c,133.424),(0x40571354,248.884),(0x405714f0,133.424),(0x405714f8,248.884),(0x40587e58,DIAG[0][2]),(0x4058806c,DIAG[4][2]),(0x405881b8,-25.55),(0x405882a0,.01),(0x405882fc,39.05)]:
        assert struct.unpack('<d',gel_slice(b,a,8))[0]==expected
    assert all(math.isclose(x*16777215,s,rel_tol=1e-15) for x,s in zip(struct.unpack('<4d',gel_slice(b,0x4056ea28,32)),SCALE))
    def csvfile(name,rows):
        with (out/name).open('w',newline='') as f:csv.writer(f).writerows(rows)
    def hx(x):return '0x%08X'%x
    anchors=[(0x407712a4,0x40585cf4),(0x407712b0,0x40559a10),(0x407712c0,0x40559a10),
     (0x40559a30,0x405565f0),(0x40559a6c,0x405565cc),(0x40559a84,0x40588f88),(0x40559ab4,0x405549d8),
     (0x40559b24,0x40588f88),(0x40559b84,0x405565a8),(0x40572b20,0x40559ae8),(0x40572b2c,0x40559ae8),
     (0x405ca6c4,0x40551ef4),(0x405ca71c,0x40551ef4),(0x40772e40,0x40571d6c),(0x40772ec0,0x4056ed78),(0x40772ecc,0x40570f34),
     (0x4055feac,0x4059119c),(0x4055ffC4,0x4056c7bc),(0x405602a0,0x4059119c),(0x405603c4,0x4059119c),
     (0x405607c0,0x4056bf78),(0x405607d4,0x4059119c),(0x40560814,0x4057106c),(0x40560848,0x40570dc8),(0x4056087c,0x40570c54),
     (0x40560a90,0x4056bf78),(0x40560aa4,0x4059119c),(0x40560ab8,0x4059119c),(0x40560b20,0x4057135c)]
    for a,t in anchors:
        assert u32(b,a)==(0xeb000000|(((t-a-8)//4)&0xffffff)),hex(a)
    csvfile('calls.csv',[['site','target','raw_le']]+[[hx(a),hx(t),gel_slice(b,a,4).hex()] for a,t in anchors])
    rows=[['name','n','a_offset','b_offset','threshold_offset','a_ram','loop_compare']]
    loops=[0x4058622c,0x405862ac,0x40586330,0x405863b4,0x40586438,0x405864bc,0x40586540,0x405865c4,0x40586648,0x405866cc]
    for (name,o,n),a in zip(GROUPS,loops):
        assert u32(b,a)==0xe3500000+n and u32(b,a+8)==0xe3a005fe
        for j in range(3):
            p=a+(32 if not o else 36)+32*j
            if not o and not j:assert u32(b,p)==0xe7820001
            else:assert u32(b,p)==0xe5810000+o+4*n*j,(hex(p),hex(u32(b,p)))
        rows.append([name,n,hex(o),hex(o+n*4),hex(o+n*8),hx(0x40a37b2c+o),hx(a)])
    csvfile('groups.csv',rows)
    csvfile('diag.csv',[['name','rx_msb','rx_lsb','factor_before_div65535','extra','float_ram','flag_ram']]+[[k,i,i+1,g,'/0.01 - 50' if j in (6,7) else '',hx(0x40a388e0+4*j),hx(0x40a38914+j)] for j,(k,i,g) in enumerate(DIAG)])
    # Synthetic data stay in RAM. No device calibration file is emitted.
    test=bytearray(0xd04)
    for _,o,n in GROUPS:struct.pack_into('<%df'%n,test,o,*([1.]*n))
    crc=0xebcc
    for v in test[:-2]:crc=((crc<<8)&65535)^tab[(crc>>8)^v]
    struct.pack_into('<H',test,0xd02,crc)
    cal=calibration(test)
    test[3]^=1
    for bad in [test,test[:-1]]:
        try:calibration(bad)
        except ValueError:pass
        else:raise AssertionError
    for div in [21,25]:
        for flag in [0,1]:
            w=(flag<<31)|(div*16777215)
            m=measure(struct.pack('>BII',8,w,w),div,cal)
            assert m['I']['value']==f32(SCALE[flag]) and m['V']['value']==f32(SCALE[flag+2])
    assert [select(x,[1,2,3]) for x in (0,1,1.5,2,3,4)]==[0,0,0,1,2,2]
    assert len(measure(bytes([8])+bytes(160),25)['I'])==20
    assert measure(bytes([8])+bytes(8),21,cal)['R']==0
    for num,div in [(20,25),(24,21),(22,25),(26,25)]:assert timing(struct.pack('>BH',15,(400<<7)+num))['divisor']==div
    assert diagnostic(bytes([10])+bytes(45))['Temp1']['scaled']==-50
    print('PASS: 256 CRC entries, 10 init loops,',len(anchors),'BL anchors, scale constants, synthetic CRC, corruption, length, measurements, timing, temperature and threshold tests.')
if __name__=='__main__':run(Path(sys.argv[1]),Path(sys.argv[2]))
