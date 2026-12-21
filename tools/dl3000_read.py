"""Read-only analysis of DL3000 v1.05 records. Python 3. No device I/O."""
import argparse, binascii, json, math, struct
from pathlib import Path
# Name, start offset, element count. Analytical labels, not Rigol symbols.
GROUPS=[('I_set',0,25),('aux1',0x12c,20),('I0',0x21c,30),('I1',0x384,20),
 ('V_set_150',0x478,40),('V_set_15',0x658,45),('V0',0x874,30),
 ('V1',0x9dc,25),('aux2',0xb08,20),('aux3',0xbf8,20)]
SCALE=(133.424,12.128,248.884,22.626)
def f32(x):
    return struct.unpack('<f',struct.pack('<f',x))[0]
def calibration(data):
    if len(data)!=0xd04: raise ValueError('Expected exactly 3332 bytes')
    if binascii.crc_hqx(data[:0xd02],0xebcc)!=struct.unpack_from('<H',data,0xd02)[0]:
        raise ValueError('Calibration CRC mismatch')
    groups={}
    for name,start,n in GROUPS:
        g={k:list(struct.unpack_from('<%df'%n,data,start+j*4*n))
           for j,k in enumerate(('a','b','t'))}
        if not all(math.isfinite(v) for seq in g.values() for v in seq):
            raise ValueError('Nonfinite calibration data in '+name)
        groups[name]=g
    return dict(groups=groups,date_field=data[0xcee:0xcfd].split(b'\0')[0].decode('ascii','replace'),
                control=data[0xcec],tail_u16=struct.unpack_from('<HH',data,0xcfe))
def select(x,t):
    if t[0]==t[1]==0 or x<=t[0]:return 0
    for i in range(len(t)-1):
        if x<t[i] or x<t[i+1]:return i
    return len(t)-1
def measure(data,divisor,cal=None):
    if len(data) not in (9,161) or data[0]!=8 or divisor not in (21,25):
        raise ValueError('Expected 09 or 161 bytes starting with 08 and divisor 21 or 25')
    n=(len(data)-1)//8
    if n!=1 and cal is not None:raise ValueError('Batch decoding provides raw words only')
    out={}
    for j,key in enumerate('IV'):
        words=struct.unpack_from('>%dI'%n,data,1+4*j*n)
        if n!=1:
            out[key]=[dict(flag=w>>31,magnitude=w&0x7fffffff) for w in words]
            continue
        w=words[0];flag=w>>31
        q=(w&0x7fffffff)//divisor
        x=f32(q*(SCALE[2*j+flag]/16777215))
        rec=out[key]=dict(flag=flag,integer=q,prescaled=x)
        if cal is not None:
            g=cal['groups'][key+str(flag)]
            i=select(x,g['t'])
            y=f32(f32(g['a'][i]*x)+g['b'][i])
            rec.update(index=i,before_clamp=y,value=max(0.0,y))
    if cal is not None:
        v=out['V']['value'];i=out['I']['value']
        out.update(P=f32(v*i),R=f32(v/i) if i else 0.0)
    return out
def timing(data):
    if len(data)!=3 or data[0]!=15 or data[1]<128:raise ValueError('Expected valid 0F reply')
    w=int.from_bytes(data[1:],'big')
    ratio=f32(1000*(w&127)/(w>>7))
    return dict(numerator=w&127,denominator=w>>7,ratio=ratio,divisor=21 if 55<ratio<65 else 25)
DIAG=[('OppRef',1,25.099999999999998),('VmonTrig',4,5.),('ImonTrig',7,5.),
      ('field3',10,5.),('OcpRef',13,12.524999999999999),('OvpRef',16,-25.55),
      ('Temp1',25,5.),('Temp2',28,5.),('field8',31,-37.5),('field9',34,5.),
      ('field10',37,39.05),('field11',40,5.)]
def diagnostic(data):
    if len(data)!=46 or data[0]!=10:raise ValueError('Expected 46 bytes starting with 0A')
    out={}
    for j,(name,k,gain) in enumerate(DIAG):
        raw=int.from_bytes(data[k:k+2],'big')
        x=raw*gain/65535
        if j in (6,7):x=x/0.01-50
        out[name]=dict(raw=raw,scaled=f32(x))
    return out
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('kind',choices=['cal','measure','diag','timing'])
    p.add_argument('input',type=Path,help='Binary file with one record, including echo for replies')
    p.add_argument('--cal',type=Path);p.add_argument('--divisor',type=int,choices=[21,25])
    a=p.parse_args()
    try:
        b=a.input.read_bytes()
        if a.kind!='measure' and (a.cal or a.divisor):p.error('Options apply to measure only')
        if a.kind=='measure':
            if not a.divisor:p.error('Specify --divisor 21 or 25')
            result=measure(b,a.divisor,calibration(a.cal.read_bytes()) if a.cal else None)
        else:result={'diag':diagnostic,'timing':timing,'cal':calibration}[a.kind](b)
        print(json.dumps(result,indent=2,allow_nan=False))
    except (OSError,ValueError,OverflowError) as e:p.error(str(e))
if __name__=='__main__':main()
