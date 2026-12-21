"""Offline decoders and battery integration model for DL3000 v1.05.

Accepts complete captured TX/RX records. No device connection or transmission.
"""
import argparse
import json
import math
import struct
from pathlib import Path
from analyze_runtime import crc8
from dl3000_read import f32

def list_frame(data):
    """Decode A0 TX, according to the ARM serializer (normal 2..512 steps)."""
    if len(data) < 18 or (len(data)-2) % 8 or data[0] != 0xa0:
        raise ValueError("Expected A0 TX frame with 2..512 eight-byte records")
    n = (len(data)-2)//8
    if n > 512 or crc8(data[:-1]) != data[-1]:
        raise ValueError("Invalid A0 frame length or CRC")
    out = []
    for i in range(n):
        high, low, us = struct.unpack_from("<HHI", data, 1+8*i)
        out.append(dict(step=i+1, high16=high, low16=low,
                        code_word=(high<<16)|low, duration_us=us))
    return dict(steps=n, records=out)

def elapsed_reply(data):
    if len(data) != 2 or data[0] != 0x0e:
        raise ValueError("Expected two-byte 0E response")
    return dict(count=data[1], dt_ms=4*data[1])

def temperatures(data):
    if len(data) != 5 or data[0] != 9:
        raise ValueError("Expected five-byte 09 response")
    return [dict(raw=r, scaled=f32(r*5/65535/0.01-50))
            for r in struct.unpack_from(">HH", data, 1)]

STATUS_MAP = ((0x80,0),(0x08,5),(0x10,4),(0x04,2),(0x02,3),(0x01,6))
def status(data):
    if len(data)!=2 or data[0]!=2:
        raise ValueError("Expected two-byte 02 status response")
    s=data[1]
    return dict(raw=s, flags_by_ram_offset={o:int(bool(s&m)) for m,o in STATUS_MAP},
                event_mask=s&0x1f, unhandled_mask=s&0x60)

def integrate_sample(capacity_mAh, energy_Wh, voltage_V, current_A, data):
    """Model the observed float32 integration only, not stop/rollover logic."""
    if not all(math.isfinite(v) for v in (capacity_mAh,energy_Wh,voltage_V,current_A)):
        raise ValueError("Nonfinite input sample")
    dt=elapsed_reply(data)["dt_ms"]
    v,i=f32(voltage_V),f32(current_A)
    c=f32(f32(capacity_mAh)+f32(f32(i*dt)/3600))
    e=f32(f32(energy_Wh)+f32(f32(f32(v*i)*dt)/3600000))
    return dict(capacity_mAh=c,energy_Wh=e,dt_ms=dt)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kind",choices=("list","elapsed","temperature","status"))
    parser.add_argument("input",type=Path,help="Binary file with one full captured frame")
    a=parser.parse_args()
    try:
        result={"list":list_frame,"elapsed":elapsed_reply,"temperature":temperatures,
                "status":status}[a.kind](a.input.read_bytes())
        print(json.dumps(result,indent=2))
    except (ValueError,OSError) as exc:
        parser.error(str(exc))

if __name__ == "__main__":
    main()
