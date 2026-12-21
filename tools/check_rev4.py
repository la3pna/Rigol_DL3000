"""Verify revision 4 against the exact v1.05 image; run offline synthetic tests."""
import csv
import hashlib
import math
import struct
import sys
from pathlib import Path
from analyze_runtime import GEL_SHA, read_input, decode, gel_slice, u32, crc8
from decode_advanced import list_frame, elapsed_reply, temperatures, status, integrate_sample

# Anchors selected from manually inspected ARM disassembly.
WORDS = [
    (0x4056fbbc, 0xe1b00820, 'code word >> 16'),
    (0x4056fbf4, 0xe1b00c20, 'code word >> 24'),
    (0x4056fc28, 0xe5900004, 'load code word without shift'),
    (0x4056fc60, 0xe1b00420, 'code word >> 8'),
    (0x4056fc90, 0xe7910000, 'load duration without shift'),
    (0x4056fcc4, 0xe1b00420, 'duration >> 8'),
    (0x4056fcf8, 0xe1b00820, 'duration >> 16'),
    (0x4056fd2c, 0xe1b00c20, 'duration >> 24'),
    (0x4056fbd4, 0xe5c10001, 'store payload byte 0'),
    (0x4056fc0c, 0xe5c10002, 'store payload byte 1'),
    (0x4056fc40, 0xe5c10003, 'store payload byte 2'),
    (0x4056fc78, 0xe5c10004, 'store payload byte 3'),
    (0x4056fca8, 0xe5c10005, 'store payload byte 4'),
    (0x4056fcdc, 0xe5c10006, 'store payload byte 5'),
    (0x4056fd10, 0xe5c10007, 'store payload byte 6'),
    (0x4056fd44, 0xe5c10008, 'store payload byte 7'),
    (0x4056fd60, 0xe3a01008, '8 bytes per record'),
    (0x4056fd68, 0xe2900001, 'CRC includes opcode'),
    (0x4056fda4, 0xe2901001, 'send includes CRC'),
    (0x4056ff9c, 0xe1a05805, 'truncate repeat count'),
    (0x4056ffa0, 0xe1b05825, 'truncate repeat count'),
    (0x405700dc, 0xe1900085, 'A3 flag shift 1'),
    (0x405700f0, 0xe1900106, 'A3 flag shift 2'),
    (0x405701f4, 0xe3a00001, 'A4 payload 1'),
    (0x4054246c, 0xe2511002, 'step count minus 2'),
    (0x40542478, 0xe1510002, 'compare step count'),
    (0x4054247c, 0x3affffdd, 'unsigned below'),
    (0x40542648, 0xe5806014, 'write step level'),
    (0x405427d8, 0xe5801010, 'write step duration'),
    (0x4054293c, 0xe5802018, 'write step slew'),
    (0x40560dd8, 0xe0812081, '12-byte input stride'),
    (0x40560df4, 0xe1b02182, '8-byte compiled stride'),
    (0x40560f30, 0xe1900801, 'CC upper halfword'),
    (0x40560f78, 0xe1910000, 'CC lower halfword'),
    (0x4056af2c, 0xe2500001, 'A time minus one'),
    (0x4056af38, 0xe2500002, 'B time minus two from intermediate'),
    (0x4056af40, 0xe3955440, 'A time fine tick flag'),
    (0x4056af44, 0xe3966440, 'B time fine tick flag'),
    (0x4056aed4, 0xe3a01064, 'coarse divisor 100'),
    (0x4056aee8, 0xe3a01064, 'coarse divisor 100'),
    (0x4056af08, 0xe1b05120, 'A clear high 2 bits'),
    (0x4056af10, 0xe1b06120, 'B clear high 2 bits'),
    (0x4053f6bc, 0xe580601c, 'A width store'),
    (0x4053fa6c, 0xe5806014, 'period store'),
    (0x405cb55c, 0xe1b00100, 'elapsed count times 4'),
    (0x405cb580, 0xe3a01445, 'capacity divisor high'),
    (0x405cb584, 0xe3811861, 'capacity divisor low'),
    (0x405cb59c, 0xe5810000, 'capacity store'),
    (0x405cb5e8, 0xe5810004, 'energy store'),
    (0x405cb608, 0xe5810014, 'ms counter store'),
    (0x405c950c, 0xe5810024, 'temperature 1 store'),
    (0x405c958c, 0xe5810028, 'temperature 2 store'),
    (0x405c95a4, 0xe3100080, 'status bit 7'),
    (0x405c95d0, 0xe3100008, 'status bit 3'),
    (0x405c9610, 0xe3100010, 'status bit 4'),
    (0x405c9650, 0xe3100004, 'status bit 2'),
    (0x405c9690, 0xe3100002, 'status bit 1'),
    (0x405c96d0, 0xe3100001, 'status bit 0'),
]
CALLS = [
    (0x40560d88, 0x405701e0, 'A4 before list compile'),
    (0x40560e80, 0x4056e490, 'CC level conversion'),
    (0x40560ee0, 0x4056e490, 'CC slew conversion'),
    (0x4056109c, 0x4056e4dc, 'CV conversion'),
    (0x405610c8, 0x4056e4dc, 'CV conversion'),
    (0x4056146c, 0x40561490, 'CP helper'),
    (0x4056147c, 0x4056fb54, 'A0 list transmit'),
    (0x405618cc, 0x40560d80, 'list init compile'),
    (0x405618d0, 0x4056fe5c, 'A1'),
    (0x405618d4, 0x4056ff7c, 'A2'),
    (0x405618d8, 0x4057009c, 'A3'),
    (0x4056fd80, 0x405b1fc0, 'A0 CRC'),
    (0x4056fdac, 0x405b1ec8, 'A0 send'),
    (0x4056fdb8, 0x405b1de8, 'A0 reply'),
    (0x40542794, 0x4056ba80, 'duration multiply'),
    (0x40542798, 0x405549a4, 'duration convert'),
    (0x4056ad9c, 0x4059119c, 'transient A segment'),
    (0x4056adec, 0x4059119c, 'transient B segment'),
    (0x4056ae8c, 0x4056e490, 'transient A code'),
    (0x4056ae98, 0x4056e490, 'transient B code'),
    (0x4056aed8, 0x40551ef4, 'coarse period division'),
    (0x4056aeec, 0x40551ef4, 'coarse width division'),
    (0x4056af70, 0x4056c7bc, '04 transmit'),
    (0x40586b88, 0x405cb518, 'periodic callback'),
    (0x405cb520, 0x405c974c, 'measurement update'),
    (0x405cb524, 0x4056e288, 'status request'),
    (0x405cb534, 0x405c9594, 'status decode'),
    (0x405cb538, 0x405c9480, 'temperature read'),
    (0x405cb54c, 0x405725e8, 'elapsed count'),
    (0x405cb57c, 0x4056ba80, 'capacity multiply'),
    (0x405cb588, 0x4056bf78, 'capacity divide'),
    (0x405cb594, 0x405a8f64, 'capacity add'),
    (0x405cb5b0, 0x4056ba80, 'power multiply'),
    (0x405cb5cc, 0x4056ba80, 'energy multiply'),
    (0x405cb5d4, 0x4056bf78, 'energy divide'),
    (0x405cb5e0, 0x405a8f64, 'energy add'),
    (0x405c9484, 0x4056f2e0, '09 temperature receive'),
    (0x405c9720, 0x4056e38c, 'status mask send'),
    (0x405908fc, 0x405619b8, 'voltage stop'),
    (0x40590960, 0x405619b8, 'capacity stop'),
    (0x40590a80, 0x405619b8, 'time stop'),
]

def run(source, out):
    if not __debug__:
        raise RuntimeError("Use Python without -O")
    raw = read_input(source)
    assert hashlib.sha256(raw).hexdigest() == GEL_SHA
    b = decode(raw)
    out.mkdir(parents=True, exist_ok=True)
    def hx(n): return "0x%08X" % n
    def write(name, header, rows):
        with (out/name).open("w", newline="", encoding="utf8") as f:
            w = csv.writer(f)
            w.writerow(header)
            w.writerows(rows)
    for a, w, _ in WORDS:
        assert u32(b,a)==w, hx(a)
    for a, t, _ in CALLS:
        assert u32(b,a)==0xeb000000|(((t-a-8)//4)&0xffffff), hx(a)
    literals = [(0x40540278,"f",100000.0),
                (0x40543490,"f",1000000.0),
                (0x405cb6f0,"f",3600000.0),
                (0x405c973c,"d",0.01),
                (0x4056b120,"I",10000001),
                (0x405430bc,"I",99999),
                (0x40561908,"I",0x40a35310),
                (0x4056190c,"I",0x40a36b24),
                (0x405cb6ec,"I",0x40a38860)]
    for a, fmt, expected in literals:
        assert struct.unpack("<"+fmt,gel_slice(b,a,struct.calcsize(fmt)))[0]==expected, hx(a)
    write("calls.csv",["site","target","meaning"],[(hx(a),hx(t),n) for a,t,n in CALLS])
    write("instruction_anchors.csv",["address","arm_word","meaning"],[(hx(a),hx(w),n) for a,w,n in WORDS])
    write("literals.csv",["address","little_endian_type","decoded_value"],[(hx(a),fmt,v) for a,fmt,v in literals])
    # Synthetic records only. No TX is performed.
    record=bytes.fromhex("34 12 78 56 04 03 02 01")
    payload=b"\xa0"+record*2
    tx=payload+bytes([crc8(payload)])
    result=list_frame(tx)
    assert result["steps"]==2 and result["records"][0]["code_word"]==0x12345678
    assert result["records"][1]["duration_us"]==0x01020304
    max_payload=b"\xa0"+record*512
    assert list_frame(max_payload+bytes([crc8(max_payload)]))["steps"]==512
    for bad in (tx[:-1],tx[:-1]+bytes([tx[-1]^1]),b"\xa0"):
        try: list_frame(bad)
        except ValueError: pass
        else: raise AssertionError("accepted invalid list frame")
    assert elapsed_reply(bytes([14,255]))["dt_ms"]==1020
    assert temperatures(bytes([9,0,0,255,255]))==[dict(raw=0,scaled=-50.0),dict(raw=65535,scaled=450.0)]
    assert status(bytes([2,0xff]))["event_mask"]==31
    assert status(bytes([2,0x80]))["flags_by_ram_offset"][0]==1
    r=integrate_sample(0,0,10,3.6,bytes([14,250]))
    assert math.isclose(r["capacity_mAh"],1,rel_tol=1e-6)
    assert math.isclose(r["energy_Wh"],.01,rel_tol=1e-6)
    result=f"PASS: {len(CALLS)} direct BL anchors, {len(WORDS)} instruction anchors, {len(literals)} literals; synthetic A0 CRC/length/byte-order/max-step tests, elapsed-count, temperature, status, and battery integration tests.\nStatic v1.05 image verification only; not physical SPI or instrument validation.\n"
    (out/"validation.txt").write_text(result,encoding="utf8")
    print(result,end="")

if __name__=="__main__":
    run(Path(sys.argv[1]),Path(sys.argv[2]))
