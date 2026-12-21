# DL3000 v1.05 – list, transient, battery and status analysis

Revision 4, 21 December 2026. Based on the same GEL SHA-256 as [CALIBRATION.md](CALIBRATION.md). All addresses are reconstructed RAM addresses. Names are analytical labels, not original symbols. Static ARM analysis only; no physical measurements. See [validation](evidence/rev4/validation.txt).

## 1. Division of work between processor and analog board

```mermaid
flowchart LR
    UI[SCPI / user interface] --> CFG[ARM: physical setpoints and times]
    CAL[Calibration coefficients] --> CONV[ARM: convert to raw codes]
    CFG --> CONV
    CONV --> SPI[SSP0: CRC frames]
    SPI --> CTRL[Analog board / probable FPGA]
    CTRL --> LOOP[DAC / analog control and MOSFET load]
    LOOP --> ADC[ADC / measurement chain]
    ADC --> CTRL
    CTRL --> SPI
    SPI --> M[ARM: conversion, battery integration, status]
    M --> UI
```

List mode sends complete sequences; transient mode sends both levels and timing words. This strongly supports time-critical sequencing on the analog board without an ARM/SCPI transaction per transition. ARM firmware alone cannot fully establish FPGA logic or analog-loop implementation.

## 2. List mode

### RAM layout

Base 0x40A35310, used by SCPI setters and compiler 0x40560D80.

| Offset | Type | Meaning |
|---|---|---|
| 0x00 | u8 | 0=CC, 1=CV, 2=CR, 3=CP |
| 0x04 | u8 | Trigger-source selection |
| 0x05 | u8 | End action (OFF/LAST) |
| 0x06 | u8 | Flag, precise semantics unresolved |
| 0x08 | u32 | Repeat count |
| 0x0C | u16 | Step count |
| 0x10 + 12i | u32 | Duration in microseconds |
| 0x14 + 12i | float32 | Physical level |
| 0x18 + 12i | float32 | Slew field |

SOUR:LIST:STEP goes through 0x40542380. The numeric bounds at 0x4054246C..7C are 2–512 after conversion to u16; symbolic min/max paths set 2/512. SOUR:LIST:COUN uses 0x405421C0, with symbolic 0 and 99999. Note the numeric check at 0x405422A0 compares against 100000, while A2 transports only the low 16 bits. Actual analog-board repeat range and any additional semantics require verification; this is not a claim of a functional defect.

SOUR:LIST:LEV, WID and SLEW write at 0x40542648, 0x405427D8 and 0x4054293C respectively. WID converts seconds by multiplying by 1,000,000 (calls 0x40542794/98, float32 literal 0x40543490).

### Step compilation

0x40560D80 sends A4 first (0x40560D88), selects the mode, and builds a compiled table at RAM 0x40A36B24. Each step contains eight bytes: duration u32 +0, code word u32 +4. Source and destination strides appear at 0x40560DD8 and 0x40560DF4.

- CC: 0x40560E80/0x40560EE0 convert level and slew through 0x4056E490 after inverse calibration with I_set. The upper 16 bits are level code and lower 16 bits slew code (0x40560F30/78).
- CV: separate 0x4056E4DC conversion, called at 0x4056109C/0x405610C8.
- CR: ratio calculations and calibration selection in branch ending at 0x40561364.
- CP: separate scaling and integer conversion; 0x4056146C calls 0x40561490 for further parameters.
- Physical code-word decoding in CV/CR/CP and all slew-rate semantics remain incomplete.

### SPI opcode A0: mixed byte order

**Important exception** to other big-endian payloads. 0x4056FB54 sends code word first, then duration. Code word upper and lower halfwords are both little-endian, upper halfword first. Duration is little-endian u32.

| Byte offset in eight-byte payload step | Source | Store instruction |
|---:|---|---|
| 0 | code word >> 16, low byte | 0x4056FBD4 |
| 1 | code word >> 24 | 0x4056FC0C |
| 2 | code word >> 0, low byte | 0x4056FC40 |
| 3 | code word >> 8, low byte | 0x4056FC78 |
| 4 | duration >> 0, low byte | 0x4056FCA8 |
| 5 | duration >> 8, low byte | 0x4056FCDC |
| 6 | duration >> 16, low byte | 0x4056FD10 |
| 7 | duration >> 24 | 0x4056FD44 |

Synthetic example: code word 0x12345678 and duration 0x01020304 yield `34 12 78 56 04 03 02 01`. Not a captured instrument transaction.

Frame length is 1+8N+1 bytes including opcode and CRC-8. CRC length 8N+1 at 0x4056FD80; transmission at 0x4056FDAC includes the CRC byte. Then reads a single byte and tests A0 echo. Maximum configured sequence (512 steps) gives 4098 TX bytes.

| Opcode | Routine | TX bytes including CRC | Payload | RX bytes |
|---|---|---:|---|---:|
| A0 | 0x4056FB54 | 8N+2 | Compiled steps | 1 |
| A1 | 0x4056FE5C | 4 | Step count, BE16 | 1 |
| A2 | 0x4056FF7C | 4 | Repeat, low 16 bits BE | 1 |
| A3 | 0x4057009C | 3 | (byte[6] << 1) OR (byte[5] << 2) | 1 |
| A4 | 0x405701E0 | 3 | 0x01 | 1 |

Mode initializer 0x405618B8 calls compiler (A4/A0), then A1/A2/A3, 0x405617A8 and another configuration routine. Mode byte 0x40CC9F90 becomes 10 at 0x405618F8. A4's purpose beyond placement in this sequence is unknown.

## 3. CC transient mode

Base 0x40A35274: A-level +4, B-level +8, two additional float fields +0xC/+0x10, period +0x14, A-width +0x1C. Both time fields are u32 in 100,000 ticks/s (10 us/tick). At 0x4053F674/78 A-width is scaled by float32 100000.0 (literal 0x40540278) written at 0x4053F6BC; period is written at 0x4053FA6C.

0x4056ACBC selects and inverts I_set calibration independently for A and B, then converts raw codes via 0x4056E490 and calculates two 32-bit timing words. Let P=period, W=A-width in 10-us ticks:

- P < 10000001: A = (W−1) OR 0x40000000; B = (P−W−1) OR 0x40000000.
- Otherwise P' = floor(P/100), W' = floor(W/100). A = (W'−1) AND 0x3FFFFFFF; B = (P'−W'−1) AND 0x3FFFFFFF. This implies 1-ms ticks.

The boundary is around 100 s. See 0x4056AEC0, 0x4056AED8/EC, 0x4056AF04..10 and 0x4056AF40/44. This describes ARM encoding; rounding, actual pulse width and FPGA interpretation are not measured. Valid ranges cannot be inferred solely from the formula.

Call 0x4056AF70 to 0x4056C7BC (opcode 04) passes B-level code, code for +0x10, B-time word, A-level code, code for +0xC, A-time word. Normal frame: 04 + six BE fields, widths 16/16/32/16/16/32 + CRC (18 bytes). The alternative retry path in the static catalogue has a different length, unverified on the bus.

Other transient/pulse modes must be analyzed separately; this is only the CC branch.

## 4. Battery test

### Timebase and integration

Periodic callback 0x405CB518 initially updates measurements (0x405CB520), reads status (0x405CB524), decodes status (0x405CB534) and reads temperatures (0x405CB538).

When byte 0x40A38878 (result base+0x18) equals 1, ARM requests analog-board opcode 0E (0x405725E8). Expected RX: `0E q`, q=u8. ARM multiplies q by 4 (0x405CB55C). This is dt in milliseconds; it does not establish a 4-ms callback period. q may be an accumulated count; overflow or communication-loss behavior on the board is unknown.

Measurement cache 0x40A34B7C has voltage V at +0 and current I at +0x10. ARM uses float32:

```text
dt_ms = 4 * q
capacity_mAh += I * dt_ms / 3600
energy_Wh += (V * I) * dt_ms / 3600000
```

Capacity calculation 0x405CB57C..59C; energy 0x405CB5B0..5E8. Literal 3600000.0 at 0x405CB6F0; 3600.0 constructed as 0x45610000. This is rectangular integration of latest measurements, not an identified separate coulomb-counter IC. 0x405CB60C..6B8 handles carries in time fields, once per field per callback.

Result base 0x40A38860:

| Offset | Type | Function |
|---|---|---|
| +0 | float32 | Cumulative capacity mAh |
| +4 | float32 | Cumulative energy Wh |
| +8/+0xC/+0x10 | u32 | Hours/minutes/seconds |
| +0x14 | u32 | Millisecond remainder |
| +0x18 | u8 | Active integration |
| +0x19/+0x1A | u8 | Flags (latter set at stop limit) |

### Start and stop conditions

Configuration base 0x40A38844. Startup logic 0x405907AC..830 clears results and enables integration when VON is reached. Latch at 0x40CC9FB7. Stop routines additionally require active input (0x40C0A288+4).

| Condition | Value offset | Enable offset | Check address |
|---|---|---|---|
| VON (start) | +0x18 float | – | 0x405907CC |
| V ≤ VSTop | +0x08 float | +0x14 | 0x405908CC |
| Cumulative capacity ≥ CSTop | +0x0C float | +0x15 | 0x40590930 |
| Time limit | +0x10 u32 seconds | +0x16 | 0x40590984..0x40590A80 |

All stop branches proceed to load-control routine 0x405619B8. The time-stop path additionally handles a counter one second below the limit, advancing seconds and normalizing minutes/hours before stopping. This is not measured physical stop latency.

## 5. Status and temperature

Opcode 09 (0x4056F2E0) returns five bytes: echo and two BE16 values. 0x405C9480 converts both using the same expression as diagnostic 0A temperatures:

```text
temp = raw * 5 / 65535 / 0.01 - 50
```

0.01 is a double at 0x405C973C. Results stored in cache +0x24 and +0x28. Physical sensor placement and IC identity unverified.

Opcode 02 read routine 0x4056E288 uses TX 02+CRC and RX 02+status. Distinct from the longer 02 write variant. 0x405C9594 expands these status bits into RAM 0x40A38830:

| Bit mask | Offset | Added to acknowledgment mask |
|---|---:|---|
| 0x80 | 0 | No |
| 0x08 | 5 | Yes |
| 0x10 | 4 | Yes |
| 0x04 | 2 | Yes |
| 0x02 | 3 | Yes |
| 0x01 | 6 | Yes |

0x20 and 0x40 are not processed by this routine. Each unpacked byte becomes 0/1. Five bits are OR-ed into a mask at +0x10; when nonzero, 0x405C9720 calls 0x4056E38C (opcode 20 with mask byte), then clears local mask. This resembles event acknowledgment; exact status/protection semantics remain to be linked to the rest of the code.

## 6. Reproduction and next steps

```sh
python tools/check_rev4.py DL3000_Firmware_Update_v1.05.zip evidence_local/rev4
python tools/decode_advanced.py -h
```

Verifier checks GEL SHA, direct BL calls, exact ARM instruction words and literal values, and repeats synthetic decoder/integration tests. [evidence/rev4](evidence/rev4/) records instruction anchors, not physical SPI recordings. Decoder reads files of already captured frames, without instrument communication.

Further work:
1. Associate status bits with protection messages and OCP/OPP/OVP/OTP.
2. Trace analog-board FPGA/DAC/ADC signals from both PCB sides, component markings and continuity.
3. Confirm A0–A4, 04, 09 and 0E against logic-analyzer captures.
4. Map GPIB/LAN/USB front-end and model variations; catalogue remaining FPGA commands.
5. A physical schematic and analog control-loop model require additional high-resolution photographs and measurements.
