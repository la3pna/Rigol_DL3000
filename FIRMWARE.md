# RIGOL DL3000 – firmware, system architecture and hardware

**Analysis of DL3000 Firmware Update v1.05 (00.01.05.00.01)**  
20 December 2026 – static binary analysis and documentation research.

See [CALIBRATION.md](CALIBRATION.md) for revision 3 (CalData, divisors, control coefficients and self-test), [RUNTIME_SPI.md](RUNTIME_SPI.md) for revision 2 (startup decompression, CRC, measurements and diagnostics), and [ADVANCED.md](ADVANCED.md) for revision 4 (list, transient and battery modes).

## 1. Summary

The DL3000 uses a two-part architecture: an ARM application processor handling the front panel, measurement data, user functions, I/O, storage and SCPI; and an analog board with an FPGA and power electronics. The firmware is a monolithic image containing graphics, ARM/Thumb code, an RTOS, tables and resources rather than a Linux root filesystem or standalone ELF.

Analysis reconstructed the application address map, reset entry, seven exception targets, nine statically declared MQX tasks, and the complete SCPI tree of **433 nodes and 351 command handlers**. Every command is mapped to a RAM address; 1,106 direct call sites were extracted within bounded wrapper intervals. Most wrappers invoke a common final routine. This provides an entry-point map beyond a simple strings scan.

DL3021 and DL3031 PCB photos show the same analog-board design/revision markings, but do not establish identical population, thermal capacity, measurement chains or factory calibration.

### Evidence grades

- **B (binary-confirmed):** reproducible from the supplied image.
- **F (photographic):** directly visible in linked photos, subject to legibility.
- **D (documented):** manufacturer documentation.
- **T (third-party):** independent project or report; not verified on an instrument.
- **H (hypothesis):** architectural interpretation not established by measurement or schematic.

## 2. Original package and version

| Object | Size or value |
|---|---|
| ZIP | 2,258,137 bytes |
| GEL | 8,587,599 bytes (0x83094F) |
| Binary version | 00.01.05.00.01 (GEL 0x813A40) |
| Release notes date | 2020-12-01 |
| Models named in package | DL3021, DL3021A, DL3031, DL3031A |
| ZIP SHA-256 | ff264e8a1c2dd651e6febe141d7b4fdaf43c80ec920e2a01daa3081377fe0718 |
| GEL SHA-256 | a4f04fea98d3f8b509557c8f877c77f9a93d6aabfa6fe2e5103fa3cbfca8bb62 |
| Decoded GEL SHA-256 | 2ba01ce9e0ea14c23c3150b50f45ed27a200eab828ff25d9a16ec6cbaf7efd81 |
| RAM payload SHA-256 | a2ba405931543f2fac37c15399d25e3579218f29f35fabfbaa4a41e868a03a8a |

Release history reports fixes in dynamic CC, frequency/pulse settings and overpower protection in the latest revision. Earlier 2020 fixes include SCPI frequency precision and current overshoot at turn-on; the 2019 revision expanded SCPI for battery, OCP and OPP. These are reasons to preserve and investigate protection behavior, not evidence of individual fixes' implementation.

The package contains a GEL, release notes, and update instructions (two UTF-16LE text files). Instructions describe FAT32 USB media, GEL in the root directory, and startup with the Help key. This is an update package, not a complete raw NAND/SPI/FRAM dump. A 2025 archive timestamp is not evidence of a new firmware build; the later DL3041 appears in a newer guide [4] but is not named in the package.

## 3. Decoding and binary format (B)

The GEL is byte-masked. The following transformation decodes this particular file:

```python
decoded = bytes((byte - index - 0x74) & 0xFF
                for index, byte in enumerate(encoded))
```

Index starts at the beginning of the GEL. This is reversible obfuscation rather than cryptographic security; it says nothing about other update authentication or integrity checks. ASCII strings, structures, instructions, graphics and pointers across the file validate the transformation.

### Header: 0x00–0x73

Offsets in this report refer to the entire decoded GEL unless otherwise specified. Header fields are not fully understood.

| GEL offset | Decoded value | Status |
|---|---|---|
| 0x00 | 0x899AAE2D | Unknown; raw bytes A1 23 10 00 |
| 0x04 | 0x4F594000 | Unknown |
| 0x08 | 0 | Unknown |
| 0x0C | 0x0083091E | 49 less than file size; semantics unknown |
| 0x10–0x17 | zero | Unknown |
| 0x18 | RIGOLL | Signature |
| 0x20–0x27 | zero | Unknown |
| 0x28–0x47 | ARM vector instructions | Partially reserved |
| 0x48–0x67 | 8 target pointers | Reset and exceptions |
| 0x68 | 0x00000101 | Unknown |
| 0x6C | 0x00000040 | Unknown |
| 0x70 | 0xBD088300 | Unknown |
| 0x74 | Main image start | RAM base 0x40000000 |

Standard CRC32 did not match the simple examined ranges. Unknown words cannot yet be identified as CRC, model ID, signature or length fields. No repacking or flashing was performed.

### Address map (B)

```text
RAM = GEL_offset + 0x3FFFFF8C
GEL_offset = RAM - 0x3FFFFF8C
payload_offset = GEL_offset - 0x74
```

Remove the first 0x74 bytes for flat binary import at **0x40000000**. Payload size 0x8308DB bytes spans RAM 0x40000000–0x408308DA inclusive. Header vectors sit outside this image; runtime placement by the bootloader is unknown. The mapping was confirmed by SCPI tables, strings, tasks and reset code and agrees with the i.MX28 external-memory window [6].

| GEL region (approximate where indicated) | Contents |
|---|---|
| 0x000074–approx. 0x52B000 | Extensive RGB565 graphics, low-entropy data, and some code (e.g. Thumb 0x40421080) |
| 0x52B89C–0x53726B | SCPI wrappers (351 pointers; final interval bounded by common final routine) |
| approx. 0x52B000–0x620000 | Code-rich region, not formal sections |
| approx. 0x6E0000–0x7A0000 | Mixed code, tables, constants and source path strings |
| 0x70F1E4–0x710CF3 | SCPI tree |
| 0x75DF7C–0x75E4F7 | SCPI handler pointers |
| 0x787530–0x78764F | MQX task table |
| 0x7954C8 | ARM reset code |
| 0x79EEF4 | Further startup |
| approx. 0x810000–end | String tables and unidentified data |

Some rows overlap because they specify subregions. Full linker layout and dynamic allocations remain unknown. Revision 2 identifies three zeroed RAM regions and two initialized segments.

### Graphics (B)

The payload beginning at GEL 0x74 is interpretable as little-endian RGB565 with a 480 × 2-byte stride. Direct visualization confirmed grids, panel boundaries, tables and GPIB/USB/RS232/LAN graphics, consistent with the reported 480 × 272 display [7]. Images have varying heights, are tightly packed, and are not standard PNGs or necessarily complete screens. The analysis tool optionally exports the first 480 × 272 crop as a PPM locally.

### Signature scan (B)

No matches for ELF, ZIP, gzip, standard Xilinx sync words in the two tested byte orders, UBI, SquashFS or PNG. One JPEG APP1-like match at 0x81CD73 lacks a normal Exif header and was not identified as a complete JPEG. The startup decompression subsequently recovered 30 web resource entries in initialized RAM (see RUNTIME_SPI.md). Absence of a signature does not establish absence of transformed or compressed files/FPGA data.

## 4. Processor, startup and operating system

### CPU

Binary evidence: little-endian ARM, ARM exception vectors, CP15, ARM/Thumb interworking and i.MX28-compatible peripheral addresses. A DL3031 independent report identifies NXP/Freescale i.MX283 ARM926EJ-S [7]. Manufacturer sources [5,6] describe the ARM926EJ-S core and i.MX283 display, Ethernet, USB and SPI controllers. The platform family is strongly supported; the exact chip and configured clock should be verified on the CPU board.

### Reset and exceptions (B)

The vector block mainly uses ARM `LDR PC, [PC,#0x18]` with absolute target pointers, and an FFFFFFFF reserved slot.

| Vector | RAM target | GEL offset |
|---|---|---|
| Reset | 0x40795454 | 0x7954C8 |
| Undefined | 0x4057C698 | 0x57C70C |
| SWI | 0x4057C6D0 | 0x57C744 |
| Prefetch abort | 0x4057C708 | 0x57C77C |
| Data abort | 0x4057C740 | 0x57C7B4 |
| IRQ | 0x4057C7B0 | 0x57C824 |
| FIQ | 0x4057C7F0 | 0x57C864 |

Reset sets CP15 controls and processor modes, initializes banked stack pointers, then branches to 0x4079EE80. Further startup:

```text
4079EE80  boot_continue
4079EE84  BL  4079EEAC
4079EE90  BLX 4079EEB4  (Thumb)
4079EE9C  BL  4079BDF8
4079EEA0  BL  405F74DC
4079EEA4  BL  405C11EC
```

This is application startup, not the identified i.MX boot ROM or factory SPI bootloader.

### RTOS and task templates (B)

The string `Freescale/Freescale MQX` is at 0x81195C. The nine 32-byte records and zero terminator at GEL 0x787530 (RAM 0x407874BC) match MQX task-template conventions. Internal project name LemonSharkPrj appears in source paths.

| ID | Task | Entry RAM | Stack bytes | Priority |
|---:|---|---|---:|---:|
| 5 | SystemInitTask | 0x4077122C | 2000 | 2 |
| 6 | KeyProcTask | 0x4079AF58 | 2000 | 9 |
| 7 | GuiProcTask | 0x4079FEA4 | 2000 | 8 |
| 9 | SsmProcTask | 0x407999C0 | 3000 | 4 |
| 8 | FuncProcTask | 0x40772D18 | 5000 | 10 |
| 10 | ParseProcTask | 0x4079AFB8 | 5000 | 6 |
| 11 | PeriodicProcTask | 0x407970D4 | 2000 | 9 |
| 12 | usbTask | 0x407723F0 | 2500 | 3 |
| 14 | SaveFileTask | 0x40576AE0 | 2500 | 11 |

Record = eight LE32 words: ID, entry, stack bytes, priority, name pointer, attributes/flags, parameter, timeslice (last fields inferred from MQX conventions). First task flags=1, others=0; parameter/timeslice are all zero. Lower MQX priority numbers usually imply higher priority. The list may omit runtime-created threads: tcpip_thread, webServer and mDNS names are also present.

Inferred roles: SystemInitTask configures services/tasks; KeyProcTask handles panel input; GuiProcTask renders data; SsmProcTask probably implements state-machine logic (abbreviation not verified); FuncProcTask hosts function logic; ParseProcTask remote commands; PeriodicProcTask periodic work; usbTask and SaveFileTask I/O/storage. Actual queues and task interactions require cross-references. SCPI semaphore names Scp_CmdSem4ID and Scp_InQSem4ID are present.

### i.MX28 peripherals (B + D)

A limited scan of two code-rich intervals yields 241 PC-relative ARM LDR candidates loading constants in 0x80000000–0x800FFFFF. Page grouping below uses NXP reference manual [6] names; linear scanning includes unknown data and these are not verified register-operation counts.

| Base | NXP block | Candidate references |
|---|---|---:|
| 0x80004000 | APBH DMA | 1 |
| 0x8000A000 | BCH ECC | 3 |
| 0x8000C000 | GPMI NAND | 10 |
| 0x80010000 | SSP0 (SPI/SD/MMC) | 6 |
| 0x80018000 | PINCTRL | 87 |
| 0x8001C000 | DIGCTL | 1 |
| 0x80024000 | APBX DMA | 7 |
| 0x8002A000 | PXP pixel processor | 20 |
| 0x80030000 | LCDIF | 38 |
| 0x80040000 | CLKCTRL | 22 |
| 0x80044000 | POWER | 8 |
| 0x8006A000 | UARTAPP0 | 1 |
| 0x80072000 | UARTAPP4 | 2 |
| 0x80080000 | USB controller 0 | 6 |
| 0x800F0000 | ENET | 29 |

IRQ code also references ICOLL 0x80000000. These are strong platform indicators and useful starting points for SPI, GPIO and display analysis, not identification of external chip-selects or peripherals.

## 5. Reconstructed SCPI command tree (B)

Both links and handler pointers are validated.

```text
GEL 0x70F1E4 = RAM 0x4070F170: 433 × 16-byte records
GEL 0x75DF7C = RAM 0x4075DF08: 351 × 4-byte handlers
GEL 0x79B084/88: adjacent pointers to both tables
```

Each node consists of four LE32 words: long-name pointer, short-name pointer, link word (upper 16=next sibling, lower 16=child), flags/handler word. 0xFFFF denotes no link. All 433 nodes are reachable from node zero without cycles or duplicate visits. Terminal flags 0x100 (313) or 0x101 (38) have unresolved semantic differences. Low 16 bits of terminal word hold handler ID; IDs 0–350 occur exactly once.

| Top branch | Terminals |
|---|---:|
| SOURce | 155 |
| DEBug | 52 |
| SYSTem | 43 |
| CALibration | 30 |
| FETCh | 13 |
| MEASure | 13 |
| LXI | 10 |
| STATus | 9 |
| TRIGger | 3 |
| PROJ | 3 |
| LIC | 3 |
| Standard commands (*) | 17 |
| **Total** | **351** |

Internal branches may be hidden, factory-sensitive, state-dependent or unsupported on some models. The static tree is not a recommended command set. Consult the official programming guide [3] for documented commands and arguments; no experimental calibration, service or license commands were executed.

| Handler ID | Command | Handler RAM | Main subsequent call (candidate) |
|---:|---|---|---|
| 4 | *IDN? | 0x4052B8C8 | 0x4053A520 |
| 39 | MEASure:VOLTage:DC? | 0x4052BE08 | 0x4053AE30 |
| 42 | MEASure:CURRent:DC? | 0x4052BE98 | 0x4053AEE4 |
| 55 | SOURce:INPut:STATe | 0x4052C1A0 | 0x4053B508 |
| 61 | SOURce:FUNCtion | 0x4052C488 | 0x4053B7C8 |
| 68 | SOURce:CURRent:LEVel:IMMediate | 0x4052C7A0 | 0x4053BF30 |
| 94 | SOURce:CURRent:TRANsient:FREQuency | 0x4052DBB8 | 0x4053F988 |

IDN calls 0x4053A520 then 0x405371F8. Measurement wrappers call their measurement/format layers and finish at 0x405371F8 on success. Source wrappers process arguments before function-specific calls. 0x405371F8 appears in 338/351 wrappers (likely final/result handling); 0x40537F54 and 0x40537F60 each appear in 208 (likely argument handling).

Call indexing uses linear ARM disassembly between increasing handler pointers. It is not a complete control-flow/call graph: inline literals, conditional branches and indirect calls are incompletely analyzed. CSV records contain actual call-site addresses. Long/short paths reflect tree nomenclature, not necessarily optional parser levels.

## 6. Communications, storage and firmware modules

### Network and USB (B)

lwIP occurs 27 times, with source paths for Ethernet, ARP, IPv4, DHCP, AutoIP, ICMP, TCP, UDP, sockets and buffers. LXI identification, VXI-11, web server, mDNS/DNS-SD and LXI XML are identified. XML at 0x79B7BC gives socket port **5555**. This is static evidence, not a network scan. LAN activation and protocols may depend on models/options.

USB host includes EHCI and mass-storage strings; device-stack references also occur. USB updates are documented; the division of responsibility between bootloader and application remains unknown.

### NAND and FRAM (B/D)

UFFS appears in the NAND source path at 0x79BEB4, indicating a NAND filesystem component. The executable image is not thereby a raw UFFS dump with OOB/ECC.

| String | Example GEL offset | Interpretation |
|---|---|---|
| CalDataBack.txt | 0x813A20 | Calibration backup |
| CalData.txt | 0x815EBC | Calibration file |
| SysLog.txt | 0x8139B0 | System log |
| DL_RecordData | 0x8139D0 | Measurement/record data |
| checkfs.txt | 0x8161EC | Filesystem-check candidate |
| c:/DL3000Update.GEL | 0x812498 | Update path |
| Scp_CmdSem4ID | 0x813A60 | SCPI semaphore |

Revision 3 describes both CalData files. The user guide identifies internal Disk C and external Disk D, but actual instrument content is unknown. Rigol's declassification guide [2] lists FRAM for persistent settings/calibration/license data, NAND for system and FPGA firmware and SPI flash for bootloader. Preserve device-specific calibration.

### Diagnostics and analog control (B/H)

The image has SPI communication errors at 0x722E17 and OVP (0x7228BD), OCP (0x7228E5), OPP (0x722D9C), OTP and reverse-polarity alarms. A diagnostic format at 0x79BCBC names OppRef, VmonTrig, ImonTrig, OcpRef, OvpRef, Temp1 and Temp2. These are search anchors rather than FPGA register/node maps. FPGA and dedicated analog circuitry likely provide faster real-time paths than MQX, but independent comparators/protection, update rate and signal encoding require further verification.

### SSP0 transport (B/H)

| RAM address | Function | Observation |
|---|---|---|
| 0x405B1CE4 | Initialization | Register configuration, GPIO-like helpers, SSP0 CONTROL/TIMING |
| 0x405B1DE8 | Receive | Read 0x80010090, store buffer byte, poll status with bounded wait |
| 0x405B1EC8 | Transmit | Read buffer byte, write 0x80010090, poll status |
| 0x405B1FC0 | Table CRC-8 | init 0xFF, polynomial 0x31, index accumulated value XOR next byte |
| 0x4056C434 | Handshake/recovery | Send/receive, retry on mismatch |
| 0x4056C4B4 | Transaction candidate | Build packet, CRC, transmit and receive |

RAM 0x405B1FBC holds SSP0 DATA pointer 0x80010090, loaded at 0x405B1F44 and written at 0x405B1F48. Receive at 0x405B1E5C references the same register and stores the low byte. CRC table pointer 0x405B2018 → 0x40A02A88 is outside the file payload. Revision 2 reconstructs all 256 table entries from compressed initialization data (poly 0x31, init 0xFF, no reflection or final XOR).

Numerous BL calls between 0x4056C434 and 0x405726A0 invoke TX/RX. The independent SPI-to-FPGA report [7] supports this being the FPGA link, but physical receiver and full command semantics remain unverified. See serial_call_candidates.csv, serial_disassembly.csv and literal_xrefs.csv. This CRC applies to transport, not the unresolved GEL integrity check.

Other XREFs: ParseProcTask loads tree/handler pointers at 0x4079AFC0 and 0x4079AFC8, calls 0x4053A1FC. SCPI semaphore names are referenced at 0x40539F40 and 0x40539F64. CalData.txt and CalDataBack.txt have literal loads at 0x407712AC and 0x407712BC.

## 7. Physical architecture

See [HARDWARE.md](HARDWARE.md) for PCB photos, markings, memory, architecture, model differences and caveats. Links reference original photos without redistribution. The CPU platform is reported i.MX283 and independently supported by register mappings; Spartan-6, MOSFETs, cooling and transformer are visible on the analog board. Both photographed examples bear DL3000L_AnalogBoard_V01.01, 2016-10-26, which does not prove equal ratings. The memory guide has reused DG1000Z page text and ambiguous DDR2 units. No separate FPGA bitstream was identified in GEL. Neither photos nor CPU binary provide a complete schematic.

## 8. Further reverse engineering

### 8.1 Ghidra setup

```sh
python -m pip install capstone
python tools/analyze_dl3000.py /path/to/DL3000_Firmware_Update_v1.05.zip --out extracted --extract
```

1. Import extracted/DL3000_ram_40000000.bin as Raw Binary, ARM little-endian 32-bit ARMv5T/ARMv5 (often ARM:LE:32:v5t) at 0x40000000 with default compiler convention if unknown.
2. Define functions at 0x40795454 and remaining six exception targets; header vectors are in decoded GEL.
3. Set Thumb context for 0x4079EEB4 from the BLX. Avoid disassembling graphics/data as global ARM code.
4. Import evidence/ghidra_labels.csv using the supplied Ghidra Jython script. It was syntax-checked but not run within Ghidra. See RUNTIME_SPI.md for reconstructed RAM blocks.
5. Define data types and use startup/task/parser XREFs to guide analysis.

```c
/* Reconstructed layouts, not original source code. */
typedef struct {
    uint32_t id, entry, stack_bytes, priority;
    uint32_t name_ptr, attributes, parameter, timeslice;
} DL_TaskTemplate;

typedef struct {
    uint32_t long_name_ptr, short_name_ptr;
    uint16_t child, next_sibling;
    uint16_t handler_id, flags;
} DL_ScpiNode;
```

### 8.2 Entry points

| Objective | Entry points | Investigate |
|---|---|---|
| Boot/RTOS | 0x40795454, 0x4079EE80, 0x4077122C | Init, task creation, scheduler |
| SCPI | 0x4079AFB8, 0x4070F170, 0x4075DF08 | Dispatcher, semaphores, errors, replies |
| Measurement | 0x4053AE30, 0x4053AEE4 | Cache reads/scaling, freshness |
| Setpoints | 0x4053BF30, 0x4053F988 | Command to control module |
| State machine | 0x407999C0, 0x40772D18, 0x407970D4 | Modes, periodic processing |
| FPGA transport | 0x405B1CE4, 0x405B1DE8, 0x405B1EC8, 0x4056C434 | SPI, buffers, chip select, protocol |
| Storage | 0x40576AE0, UFFS strings, NAND MMIO | Formats, partitions, calibration |
| GUI | 0x4079FEA4, 0x40000000 | Resources and drawing |

Static research entry points, not recommended changes to protection settings.

### 8.3 Open questions

Full CPU decompilation and types; header/integrity/authentication and updater call flow; separate bootloader, NAND layout, FRAM formats and FPGA bitstream/RTL; exact analog schematic and IC identities; FPGA register mapping; complete display resource catalogue; and physical validation. No firmware modifications, physical instrument communication or protection testing were performed. These findings provide a reproducible static map, not original source or a factory service schematic.

## 9. Sources

Primary source: supplied v1.05 firmware ZIP, GEL and accompanying text files. Binary-confirmed findings and CSV datasets are locally reproducible.

1. [Rigol DL3000 Data Sheet](https://beyondmeasure.rigoltech.com/acton/attachment/1579/f-0778/1/-/-/-/-/DL3000_DataSheet_EN.pdf) – models and ratings.
2. [Rigol DL3000 Declassification Guide](https://cdn-aorpci9.actonsoftware.com/acton/cdna/1579/f-3a451199-f2d3-47d5-9ffb-641e2377ab4d/1/0/DL3000_Declassification%20Guide.pdf) – memory purposes; reused page/layout caveats.
3. [Rigol DL3000 Programming Guide](https://int.rigol.com/Images/DL3000_ProgrammingGuide_EN_tcm7-3979.pdf) – documented SCPI commands.
4. [Rigol DL3000 User Guide](https://www.rigol.com/dam/global/downloads/brochures/en/user-manual/dc-load/DL3000_UserGuide_EN.pdf) – functions, models, safety and specifications, including later DL3041 not named in v1.05.
5. [NXP i.MX28 datasheet](https://www.nxp.com/docs/en/data-sheet/IMX28CEC.pdf) – CPU, peripherals and variants.
6. [NXP i.MX28 reference manual](https://www.nxp.com/docs/en/reference-manual/MCIMX28RM.pdf) – memory and register maps.
7. [Independent DL3031 project, aioscilloscope](https://aioscilloscope.com/rigol-dl3031/) – reported CPU, DDR2, ADC, SPI and screen details, secondary evidence.
8. [AMD/Xilinx Spartan-6 family overview DS160](https://docs.amd.com/v/u/en-US/ds160) – FPGA family.
9. [EEVblog DL3021/DL3031 discussion](https://www.eevblog.com/forum/testgear/dl3021-to-dl3031-conversion-discussion/msg4004695/#msg4004695), [DL3021 album](https://imgur.com/a/Kjg2z5o), [DL3031 album](https://imgur.com/a/OFUONn9) – direct photographic evidence.

Sources visited 20 December 2026.
