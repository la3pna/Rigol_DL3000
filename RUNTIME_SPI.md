# DL3000 v1.05 – RAM initialization, SPI, measurements and diagnostics

Revision 2, 20 December 2026. Static analysis of GEL SHA-256 `a4f04fea98d3f8b509557c8f877c77f9a93d6aabfa6fe2e5103fa3cbfca8bb62`. Hex RAM addresses throughout; GEL file offset = RAM − 0x3FFFFF8C. B=binary-confirmed, H=hypothesis. No instrument connection, live bus capture, modification or flashing.

## 1. Startup and scatter-loading (B)

Thumb dispatcher 0x4079EEB4 processes relative linker descriptors at 0x407A0C10–0x407A0C67. These are internal structures without ELF headers. Thumb 0x40421080 zeros three regions; Thumb 0x407799F0 expands two. Function pointers have bit 0 set.

| Type | Source | Source bytes | Destination | Destination bytes |
|---|---|---:|---|---:|
| Zero | — | — | 0x40A30970 | 2,725,500 |
| Zero | — | — | 0x41C00000 | 279,824 |
| Zero | — | — | 0x00018000 | 4,512 |
| Expand | 0x40818E60 | 96,858 | 0x40A01900 | 192,624 |
| Expand | 0x408308BA | 3 | 0x40CCA000 | 4 |

CRC tables, web resources and initialized data are not stored untransformed at their runtime addresses. A linear Ghidra image alone lacks them. Thumb code also exists within a previously broadly classified graphics-heavy region.

### Compression (B)

Reimplementation from disassembly, without assuming a standard format:

1. Read token T. Literal code L=T&3; if L=0, read next byte and add 3. Copy L−1 literal bytes.
2. Match code M=T>>4; if M=15, read extension byte and add 15. This extension precedes literal data.
3. Copy literals. If M is nonzero read low distance byte; high=(T>>2)&3, with an additional byte read when high=3.
4. Copy M+2 bytes from expanded output at the given distance, allowing overlap.
5. Both streams consume exactly declared source/destination lengths: 7,054 tokens in first, one token producing four zero bytes in second.

First segment SHA-256: `1410cef3200e4d13389da122c891b2bc0a0fbd908cb66da1356bca3a67dc8238`. Second: `df3f619804a92fdb4057192dc43dd748ea778adc52bc498ce80524c014b81119`.

MQX init record 0x40A3069C has 12 words, copied to stack at 0x4079BDF8 then passed to 0x407716E8. Word +0x10 points to task templates 0x407874BC. 0x40CCA000 and 0x411FFFFF may be memory bounds; exact semantics unresolved. See evidence/runtime/mqx_init_words.csv.

## 2. SPI transport (B for ARM, H for physical FPGA link)

| Address | Function |
|---|---|
| 0x405B1CE4 | SSP0 initialization |
| 0x405B1DE8 | SSP0 RX |
| 0x405B1EC8 | SSP0 TX |
| 0x405B1FC0 | Table CRC |
| 0x4056C434 | Handshake/recovery |
| 0x40A30C94 | TX buffer |
| 0x40A32C08 | RX buffer |
| 0x40CC9F8F | Byte-length variable |
| 0x40CC9F8E | Shadow control byte, bits unresolved |

SSP0 DATA=0x80010090 loaded by 0x405B1F44 and written by 0x405B1F48. PCB photos and third-party observations support FPGA as external receiver, but physical connectivity has not been traced or measured (HARDWARE.md and FIRMWARE.md sources [5–7]).

CRC table 0x40A02A88 (literal at 0x405B2018): all 256 entries match MSB-first polynomial 0x31, init 0xFF, XORout=0, no reflection. ASCII 123456789 → 0xF7. This is transport CRC, not GEL integrity. TX typically opcode, payload, CRC. Multi-byte payloads are often big-endian; **exception:** A0 list payload uses two little-endian halfwords, upper half first, then a little-endian duration u32 (ADVANCED.md). RX usually begins with echoed opcode; some write transactions expect a one-byte response. No general RX CRC found.

0x4056C434 sends 0x00 alone, requests 3 bytes, tests RX[1]==0xBD, with retries/counter. 0x4056C4B4 and 0x4056C5EC use ordinary two-byte requests. FuncProcTask init 0x40772D18 calls SSP0 init, handshake and config/version-related routines.

### Catalogue and limitations

evidence/runtime/verified_calls.csv has 18 hand-selected instruction-verified BLs; runtime_labels.csv holds analytical labels.

serial_frames.csv indexes 154 send calls, 153 associated receives, and 58 distinct opcode candidates. Capstone analysis of 91 directly referenced prologue candidates (78 contain send sites) is an index, not a protocol specification or emulated trace. Linear constant propagation misses branches and may retain stale buffer bytes or misidentify boundaries. Question marks indicate unknowns. First send 0x4056C8EC requests 18 bytes vs retry 0x4056C940 17; 0x4056EE84/0x4056F8CC have different observed retry opcodes C5/C4, CE/CD. Neither intentionality nor runtime defect is established.

| Opcode | Function | Initial TX/RX lengths |
|---|---|---|
| 00 | 0x4056C434, handshake | 1/3 |
| 00 | 0x4056C4B4, version-related | 2/3 |
| 01 | 0x4056C5EC, version-related | 2/3 |
| 03 | 0x4056C98C | 4/1 |
| 04 | 0x4056C7BC, six parameters | 18/1 |
| 07 | 0x4056F094, read | 2/(2*N+1) |
| 08 | 0x4056F1B8, measurement | 2/(8*N+1) |
| 09 | 0x4056F2E0 | 2/5 |
| 0A | 0x4056F3D8, diagnostics | 2/46 |

N is a uint16 receive-length argument, not a byte sent with opcode. External sample-count mechanism unresolved. Revision 4 adds decoding for A0–A4, 02 status, 09 temperature and 0E elapsed counts.

## 3. Measurement data and SCPI (B)

FuncProcTask 0x40772D18 → main loop 0x40772FD0 → 0x40586808 → 0x405C974C (batch) and 0x405CA65C (single). Both use 0x4056F1B8, opcode 08.

N=1: 9 response bytes, echo 08 followed by BE32 current word RX[1..4] and BE32 voltage word RX[5..8]. Bit 31 separate from unsigned magnitude. Physical meaning of the flag remains unverified (revision 3 supports range selection).

N=20: 161 bytes. First 20 words after echo belong to first channel, next 20 second channel. Batch code calculates min/max/mean conditional on flags. It also reads divisor u16 at 0x40CC9F2C (25 or 21), selected from 0x40571D6C float comparisons around 45–55 and 55–65. Line-frequency compensation plausible but unproven.

Measurement cache 0x40A34B7C:

| Offset | Type | Interpretation |
|---|---|---|
| 0x00 | float32 | V DC |
| 0x04 | float32 | V max |
| 0x08 | float32 | V min |
| 0x10 | float32 | I DC |
| 0x14 | float32 | I max |
| 0x18 | float32 | I min |
| 0x1C | float32 | P |
| 0x20 | float32 | R |
| 0x24 | float32 | Temperature 1 (revision 4) |
| 0x28 | float32 | Temperature 2 (revision 4) |
| 0x2C | uint32 | I integer quotient before scaling (corrected in revision 3) |
| 0x30 | uint32 | V integer quotient before scaling (corrected in revision 3) |

0x405CA6D0/0x405CA728 store quotients; 0x405CA9A8 multiplies V and I; 0x405CAA04 divides for R (zero if I zero). MEAS/FETCh handlers read the same cache then float-to-double and text format. A query is not evidence of a new synchronous ADC conversion. Waveform reader 0x4053B050 iterates 400 entries from 0x40A34BE0. Battery cache 0x40A38860: capacity+0, Wh+4, times+8/+12/+16 (reader 0x4053B110).

### Scaling and calibration (B/H)

0x4056E6A4 converts integer magnitude to double, multiplies with one of four double constants, returns float.

| Channel | r2=1 branch | Other branch |
|---|---:|---:|
| I | 7.952690598529017e-6 | 7.228851749232516e-7 |
| V | 1.4834643294491963e-5 | 1.3486147730716929e-6 |

Constants at 0x4056EA28, EA30, EA38, EA40. These are precalibration factors, not documented ADC units/specifications. 0x4059119C selects calibration index using float thresholds; 0x4056BA80 and 0x405A8F64 multiply/add for piecewise-linear correction.

Calibration base 0x40A37B2C is zero-initialized; unit-specific values must load or be calculated at runtime and are not supplied by GEL.

| Channel/alternative | Threshold address | Count | Slope base+ | Offset base+ |
|---|---|---:|---|---|
| I A | 0x40A37E38 | 30 | 0x21C | 0x294 |
| I B | 0x40A37F50 | 20 | 0x384 | 0x3D4 |
| V A | 0x40A38490 | 30 | 0x874 | 0x8EC |
| V B | 0x40A385D0 | 25 | 0x9DC | 0xA40 |

V branch at 0x405CA7A0; I branch at 0x405CA8E4/0x405CA974. Names A/B are analytical. See CALIBRATION.md for expanded analysis.

## 4. Internal diagnostics (B)

*TST? wrapper ID 11 → 0x4053A574. Acquisition 0x405C9408 → 0x4056F3D8 (0A) → 0x40587B2C. Decodes twelve BE16 values and scales to floats at 0x40A388E0+4i, status flags 0x40A38914+i. Format 0x4079BC48 maps seven flags to names:

| i | RX byte pair | Name | Float address | Flag address |
|---:|---|---|---|---|
| 0 | 1,2 | OppRef | 0x40A388E0 | 0x40A38914 |
| 1 | 4,5 | VmonTrig | 0x40A388E4 | 0x40A38915 |
| 2 | 7,8 | ImonTrig | 0x40A388E8 | 0x40A38916 |
| 3 | 10,11 | Unnamed | 0x40A388EC | 0x40A38917 |
| 4 | 13,14 | OcpRef | 0x40A388F0 | 0x40A38918 |
| 5 | 16,17 | OvpRef | 0x40A388F4 | 0x40A38919 |
| 6 | 25,26 | Temp1 | 0x40A388F8 | 0x40A3891A |
| 7 | 28,29 | Temp2 | 0x40A388FC | 0x40A3891B |
| 8 | 31,32 | Unnamed | 0x40A38900 | 0x40A3891C |
| 9 | 34,35 | Unnamed | 0x40A38904 | 0x40A3891D |
| 10 | 37,38 | Unnamed | 0x40A38908 | 0x40A3891E |
| 11 | 40,41 | Unnamed | 0x40A3890C | 0x40A3891F |

OPP/OCP/OVP likely overpower/overcurrent/overvoltage references; physical connections and units unresolved. CALIBRATION.md documents the subsequent scale/threshold analysis. Not all 46 bytes interpreted, and this is not a recommendation to change protection or send internal frames.

## 5. Setpoint code (partially mapped)

| SCPI family | Handler | Relevant subsequent function |
|---|---|---|
| SOUR:CURR:LEV:IMM | 0x4053BF30 | 0x40563E68 (mode branch), 0x4055FE6C other |
| SOUR:VOLT:LEV:IMM | 0x4054027C | 0x40560254 |
| SOUR:RES:LEV:IMM | 0x40540CF8 | 0x40560788 |
| SOUR:POW:LEV:IMM | 0x405417B8 | 0x40560A18, 0x40560A4C |

Current code 0x40563E68 validates/converts before opcode 04 call at 0x40563F6C. Voltage 0x40560254 calls opcode 03 (0x4056C98C) at 0x40560464. R/P paths include float division. These application code observations are not a closed-loop characterization or full register map. Calibration/protection functions have not been altered.

## 6. Static web-server resources (B)

30 × 24-byte descriptors at 0x40A2FBA4–0x40A2FE73: ID, pathname pointer, resource pointer, length, callback pointer, field5 (zero). 6 CSS, 7 HTML, 15 JPEG, 2 XML/XSD-named resources. All 15 JPEGs decoded in Pillow. Resource lengths derive from table. XML/XSD files were rejected as malformed by standard parser, potentially templates requiring substitution/encoding; not repaired. Callbacks NetworkSettings 0x4070CEAC, NetworkStatus 0x4070C904, WelcomePage 0x4070C3F4. No HTTP security/live-server analysis. evidence/runtime/web_resources.csv includes per-object SHA-256. Original graphics, HTML and firmware blocks are not redistributed.

## 7. Reproduction and further work

```sh
python tools/analyze_runtime.py DL3000_Firmware_Update_v1.05.zip -o evidence_local/runtime
```

Capstone optional but needed for automatic serial candidate indices. --extract locally materializes initialized segments and web resources from the supplied firmware. No flashing, write commands, network connection or product bypass. Checks input hash, output lengths, CRC table and resource format.

Ghidra: import payload at 0x40000000 ARM LE. Create memory blocks for two initialized segments and three zeroed regions, actual bytes for initialized segments and uninitialized BSS. Set TMode on Thumb functions (e.g., 0x407799F0); import runtime_labels.csv using ImportDL3000Labels.py. Unmapped data labels are skipped; not runtime-tested in Ghidra.

Further priorities: trace PCB ADC/DAC/FPGA pins to serial receiver, resolve physical /user/ storage (reader is mapped in revision 3), and identify diagnostic nodes. No FPGA bitstream, verified full component pinout or original schematic has been recovered.
