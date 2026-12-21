#!/usr/bin/env python3
"""Reconstruct DL3000 v1.05 startup data, CRC and web resource index.
Read-only: no instrument communication. Optional --extract saves proprietary
data locally from the user's own input image; default exports only metadata.
"""
import argparse, csv, hashlib, re, struct, sys
from pathlib import Path
from collections import Counter
from analyze_dl3000 import GEL_SHA, read_input, decode, hx

DELTA=0x3fffff8c
BASE=0x40a01900
TX=0x40a30c94
RX=0x40a32c08
LEN=0x40cc9f8f
CRC_TABLE=0x40a02a88
INIT_START=0x407a0c10
INIT_END=0x407a0c68

def gel_slice(b,a,n):
    pos=a-DELTA
    if pos<0 or pos+n>len(b): raise ValueError("Out of image: "+hx(a))
    return b[pos:pos+n]
def u32(b,a): return struct.unpack('<I',gel_slice(b,a,4))[0]
def sha(b):return hashlib.sha256(b).hexdigest()
def csvout(p,fields,rows):
    with p.open('w',encoding='utf8',newline='') as f:
        w=csv.writer(f);w.writerow(fields);w.writerows(rows)

def expand(src,sz):
    """Reimplementation of the observed single source/destination startup decoder.
    Source descriptors may be multiple in the general routine; these two records
    each have one. Strictly consume declared source and destination lengths.
    """
    p=0;out=bytearray();tokens=0
    def get():
        nonlocal p
        if p>=len(src):raise ValueError('Truncated stream')
        v=src[p];p+=1;return v
    while len(out)<sz:
        t=get()
        lit=t&3
        if not lit:lit=get()+3
        lit-=1
        match=t>>4
        if match==15:match=get()+15
        if len(out)+lit>sz:raise ValueError('Literal exceeds destination')
        for _ in range(lit):out.append(get())
        if match:
            lo=get();hi=(t>>2)&3
            if hi==3:hi=get()
            dist=(hi<<8)|lo
            if not 0<dist<=len(out) or len(out)+match+2>sz:
                raise ValueError(f'Invalid backreference {dist} at {p}')
            for _ in range(match+2):out.append(out[-dist])
        tokens+=1
    if len(out)!=sz or p!=len(src):raise ValueError('Length mismatch')
    return bytes(out),tokens

def startup(b,out,extract):
    rows=[];blocks={}
    a=INIT_START
    target=(a+u32(b,a))&0xffffffff
    if target!=0x40421081:raise ValueError("Unexpected startup target")
    o=a+4
    # The zero-init routine reads size,destination pairs terminated by zero.
    while u32(b,o):
        size,dst=u32(b,o),u32(b,o+4)
        if size%4:raise ValueError("Unexpected clear size")
        rows.append(['zero',hx(a),hx(target),'','',hx(dst),size,'',''])
        o+=8
    a=o+4
    while a<INIT_END:
        target=(a+u32(b,a))&0xffffffff
        if target!=0x407799f1 or u32(b,a+4)!=2 or u32(b,a+8)!=2:
            raise ValueError("Unexpected decompression descriptor")
        src=a+12+u32(b,a+12);n=u32(b,a+16);dst=u32(b,a+20);sz=u32(b,a+24)
        data,t=expand(gel_slice(b,src,n),sz)
        blocks[dst]=data
        rows.append(['decompress',hx(a),hx(target),hx(src),n,hx(dst),sz,t,sha(data)])
        if extract:(out/f'init_{dst:08x}.bin').write_bytes(data)
        a+=28
    if a!=INIT_END:raise ValueError("Unexpected descriptor end")
    csvout(out/'startup_regions.csv',['kind','descriptor_ram','target_thumb_ptr','source_ram','source_bytes','destination_ram','destination_bytes','tokens','sha256'],rows)
    return blocks

def crc8(data,init=0xff):
    x=init
    for v in data:
        x^=v
        for _ in range(8):x=((x<<1)^0x31 if x&128 else x<<1)&255
    return x

def resources(b,blocks,out,extract):
    ram=blocks[BASE]
    table=ram[CRC_TABLE-BASE:CRC_TABLE-BASE+256]
    assert table==bytes(crc8([v],0) for v in range(256))
    v=crc8(b'123456789')
    assert v==0xf7
    (out/'crc8_validation.txt').write_text('Table RAM: 0x40A02A88\nAll 256 entries match non-reflected poly 0x31.\nInit: 0xFF (ARM 0x405B1FC8)\nXorout: 0, no reflection\nCheck 123456789: 0xF7\nTable SHA256: '+sha(table)+'\n')
    rows=[]
    for a in range(0x40a2fba4,0x40a2fe74,24):
        ident,name,p,n,cb,flags=struct.unpack_from('<6I',ram,a-BASE)
        path=gel_slice(b,name,96).split(b'\0')[0].decode('ascii')
        data=ram[p-BASE:p-BASE+n]
        assert path.startswith('/') and len(data)==n and n>0
        ext=Path(path).suffix.lower()
        if ext=='.jpg': assert data.startswith(b'\xff\xd8') and data.rstrip(b'\0').endswith(b'\xff\xd9')
        elif ext=='.html':assert data.lstrip().startswith(b'<!DOCTYPE HTML')
        rows.append([ident,hx(a),path,hx(name),hx(p),n,hx(cb),hx(flags),sha(data)])
        if extract:
            target=out/'web_resources'/path.lstrip('/')
            assert '..' not in target.parts
            target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(data)
    assert len(rows)==30
    csvout(out/'web_resources.csv',['id','descriptor_ram','path','path_ptr','resource_ram','bytes','callback_ram','field_5','sha256'],rows)
    # MQX initialization record copied from initialized data to local stack.
    addr=0x40a3069c
    vals=struct.unpack_from('<12I',ram,addr-BASE)
    csvout(out/'mqx_init_words.csv',['offset','ram','value'],[(hx(i*4),hx(addr+i*4),hx(x)) for i,x in enumerate(vals)])
    assert vals[4]==0x407874bc

def protocol(b,out):
    try:
        from capstone import Cs,CS_ARCH_ARM,CS_MODE_ARM
        from capstone.arm import ARM_OP_IMM,ARM_OP_REG,ARM_OP_MEM,ARM_REG_PC,ARM_REG_INVALID,ARM_CC_AL,ARM_CC_INVALID,ARM_SFT_LSL,ARM_SFT_LSR
    except ImportError:
        print('Capstone missing; skipping optional serial frame index')
        return
    cs=Cs(CS_ARCH_ARM,CS_MODE_ARM);cs.detail=True;cs.skipdata=True
    lo,hi=0x4056c434,0x405726e4
    # Use exact aligned direct BL targets with a genuine push-LR prologue.
    candidates=Counter();callers=[]
    for o in range(0x52b000,len(b)-4,4):
        w=struct.unpack_from('<I',b,o)[0]
        if w>>28==15 or w&0x0f000000!=0x0b000000:continue
        imm=w&0xffffff
        if imm&(1<<23):imm-=1<<24
        site=o+DELTA;a=site+8+imm*4
        if lo<=a<hi:
            ins=next(cs.disasm(gel_slice(b,a,4),a),None)
            if ins and ins.mnemonic in ('push','stmdb') and 'lr}' in ins.op_str:
                candidates[a]+=1;callers.append((site,a))
    starts=sorted(candidates);csvout(out/'serial_function_xrefs.csv',['site_ram','function_ram'],[(hx(x),hx(y)) for x,y in callers])
    rows=[]
    # Linear symbolic constant propagation; all conditional stores and
    # unknown runtime-dependent fields remain explicitly tentative/unknown.
    for j,a in enumerate(starts):
        end=starts[j+1] if j+1<len(starts) else hi
        reg={};mem={};writes={};frames=[];pending=None;conditional=False
        def name(o):return cs.reg_name(o.reg)
        def get(o):
            if o.type==ARM_OP_IMM:return o.imm&0xffffffff
            if o.type!=ARM_OP_REG:return None
            v=reg.get(name(o))
            if not isinstance(v,int):return v
            if o.shift.type==ARM_SFT_LSL:v=(v<<o.shift.value)&0xffffffff
            elif o.shift.type==ARM_SFT_LSR:v>>=o.shift.value
            elif o.shift.type:return None
            return v
        def ea(ins,o):
            if o.type!=ARM_OP_MEM:return None
            m=o.mem
            base=ins.address+8 if m.base==ARM_REG_PC else reg.get(cs.reg_name(m.base))
            ix=0 if m.index==ARM_REG_INVALID else reg.get(cs.reg_name(m.index))
            if not isinstance(base,int) or not isinstance(ix,int):return None
            if o.shift.type==ARM_SFT_LSL:ix<<=o.shift.value
            elif o.shift.type==ARM_SFT_LSR:ix>>=o.shift.value
            elif o.shift.type:return None
            return (base+ix+m.disp)&0xffffffff
        for ins in cs.disasm(gel_slice(b,a,end-a),a):
            if not ins.id:continue
            m=ins.mnemonic;o=ins.operands
            # Compiler literal pools can occur between functions. Ignore
            # data-like words/conditional operations rather than infer paths.
            if ins.cc not in (ARM_CC_AL,ARM_CC_INVALID):
                if m.startswith('b'):conditional=True
                continue
            if m=='bl' and len(o)==1 and o[0].type==ARM_OP_IMM:
                t=o[0].imm
                if t==0x405b1fc0 and reg.get('r0')==TX:
                    n=reg.get('r1');mem[TX+n if isinstance(n,int) else -1]='CRC'
                if t==0x405b1ec8 and reg.get('r0')==TX:
                    n=reg.get('r1');op=mem.get(TX)
                    fmt=' '.join((f'{mem[TX+k]:02X}' if isinstance(mem.get(TX+k),int) else str(mem.get(TX+k,'?'))) for k in range(n)) if isinstance(n,int) and 0<n<=256 else ''
                    pending=[hx(a),hx(ins.address),hx(op) if isinstance(op,int) else '?',n if isinstance(n,int) else '?',fmt,'','','',candidates[a], 'linear; branches present' if conditional else 'linear']
                    frames.append(pending)
                if t==0x405b1de8 and reg.get('r0')==RX and pending:
                    n=reg.get('r1');pending[5]=hx(ins.address);pending[6]=n if isinstance(n,int) else {0x4056f094:'2*N+1',0x4056f1b8:'8*N+1'}.get(a,'?')
                for r in ('r0','r1','r2','r3','ip','r12','lr'):reg.pop(r,None)
                if t==0x405b1fc0:reg['r0']='CRC'
                continue
            if m=='cmp' and len(o)==2 and pending and pending[7]=='':
                x,y=get(o[0]),get(o[1])
                if x=='RX[0]' and isinstance(y,int):pending[7]=hx(y)
                continue
            if m.startswith('str') and len(o)==2:
                p=ea(ins,o[1]);v=get(o[0])
                # Track only stores to the known tx buffer and length.
                if p is not None and (TX<=p<TX+512 or p==LEN):
                    if m=='strb':mem[p]=v&255 if isinstance(v,int) else (v if v=='CRC' else '?')
                    else:mem[p]='?'
                continue
            if not o or o[0].type!=ARM_OP_REG:continue
            r=name(o[0])
            if m in ('ldr','ldrb','ldrh') and len(o)==2:
                p=ea(ins,o[1]);v=None
                if p is not None:
                    if o[1].mem.base==ARM_REG_PC and DELTA<=p<=DELTA+len(b)-4:v=u32(b,p)
                    elif p in mem:v=mem[p]
                    elif RX<=p<RX+512:v=f'RX[{p-RX}]'
                reg[r]=v
            elif m in ('mov','movs') and len(o)>=2:
                v=get(o[1])
                if len(o)==3 and isinstance(v,int) and o[2].type==ARM_OP_IMM:
                    rot=o[2].imm;v=((v>>rot)|(v<<(32-rot)))&0xffffffff
                reg[r]=v
            elif m.rstrip('s') in ('add','sub','and','orr','eor','lsl','lsr') and len(o)>=3:
                x,y=get(o[1]),get(o[2]);op=m.rstrip('s')
                if op in ('lsl','lsr') and isinstance(x,int) and isinstance(y,int) and y<32:
                    v=x<<y if op=='lsl' else x>>y
                elif op in ('add','sub','and','orr','eor') and isinstance(x,int) and isinstance(y,int):
                    v={'add':lambda:x+y,'sub':lambda:x-y,'and':lambda:x&y,'orr':lambda:x|y,'eor':lambda:x^y}[op]()
                else:v=None
                reg[r]=v&0xffffffff if isinstance(v,int) else None
            elif m not in ('push','pop','b','bx','tst','cmp','cmn'):
                reg[r]=None
        rows.extend(frames)
    csvout(out/'serial_frames.csv',['function_candidate_ram','send_site_ram','opcode_candidate','tx_requested_bytes','candidate_tx_bytes','receive_site_ram','rx_requested_bytes','first_rx0_compare','direct_bl_xrefs','analysis_limit'],rows)
    print('Serial:',len(starts),'directly referenced prologue candidates,',len(rows),'send-site candidates')

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('input',type=Path);p.add_argument('-o','--out',type=Path,default=Path('runtime_evidence'))
    p.add_argument('--extract',action='store_true',help='locally save decompressed data and web resources')
    a=p.parse_args()
    raw=read_input(a.input);assert sha(raw)==GEL_SHA,'Wrong firmware revision'
    b=decode(raw);a.out.mkdir(parents=True,exist_ok=True)
    blocks=startup(b,a.out,a.extract);resources(b,blocks,a.out,a.extract);protocol(b,a.out)
    print('Startup regions, CRC table and 30 web resources validated.')
if __name__=='__main__':main()
