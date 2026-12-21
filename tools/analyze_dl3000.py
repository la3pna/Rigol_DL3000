#!/usr/bin/env python3
"""Read-only DL3000 v1.05 GEL analysis. Python 3; optional Capstone for ARM call xrefs."""
import argparse, csv, hashlib, math, re, struct, zipfile
from collections import Counter
from pathlib import Path

GEL_SHA = 'a4f04fea98d3f8b509557c8f877c77f9a93d6aabfa6fe2e5103fa3cbfca8bb62'
DELTA = 0x3fffff8c
TREE, NODES, FUNCS, NCOMMANDS, TASKS = 0x70f1e4, 433, 0x75df7c, 351, 0x787530

def hx(n): return f'0x{n:08X}'
def addr(off): return off + DELTA
def off(a): return a - DELTA
def u32(b,o): return struct.unpack_from('<I', b,o)[0]
def read_input(path):
    if zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as z:
            names = [n for n in z.namelist() if n.lower().endswith('.gel')]
            if len(names) != 1: raise ValueError('Expected exactly one GEL in ZIP')
            return z.read(names[0])
    return path.read_bytes()
def decode(raw): return bytes((v-i-0x74)&255 for i,v in enumerate(raw))
def cstr(b,p):
    o=off(p)
    assert 0 <= o < len(b)
    e=b.index(0,o)
    return b[o:e].decode('ascii')
def save(out,name,header,rows):
    with (out/name).open('w',newline='',encoding='utf-8') as f:
        w=csv.writer(f); w.writerow(header); w.writerows(rows)
def ent(data):
    c=Counter(data); n=len(data)
    return -sum(k/n*math.log2(k/n) for k in c.values()) if n else 0

def run(raw,out,extract=False):
    sha=hashlib.sha256(raw).hexdigest()
    if sha != GEL_SHA:
        raise ValueError(f'Unsupported GEL revision (SHA256 {sha}); offsets are v1.05-specific')
    b=decode(raw)
    assert b[0x18:0x1e]==b'RIGOLL'
    assert u32(b,0x79b084)==addr(TREE) and u32(b,0x79b088)==addr(FUNCS)
    out.mkdir(parents=True,exist_ok=True)
    (out/'hashes.txt').write_text(f'GEL encoded SHA256: {sha}\nGEL decoded SHA256: {hashlib.sha256(b).hexdigest()}\nPayload SHA256: {hashlib.sha256(b[0x74:]).hexdigest()}\n')
    if extract:
        (out/'DL3000_decoded.gel').write_bytes(b)
        (out/'DL3000_ram_40000000.bin').write_bytes(b[0x74:])
        # Raw RGB565 crop: not a reconstructed complete UI.
        w,h=480,272
        crop=b[0x74:0x74+w*h*2]
        rgb=bytearray()
        for (v,) in struct.iter_unpack('<H',crop):
            rgb.extend(((v>>11)*255//31,((v>>5)&63)*255//63,(v&31)*255//31))
        (out/'RGB565_first_crop.ppm').write_bytes(('P6\n%d %d\n255\n'%(w,h)).encode('ascii')+rgb)
    save(out,'header_words.csv',['gel_offset','raw_le32','decoded_le32'],((hx(o),hx(u32(raw,o)),hx(u32(b,o))) for o in range(0,0x74,4)))
    vectors=[]
    labels=[]
    for i,name in enumerate(['Reset','Undefined','SWI','PrefetchAbort','DataAbort','Reserved','IRQ','FIQ']):
        o=0x28+4*i; a=u32(b,0x48+4*i)
        vectors.append([name,hx(o),hx(u32(b,o)),hx(a),hx(off(a)) if a!=0xffffffff else ''])
        if a!=0xffffffff: labels.append((hx(a),'vector_'+name,'ARM exception target'))
    save(out,'vectors.csv',['vector','gel_off','instruction','target_ram','target_gel_off'],vectors)
    tasks=[]
    for i in range(9):
        o=TASKS+i*32; tid,p,stack,prio,np,flags,param,ts=struct.unpack_from('<8I',b,o)
        name=cstr(b,np)
        tasks.append([hx(o),hx(addr(o)),tid,name,hx(p),hx(off(p)),stack,prio,hx(np),flags,param,ts])
        labels.append((hx(p),name,'MQX task entry'))
    assert b[TASKS+9*32:TASKS+10*32]==bytes(32)
    save(out,'tasks.csv',['gel_off','record_ram','task_id','name','entry_ram','entry_gel_off','stack_bytes','priority','name_ptr','flags','parameter','time_slice'],tasks)
    nodes=[]
    for i in range(NODES):
        o=TREE+i*16
        lp,sp,link,fl=struct.unpack_from('<4I',b,o)
        nodes.append((lp,sp,cstr(b,lp),cstr(b,sp),link>>16,link&65535,fl>>16,fl&65535))
    starts=list(struct.unpack_from('<'+'I'*NCOMMANDS,b,FUNCS))
    assert starts==sorted(set(starts))
    visited=set(); commands=[]
    def walk(i,path=(),short=()):
        while i!=65535:
            assert i not in visited and 0<=i<NODES
            visited.add(i)
            lp,sp,l,s,nxt,child,flags,hid=nodes[i]; p=path+(l,); sh=short+(s,)
            if flags in (0x100,0x101):
                assert hid<NCOMMANDS
                commands.append((hid,i,':'.join(p),':'.join(sh),flags))
            if child!=65535: walk(child,p,sh)
            i=nxt
    walk(0)
    assert len(visited)==NODES and sorted(c[0] for c in commands)==list(range(NCOMMANDS))
    save(out,'scpi_nodes.csv',['index','gel_off','ram','long_ptr','short_ptr','long','short','next_sibling','child','flags','handler_id'],((i,hx(TREE+i*16),hx(addr(TREE+i*16)),hx(lp),hx(sp),l,s,nxt,child,hx(flags),hid) for i,(lp,sp,l,s,nxt,child,flags,hid) in enumerate(nodes)))
    data=[]
    for hid,i,p,sh,flags in sorted(commands):
        a=starts[hid]; end=starts[hid+1] if hid+1<NCOMMANDS else 0x405371f8
        data.append([hid,i,p,sh,hx(flags),hx(FUNCS+4*hid),hx(a),hx(off(a)),end-a])
        nm='scpi_%03d_'%hid+re.sub(r'[^A-Za-z0-9_]+','_',p).strip('_')
        labels.append((hx(a),nm,p))
    save(out,'scpi_commands.csv',['handler_id','tree_node','long_path','short_path','flags','function_ptr_gel_off','handler_ram','handler_gel_off','span_to_next_bytes'],data)
    labels += [(hx(addr(TREE)),'SCPI_command_tree','433 x 16 bytes'),(hx(addr(FUNCS)),'SCPI_handler_table','351 x 4 bytes'),(hx(addr(TASKS)),'MQX_task_template_list','9 x 32 bytes plus terminator'),('0x4079EE80','boot_continue','Reset branch target')]
    more=[('0x405B1CE4','ssp0_init_candidate','Observed register configuration'),('0x405B1DE8','ssp0_receive_bytes_candidate','Reads SSP0 data register and stores bytes'),('0x405B1EC8','ssp0_send_bytes_candidate','Loads bytes and writes SSP0 data register'),('0x405B1FC0','serial_crc8_candidate','Byte table checksum, seed FF; table beyond GEL payload'),('0x4056C434','serial_handshake_candidate','Request response exchange, compares response byte'),('0x4056C4B4','serial_transaction_candidate','Checksum then SSP send and receive')]
    labels += more
    save(out,'ghidra_labels.csv',['ram','label','comment'],labels)
    # Aligned direct ARM BL candidates, with no CFG/reachability guarantee.
    target_names={int(a,16):n for a,n,_ in more}
    xrefs=[]
    for o in range(0x52b000,len(b)-4,4):
        w=u32(b,o)
        if w>>28==15 or w&0x0f000000!=0x0b000000: continue
        imm=w&0xffffff
        if imm&(1<<23): imm-=1<<24
        a=addr(o)+8+imm*4
        if a in target_names: xrefs.append([hx(addr(o)),hx(o),hx(a),target_names[a]])
    save(out,'serial_call_candidates.csv',['call_site_ram','gel_off','target_ram','target_label'],xrefs)
    # Exact string-pointer matches and PC-relative literal references.
    anchors=[(0x79bcbc,'analog_diag_format'),(0x813a60,'scpi_cmd_semaphore'),(0x813a70,'scpi_inq_semaphore'),(0x813a20,'calibration_backup'),(0x815ebc,'calibration_file'),(0x8139b0,'syslog'),(0x79b7bc,'lxi_socket_identifier'),(0x79beb4,'uffs_source_path'),(0x79cba0,'lwip_source_path'),(TREE,'scpi_tree'),(FUNCS,'scpi_handler_table')]
    refs=[]
    for k,name in anchors:
        pat=struct.pack('<I',addr(k))
        for m in re.finditer(re.escape(pat),b):
            lit=m.start()
            if lit%4: continue
            for o in range(max(0,lit-0x1008),min(lit+0x1000,len(b)-4),4):
                w=u32(b,o)
                if w>>28!=15 and w&0x0f7f0000==0x051f0000 and o+8+(w&4095)*(1 if w&0x800000 else -1)==lit:
                    refs.append([name,hx(k),hx(addr(k)),hx(lit),hx(o),hx(addr(o))])
    save(out,'literal_xrefs.csv',['anchor','anchor_gel_off','anchor_ram','literal_gel_off','instruction_gel_off','instruction_ram'],refs)
    # This is strictly a signature scan; false positives are possible.
    patterns={'ELF':b'\x7fELF','ZIP':b'PK\x03\x04','gzip_deflate':b'\x1f\x8b\x08','Xilinx_sync_BE':b'\xaa\x99\x55\x66','Xilinx_sync_LE':b'\x66\x55\x99\xaa','UBI':b'UBI#','SquashFS_LE':b'hsqs','PNG':b'\x89PNG\r\n\x1a\n','JPEG_APP0':b'\xff\xd8\xff\xe0','JPEG_APP1':b'\xff\xd8\xff\xe1'}
    sig=[]
    for name,p in patterns.items():
        hits=[m.start() for m in re.finditer(re.escape(p),b)]
        sig.append((name,p.hex(),len(hits),' '.join(hx(o) for o in hits[:100])))
    save(out,'signatures.csv',['signature','bytes','count','first_100_offsets'],sig)
    # Descriptive, not a section classifier.
    stats=[]
    for o in range(0,len(b),0x10000):
        block=b[o:o+0x10000]; words=[w[0] for w in struct.iter_unpack('<I',block[:len(block)//4*4])]
        stats.append([hx(o),len(block),round(ent(block),4),block.count(0),block.count(255),sum(0x40000000<=w<addr(len(b)) for w in words),sum((w&0x0f000000)==0x0b000000 and w>>28!=15 for w in words)])
    save(out,'blocks.csv',['gel_off','size','entropy_bits_per_byte','zero_bytes','ff_bytes','aligned_in_image_pointer_candidates','arm_bl_word_candidates'],stats)
    # PC-relative LDR literal pool candidates in code-rich areas; this does NOT establish reachable code.
    mmio=[]
    for lo,hi in [(0x52b000,0x620000),(0x6e0000,0x79ef00)]:
        for o in range(lo,hi,4):
            w=u32(b,o)
            if w>>28==15 or w&0x0f7f0000 != 0x051f0000: continue
            lit=o+8+(w&4095)*(1 if w&0x800000 else -1)
            if 0<=lit<=len(b)-4 and lit%4==0:
                v=u32(b,lit)
                if 0x80000000<=v<0x80100000:
                    mmio.append([hx(o),hx(addr(o)),hx(lit),hx(v)])
    save(out,'mmio_candidates.csv',['instruction_gel_off','instruction_ram','literal_gel_off','literal_value'],mmio)
    save(out,'mmio_pages.csv',['page_base','candidate_refs'],((hx(k),v) for k,v in sorted(Counter(int(x[3],16)&~0xfff for x in mmio).items())))
    terms=[b'Freescale MQX',b'LemonSharkPrj',b'UFFS',b'lwIP',b'CalDataBack.txt',b'CalData.txt',b'SysLog.txt',b'DL_RecordData',b'checkfs.txt',b'Scp_CmdSem4ID',b'Scp_InQSem4ID',b'DL3000Update.GEL',b'OppRef:',b'5555',b'webServer',b'tcpip_thread',b'2016DG']
    save(out,'string_anchors.csv',['term','count_case_insensitive','first_30_offsets'],((t.decode(),len(hits),' '.join(hx(m.start()) for m in hits[:30])) for t in terms for hits in [list(re.finditer(re.escape(t),b,re.I))]))
    try:
        from capstone import Cs, CS_ARCH_ARM, CS_MODE_ARM, CS_MODE_LITTLE_ENDIAN
        from capstone.arm import ARM_OP_IMM
    except ImportError:
        print('Capstone not installed; optional direct-call tables skipped.')
    else:
        cs=Cs(CS_ARCH_ARM,CS_MODE_ARM|CS_MODE_LITTLE_ENDIAN); cs.detail=True; cs.skipdata=True
        calls=[]
        for hid,i,p,sh,flags in sorted(commands):
            a=starts[hid]; end=starts[hid+1] if hid+1<NCOMMANDS else 0x405371f8
            for ins in cs.disasm(b[off(a):off(end)],a):
                if ins.mnemonic.startswith('bl') and (ins.mnemonic.startswith('blx') or ins.mnemonic in ('bl','bleq','blne','blhs','bllo','blmi','blpl','blvs','blvc','blhi','blls','blge','bllt','blgt','blle')) and ins.operands and ins.operands[0].type==ARM_OP_IMM:
                    calls.append([hid,p,hx(ins.address),ins.mnemonic,hx(ins.operands[0].imm), 'Thumb candidate' if ins.mnemonic.startswith('blx') else 'ARM candidate'])
        save(out,'scpi_direct_calls.csv',['handler_id','command','call_site_ram','instruction','target_ram','target_mode'],calls)
        save(out,'scpi_call_frequency.csv',['target_ram','call_sites','distinct_handler_count'],((t,n,len({row[0] for row in calls if row[4]==t})) for t,n in Counter(row[4] for row in calls).most_common()))
        # Linear disassembly of entry prefixes; literal data and unreachable paths can be included.
        entry_rows=[]
        for name,a in [('Reset',0x40795454),('boot_continue',0x4079ee80)]+[(t[3],int(t[4],16)) for t in tasks]:
            for ins in cs.disasm(b[off(a):off(a)+0x100],a):
                entry_rows.append([name,hx(ins.address),hx(off(ins.address)),ins.bytes.hex(),ins.mnemonic,ins.op_str])
        save(out,'entry_disassembly.csv',['entry','ram','gel_off','bytes','mnemonic','operands'],entry_rows)
        serial=[]
        for name,a,end in [('SSP0_init',0x405b1ce4,0x405b1de8),('SSP0_read',0x405b1de8,0x405b1ec8),('SSP0_write',0x405b1ec8,0x405b1fa4),('checksum8',0x405b1fc0,0x405b2018),('exchange_prefix',0x4056c434,0x4056c54c)]:
            for ins in cs.disasm(b[off(a):off(end)],a):
                serial.append([name,hx(ins.address),hx(off(ins.address)),ins.bytes.hex(),ins.mnemonic,ins.op_str])
        save(out,'serial_disassembly.csv',['routine','ram','gel_off','bytes','mnemonic','operands'],serial)
    print(f'Validated {len(tasks)} tasks, {len(nodes)} tree nodes, {len(commands)} commands; {len(mmio)} MMIO literal candidates.')
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('input',type=Path,help='Original v1.05 GEL or ZIP')
    p.add_argument('-o','--out',type=Path,default=Path('dl3000_evidence'))
    p.add_argument('--extract',action='store_true',help='Write decoded GEL and RAM payload locally')
    a=p.parse_args(); run(read_input(a.input),a.out,a.extract)
