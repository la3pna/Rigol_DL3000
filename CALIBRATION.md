# DL3000 v1.05 – calibration, regulation and diagnostics

Revision 3, 20 December 2026. Based on ARM code and reconstructed RAM from GEL SHA-256 a4f04fea98d3f8b509557c8f877c77f9a93d6aabfa6fe2e5103fa3cbfca8bb62. Addresses are RAM unless identified as file offsets. Table names are analytical labels.

## Calibration at startup

0x407712A4 calls 0x40585CF4, which initializes ten groups with identity calibration (all slopes=1, constants and thresholds=0). The application attempts the primary file at 0x407712B0; a negative return triggers a backup read at 0x407712C0. Execution continues at 0x407712C4.

| Function/address | Observation |
|---|---|
| 0x405565F0 | Builds path using /user/ prefix at 0x40793934 |
| 0x40559A10 | Reads /user/CalData.txt or /user/CalDataBack.txt into a temporary buffer |
| 0x40559A84 | Computes checkword over 0xD02 bytes |
| 0x40559A9C | Compares with LE16 value at offset 0xD02 |
| 0x40559AB4 | On match, copies 0xD04 bytes to 0x40A37B2C |
| 0x40559AE8 | Save routine; called at 0x40572B20 and 0x40572B2C with same RAM base and both filenames |

The expected record is 3,332 bytes. The code requests this length; no explicit total-file-length check was identified. The analysis tool requires exact record length. If both reads fail, neither call copied new coefficients. Identity defaults do not establish measurement accuracy.

The filesystem path is established; its mapping to physical NAND and any separate FRAM copy is unknown. Chapter 1 of the [Rigol user guide](https://int.rigol.com/Images/DL3000_UserGuide_EN_tcm7-3981.pdf) names Disk C as internal and Disk D as external, but does not map /user/ to a partition.

### Calibration CRC

0x40588F88 uses init 0xEBCC. The table at 0x40A02B90 has 256 LE16 words; all match MSB-first polynomial 0x1021, without reflection/final XOR. ASCII 123456789 gives 0x6809. Distinct from SPI CRC-8 and unresolved GEL integrity.

## Record layout

Ten groups contain three consecutive blocks of LE float32: all slopes a, then intercepts b, then thresholds t. Element i is at listed offset+4i; add 0x40A37B2C for RAM.

| Group | Count | a | b | t | Identification |
|---|---:|---:|---:|---:|---|
| I_set | 25 | 000 | 064 | 0C8 | CC setpoint |
| aux1 | 20 | 12C | 17C | 1CC | Unresolved |
| I0 | 30 | 21C | 294 | 30C | Current, bit 31 clear |
| I1 | 20 | 384 | 3D4 | 424 | Current, bit 31 set |
| V_set_150 | 40 | 478 | 518 | 5B8 | CV, range code 150 |
| V_set_15 | 45 | 658 | 70C | 7C0 | CV, range code 15 |
| V0 | 30 | 874 | 8EC | 964 | Voltage, bit 31 clear |
| V1 | 25 | 9DC | A40 | AA4 | Voltage, bit 31 set |
| aux2 | 20 | B08 | B58 | BA8 | Unresolved |
| aux3 | 20 | BF8 | C48 | C98 | Unresolved |

275 slots × 3 × 4 = 3,300 bytes. Capacity is not the number of actually used factory points. The remaining 32 bytes occupy 0x474–477 and 0xCE8–D03. Initialization 0x405861B4–0x40586214 clears halfwords at 0x474 and 0xCE8; bytes 0xCEA/0xCEB are combined at 0x4056FB0C–20. 0xCEC controls bypass of correction in examined CC/CV branches. A date string at 0xCEE defaults to 2016/11/2; this is not the actual unit's calibration date. 0xCFE and 0xD00 initialize to 0x8082. Checkword at 0xD02. Remaining semantics unknown.

## Measurement chain and revision 2 correction

Single measurement 0x405CA65C splits each 32-bit word into a range indicator and accumulated magnitude, without sign extension. Integer divisions at 0x405CA6C4 and 0x405CA71C precede float conversion. Quotients are stored as uint32 at cache+0x2C and +0x30 (incorrectly marked float32 in revision 2).

```text
q = (word & 0x7fffffff) // D
x = float32(q * k)
i = table_index(x, t)
y = float32(float32(a[i] * x) + b[i])
```

| Channel | Bit 31 | k × (2²⁴ − 1) | Table |
|---|---:|---:|---|
| I | 0 | 133.424 | I0 |
| I | 1 | 12.128 | I1 |
| V | 0 | 248.884 | V0 |
| V | 1 | 22.626 | V1 |

Four values derive from literals at 0x4056EA28–40; two independently appear in CR/CP code. Strong evidence of two scales per channel and 24-bit normalization, not proof of physical ADC type, effective resolution or clock.

For ascending thresholds and finite numbers, 0x4059119C returns 0 if the first two thresholds are zero or x ≤ first threshold; otherwise select interval t[i] ≤ x < t[i+1], saturating to last index above the final threshold. Both channels are clamped to zero from below. Voltage before this clamp is at +0x0C.

Power is computed at 0x405CA9A8. If 0x40CC9F96 is zero, current is subsequently zeroed at 0x405CA9CC. Resistance is then computed, zero for zero current. The offline decoder assumes this status byte is nonzero for P/R; it cannot determine that condition from the nine-byte reply. Waveform buffer 0x40A34BE0 holds 400 entries; 0x40CC9F91 selects I=0, V=1, R=2, P=other. One new point is inserted after moving the previous 399.

### Why D is 21 or 25

0x40772E40 reads 0x40571D6C. A valid 0F response has the highest bit of its first data byte set. With BE16 W, f = 1000 × (W & 127) / (W >> 7); bit 15 contributes to denominator. Comparison constants are near 45, 55, 65. D=21 for 55 < f < 65, otherwise 25 for examined normal values, including 55 and 65. Fallback sets 25. Proximity to 50/60 Hz suggests line-frequency compensation, but signal source unknown.

0x40772EC0 calls 0x4056ED78 with D−1; 0x40772ECC calls 0x40570F34 with D, which encodes the integer portion of 2²⁰/D. This ties C4 and 8A to divisor 0x40CC9F2C.

| D | C4 data | 8A data (decimal) |
|---:|---:|---:|
| 25 | 24 | 41,943 |
| 21 | 20 | 49,932 |

## ARM control-mode calculations

aI/aV are selected current/voltage segment slopes, bI/bV intercepts. Formulas describe algebra before integer conversion; rounding may affect low bits.

| Mode | Entry | Data flow |
|---|---|---|
| CC | 0x4055FE6C | Read 0x40A35224, select I_set, (Iset−b)/a if control field zero, call 04 at 0x4055FFC4 |
| CV | 0x40560254 | Read 0x40A3523C, range byte +4. Code 15 uses 45 slots and corrected value ×10; code 150 uses 40. Call 03 at 0x40560464 |
| CR | 0x40560788 | Read R from 0x40A3524C and cached V, V/R at 0x405607C0, select I0 at 0x405607D4 |
| CP | 0x40560A4C | Read P at 0x40A35264 and V, P/V at 0x40560A90, select I0 and I_set at 0x40560AA4 and 0x40560AB8 |

### Four fields tying calibration to board communication

| Opcode | ARM function | Calculated expression | Width |
|---|---|---|---|
| 80 | 0x40570C54 | 65535 × bV / (aV × 248.884) | 16 bit |
| 81 | 0x40570DC8 | 65535 × bI / (aI × 133.424) | 16 bit |
| 82 | 0x4057106C | 1024 × R × (aI × 133.424) / (aV × 248.884) | 32 bit |
| 83 | 0x4057135C | 65536 × 65535 / (aI × aV × 133.424 × 248.884) | 32 bit |

CR sends 82 via 0x40560814; CP sends 83 via 0x40560B20. Opcode 83 is a scaling coefficient, not desired power on its own. V/R and P/V select calibration segments. The supplied receiver coefficients support further receiver computation, but do not uniquely locate the fastest control loops in FPGA versus analog circuitry.

## Diagnostic values in 0A

Twelve BE16 values; raw r × factor / 65535. Temperature channels are further divided by 0.01 and offset −50, giving 500r/65535−50. Seven names derive from the self-test format, other names are positional.

| Index | Channel | First byte | Factor | Approximate test window |
|---:|---|---:|---:|---|
| 0 | OppRef | 1 | 25.1 | Flag unconditionally set to 1 |
| 1 | VmonTrig | 4 | 5 | 0 to 0.5 |
| 2 | ImonTrig | 7 | 5 | 0 to 0.5 |
| 3 | field 3 | 10 | 5 | Flag unconditionally set to 1 |
| 4 | OcpRef | 13 | 12.525 | 1.8 to 3 |
| 5 | OvpRef | 16 | −25.55 | −10.6 to −9 |
| 6 | Temp1 | 25 | 5 | −10 to 125 after conversion |
| 7 | Temp2 | 28 | 5 | −10 to 125 after conversion |
| 8 | field 8 | 31 | −37.5 | −17 to −12 |
| 9 | field 9 | 34 | 5 | 1 to 1.5 |
| 10 | field 10 | 37 | 39.05 | 12 to 15.6 |
| 11 | field 11 | 40 | 5 | 3.1 to 3.5 |

Bounds rounded from float32. Ten window checks set flags to 1 within window. Decoder also sets flag-buffer byte +12 to 1. Supply rail identities are hypothetical. Diagnostic windows are not allowed load limits. OppRef receives an unconditional flag here; this alone does not prove that its reference is within tolerance.

## Reproduction and limitations

Use Python 3 and local files; example response and calibration files are not distributed.

```sh
python tools/check_rev3.py DL3000_Firmware_Update_v1.05.zip evidence_local/rev3
python tools/dl3000_read.py cal CalData.txt
python tools/dl3000_read.py timing reply0f.bin
python tools/dl3000_read.py diag reply0a.bin
python tools/dl3000_read.py measure reply08.bin --divisor 25 --cal CalData.txt
```

The final example requires confirmed D=25 and matching unit calibration. Without --cal results are uncorrected. For 161-byte replies, grouped raw words/flags are returned without calibration or batch statistics. Reply files begin with echo byte, without time stamps or extra adapter framing. JSON is emitted to stdout; no instrument write/modification code.

check_rev3.py verifies 29 ARM calls, ten initialization loops, scale constants, the entire CRC table and filenames from original firmware, then tests synthetic data in memory. Evidence at evidence/rev3 includes addresses and field maps. Diagnostics and function semantics rely on manually analyzed disassembly. Full emulation, instrument testing and actual CalData/SPI captures remain outstanding.

## From working points to active coefficients

The [verified path table](evidence/cal_paths.csv) links all ten groups to the working arrays. Run the following to reproduce the table from the original ZIP.

```sh
python tools/check_cal_paths.py DL3000_Firmware_Update_v1.05.zip
```

The working X and Y columns are relative to 0x40A020A8. The counter column is relative to 0x40C0A154. The last three columns are relative to 0x40A37B2C. The comparison column identifies a call to the zero-difference check in each arithmetic branch.

| Working family | Arithmetic routine | First group | Second group |
|---|---|---|---|
| DAC CC | 0x40572C64 | I_set | aux1 |
| ADC CC | 0x40573340 | I0 | I1 |
| DAC CV | 0x40573BA0 | V_set_150 | V_set_15 |
| ADC CV | 0x40574268 | V0 | V1 |
| DAC CR | 0x40574AA4 | aux2 | aux3 |

The group order follows ascending working addresses. Only the first group of each pair matches the X/Y addresses returned by the five read handlers in [ETHERNET.md](ETHERNET.md). The three auxiliary names are retained for decoder compatibility. Their family associations are established here, while exact physical functions remain open.

For working count c, the arithmetic uses adjacent point indices c−2 and c−1. With i = c−2 the observed calculation is

```text
dx = X[i+1] - X[i]
if dx is zero, skip division
a = (Y[i+1] - Y[i]) / dx
b = Y[i] - a * X[i]
```

In the direct store branch, the firmware writes slope and intercept at index i and uses **Y** for the threshold. For example, I_set compares dx at 0x405730E8, divides at 0x40573128 and stores slope, intercept and threshold at 0x405731AC, 0x405731C4 and 0x405731F4. The alternate path at 0x40573240 can copy previous coefficients. The formula alone does not model every branch. The checker verifies the literal bases, counter offsets, arithmetic calls, source offsets and three destination offsets per group.

The available ADC/DAC queries only expose indices 0 and 1 of the first working arrays. A capture with all zero working points gives zero X differences. No slope can be inferred from that capture. The firmware separately reads the persistent record during startup. The four optional session flags cannot recover the missing coefficients.

## CC range and offset selection

The initializer at 0x40585CFC–0x40585D10 writes 6 and 60 to 0x40A3894C and 0x40A3894D respectively. These are the initial table entries for this image. Model-dependent changes remain possible. The ordinary steady CC range byte is at 0x40A35224 + 0x14. The calibration ADC selections at record offsets 0xCEA and 0xCEB reside elsewhere.

| Path | First range entry (6) | Second range entry (60) |
|---|---|---|
| Ordinary CC SCPI range change, 0x4055FFD4 | +0xCFE at 0x40560010 | +0xCFE at 0x40560044 |
| Separate selector, 0x40575D34 | +0xD00 at 0x40575D50 | +0xCFE at 0x40575D60 |

The SCPI setter checks the load state at 0x4053C5C0. On the changed-range, input-off branch it writes the range at 0x4053C5D0, clears the setpoint at 0x4053C5DC and calls 0x4055FFD4 followed by 0x4055FE6C. Both recognized branches of 0x4055FFD4 load the first word and call 0x4056CBC8. The other selector is reached from 0x40546D38 and 0x40575F84. It uses the second word on equality with the first range entry and the first word otherwise. The LAN reader calls neither setter.

The normal CC setpoint routine copies the selected range to 0x40C0A270 and tests calibration control +0xCEC. With correction enabled it selects from the same 25-entry I_set table at 0x4055FE9C–0x4055FEAC. The separate measurement groups I0 and I1 follow measurement word bit 31. A fixed pairing between that bit and the user-selected range remains unverified. The last offset applied after a front-panel change cannot be established from the two stored words alone.

## Replaying the exported DL3031A record against cached DAC codes

Use the original binary record and complete sweep logs from the same instrument. With no logs the tool prints only the table profile. No instrument connection is needed.

```sh
python tools/replay_dac.py CalData.txt
python tools/replay_dac.py CalData.txt cc_run.json cv_run.json
```

For each setpoint, select the segment from its stored thresholds. Round the setpoint, subtraction and division to binary32 separately. Compute u = (setpoint − b) / a. CC uses truncation of u / 63.37877 × 65535 for the tested levels. CV first rounds max(0, u) × (150 / range) to binary32 and uses 155.523397 as divisor. Compare the low 16 bits with the appropriate cached DAC channel. Exit codes are 0 for agreement or profile only, 1 for a mismatch and 2 for invalid input.

| Range | Table | Samples | Zero-based slots visited | Mismatches |
|---|---|---:|---|---:|
| 6 A | I_set | 32 | 0, 1, 3, 5, 6, 8, 9, 10 | 0 |
| 60 A | I_set | 293 | 0–22 | 0 |
| 15 V | V_set_15 | 91 | 0–8 | 0 |
| 150 V | V_set_150 | 98 | 0–10 | 0 |

All 514 samples across 12 complete sweeps matched without fitting coefficients. This validates cached digital codes over the observed setpoints. It cannot determine analog accuracy or the current measurement range bit. A negative control changing the first CC intercept by 0.001 in memory produced 14 mismatches on the 6 A range.

| Group | Capacity | Exact identity triples (1,0,0) | Nonzero thresholds |
|---|---:|---:|---:|
| I_set | 25 | 1 | 24 |
| aux1 | 20 | 20 | 0 |
| I0 | 30 | 7 | 23 |
| I1 | 20 | 20 | 0 |
| V_set_150 | 40 | 27 | 13 |
| V_set_15 | 45 | 0 | 11 |
| V0 | 30 | 19 | 11 |
| V1 | 25 | 0 | 7 |
| aux2 | 20 | 20 | 0 |
| aux3 | 20 | 20 | 0 |

These counts describe one unit. Some zero-threshold slots contain nonidentity coefficients. Neither column measures active segment count. The second CC DAC group and both CR DAC groups are identity throughout. The CR control path also uses the I0 table, so identity CR groups do not imply uncorrected CR operation. I1 is identity too. The incomplete current run contained only zero current readbacks, which cannot distinguish a clamped result from status-based suppression. For voltage ADC replay see [storage and record validation](STORAGE.md).
