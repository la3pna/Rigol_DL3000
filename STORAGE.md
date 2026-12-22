# Calibration storage and file access in v1.05

The application opens /user/CalData.txt at startup and falls back to /user/CalDataBack.txt on a negative result. Both paths use the same record reader. [CALIBRATION.md](CALIBRATION.md) describes the record structure. Addresses below refer to ARM RAM unless marked otherwise.

## File operations

| Operation | Application call | Wrapper | File layer | Inner call |
|---|---|---|---|---|
| Open | 0x40559A30 | 0x405565F0 | 0x4058AA0C | 0x405CEA20 |
| Read | 0x40559A6C | 0x405565CC | 0x4058ABA4 | 0x405CF3B0 |
| Close | 0x40559ADC | 0x40556648 | 0x4058AAA4 | 0x405CEB4C |
| Write in save routine | 0x40559B84 | 0x405565A8 | 0x4058AC9C | 0x405CF24C |

The open wrapper uses the /user/ prefix at 0x40793934, appends the supplied name and passes a sign-extended 16-bit mode. Negative open results map to 0x89020002. At 0x4058AA80 the file layer calls 0x405CDD90 to obtain a pool index. It combines the index with the word at 0x40CBDAA4 shifted left six bits and adds three. The read path subtracts three, checks the upper part against that same word and extracts the low six bits as the index. Six index bits do not establish the configured number of available handles.

**Filesystem evidence.** The pool routine at 0x405CDD90 references the source path ending in NANDFlash/ source/ uffs/ src/ uffs_pool.c (spaces inserted for readability) at instruction 0x405CDE14. This ties the actual calibration file path to UFFS code. Additional NAND spare-area messages have references at 0x4060E7DC and 0x4060E808. NAND backing is strongly supported. The physical partition, ECC layout and any FRAM mirror remain unresolved.

**Read semantics.** 0x405565DC–0x405565E8 maps positive read results to zero and preserves zero and negative values. At 0x40559A74 the caller checks for a negative result before CRC validation. The wrapper does not convey an exact positive byte count to that check. Keep strict length and CRC validation for local copies.

## Filename references and export limits

| Role | Primary name reference | Backup name reference |
|---|---|---|
| Startup load | 0x407712AC | 0x407712BC |
| Save | 0x40572B1C | 0x40572B28 |
| Name comparison | 0x405597E0 | 0x405597F4 |
| Name comparison | 0x40599318 | 0x40599330 |
| Name comparison | 0x4059964C | 0x40599638 |

These are aligned ARM PC-relative loads of the exact filename literals. The comparison sites also test other system names such as MODEL.CONF. They do not themselves transmit file contents. Indirect references, computed paths and Thumb code remain outside this check.

No full record export was identified in the reconstructed 351-command SCPI tree or the static web resource index. This finding is limited to those sources. The optional [range queries](ETHERNET.md) and two offset words expose six bytes of the active 3332-byte record when all four fields decode. They cannot establish persistent contents or reconstruct the calibration tables.

## Preserving calibration for recovery

At 0x40572B18–0x40572B2C the firmware loads the same RAM base twice and calls the save routine for each filename. There is no test of the first return value before the second call. A save can replace both copies. Do not rely on CalDataBack.txt as an independent historical backup. At 0x405597E0 and 0x405597F4, matching calibration names branch to 0x40559808 and skip the call at 0x40559820. At 0x40599318 and 0x40599330 matching names clear a flag at 0x40A39A28 + 0x2EE. These paths treat calibration files specially. They do not establish an export or restore procedure.

The offline tool requires original files or an existing logical image. No verified device-side upload or download command is available. Use the instrument serial as an operator-supplied label. The file format does not independently verify the serial. Keep originals private.

```sh
python tools/cal_backup.py backup unit.zip originals --serial SERIAL
python tools/cal_backup.py verify unit.zip --serial SERIAL
python tools/cal_backup.py stage unit.zip recovered --serial SERIAL
python tools/dl3000_read.py cal recovered/CalData.txt
```

The originals directory can contain either or both named files. The archive stores original bytes even if invalid. Inspect missing, identical and per-file valid fields. Verification checks the manifest and recomputed hashes. Staging refuses invalid records and existing destination directories. It only creates local files and does not restore an instrument. The manifest does not authenticate provenance.

For an existing logical image, substitute the two known decimal words from the same unit:

```sh
python tools/cal_backup.py find image.bin candidates --offsets WORD1 WORD2
```

The search finds contiguous records matching the two words at +0xCFE and +0xD00 with valid CRC and finite coefficient arrays. It cannot reconstruct fragmented UFFS files or strip NAND spare bytes. A match may be stale or an in-memory copy. An empty result does not rule out calibration data. Preserve independent copies before considering any writes. Tests use synthetic records.

## Startup fallback and independent readback

A failed comparison at 0x40559AA0 branches to 0x40559ABC, where R7 becomes −1. After close the function returns R7 at 0x40559AE0. The signed branch at 0x407712B8 skips the backup only for nonnegative returns. Thus a CRC mismatch on the primary record does trigger the backup attempt. A valid primary takes precedence even if the second file differs. The backup return is not checked at 0x407712C4.

On save, 0x40559B24 computes the checkword and 0x40559B30 stores it at +0xD02. The write at 0x40559B84 requests 0xD04 bytes. The next instruction branches to the close path and the return at 0x40559B98 uses R5, which has not captured the write result. Successful completion alone cannot establish persistence.

After obtaining NEW independent copies of both files from the device, compare them to a trusted archive:

```sh
python tools/cal_backup.py readback unit.zip fresh_copies --serial SERIAL
```

Exit status 0 requires both records to pass validation and equal the respective archived bytes. Missing, invalid or different copies fail. The tool cannot establish that a supplied directory is a fresh device read. Comparing a staging directory only checks local extraction. No live restore has been verified.

## Two additional diagnostic paths

The optional read-only capture below completed on a DL3031A running 00.01.05.00.01. It requires no change to supply, load or meter wiring.

```sh
python tools/read_cal_lan.py 192.168.1.50 --ranges --service
```

| Query | Evidence in v1.05 | Output |
|---|---|---|
| `:DEB:SELF:NAND?` | 0x40534F1C calls 0x40547B78, byte load at 0x40547B88 | Decimal byte from 0x40A38910. Cached filesystem probe result. See below. |
| `:DEB:CALADC:DATA? CH1` | 0x40534E5C calls 0x40547A94 | Float pair at 0x40A352F0 and 0x40A352F4 |
| Same with CH2 | 0x40547B18 | Pair at 0x40A352F8 and 0x40A352FC |
| Same with CH3 | 0x40547B40 | Pair at 0x40A35300 and 0x40A35304 |

The three selectors are stored at 0x40547D50, 0x40547D54 and 0x40547D58. The formatter at 0x40817318 emits three decimal places. These addresses are outside the active calibration record. Neither path returns NAND contents or a lossless copy of stored calibration coefficients. The two offset words and range fields remain the only confirmed live record fields in this reader.

### Interpreting the filesystem probe

The DL3031A returned `1` and all three channel replies were `0.000,0.000`. The channel values are rounded for display. They cannot establish that the stored calibration is blank.

The initialization code clears the status byte at 0x40586138. When the halfword at 0x40CC9F68 is nonzero, the call at 0x4055FD34 runs 0x4055F8F8 and the store at 0x4055FD3C caches its result. Querying the byte does not rerun the test.

* The probe passes `checkfs.txt` (0x40816178) and flags 0x101 to 0x405565F0. This wrapper prefixes `/user/` (0x40793934) and calls 0x4058AA0C.
* A nonnegative open result selects status 1 at 0x4055F93C. The probe does not check file contents or the results of cleanup operations.
* On open failure, the counter read via 0x40575280 selects the path. Values below 2 leave the result at 0 if the routine returns. Values of 2 or more select status 2 at 0x4055F9A8. Zero is also the initialization value.

Status 1 gives no assurance that either calibration file exists, passes CRC validation or matches the active RAM record. Keep both original files when extracting a backup.

## Confirmed front-panel export from C to D

The operator confirmed using Copy on internal C and Paste on USB D for CalData.txt, CalDataBack.txt and MODEL.CONF on a DL3031A. Both calibration files passed CRC validation and matched byte for byte. No full Ethernet export has been verified.

1. With load input off, insert an empty FAT32 USB drive. In Store, select internal C and switch Browser to File. Use All files if offered.
2. Look for `CalData.txt` and `CalDataBack.txt`. If present, select one and use Copy. Switch to the USB D directory, check the destination again and use Paste. Repeat from C for the other file. Preserve MODEL.CONF separately for instrument identification. The backup command archives only the calibration pair. Stop on any overwrite prompt. Never paste to C. Avoid Recall, Save and Delete.
3. Preserve the raw files without text conversion. On the PC substitute the USB drive letter and the instrument serial below. Decode each available file independently. Archive the pair only when both are present.

```powershell
python tools/dl3000_read.py cal E:/CalData.txt
python tools/dl3000_read.py cal E:/CalDataBack.txt
python tools/cal_backup.py backup unit.zip E:/ --serial SERIAL
python tools/cal_backup.py verify unit.zip --serial SERIAL
```

Require 3332 bytes, a valid CRC and finite coefficients. Compare tail_u16 with the same instrument's CCOF reply. Retain differing copies separately. A match of two words alone cannot authenticate a file.

| Firmware location | Evidence |
|---|---|
| 0x40557D38–0x40557D84 | The internal directory branch passes /user/ (0x40818100) and *.* (0x405580B4) to 0x4058B6F4. The continuation at 0x4058B910 accepts the wildcard extension .* at 0x4058B9CC. |
| 0x40599638–0x4059966C | Both calibration name comparisons converge on the same display code. No skip on a match was found here. |
| 0x40599360–0x40599390 | For a selected calibration file, flag +0x2EE becomes zero while +0x2F0 stays one. The former gates action 4 at 0x4059ACA0. The latter gates action 7 at 0x4059AD20. |
| 0x4055F600 | The byte jump table maps action 4 to 0x4055F638 (file loading), action 5 to 0x4055F704 (deletion), 7 to 0x4055F728 and 8 to 0x4055F76C. |
| 0x4055EB2C and 0x4055F754 | Copy checks for a dot and retains the source path and name. Success sets the clipboard flag. |
| 0x405992AC–0x405992EC | Paste availability depends on a pending copy and different source and destination drive characters. |
| 0x4055E540 and 0x4055E7A4 | A non-C destination takes the outward path to 0x4055E3C0. It opens the internal source, obtains its size, reads at 0x4055E438 and writes at 0x4055E45C. No coefficient conversion is visible. |

The copy routine does not establish exact read length. Validate the output even if the panel reports success.

## Verification versus calibration recovery

Rigol's DL3000 Performance Verification Manual (May 2024, chapters 1 and 2) uses rear USB DEVICE for remote control. It does not document coefficient transfer, a calibration file export via USB HOST or a restore procedure. The factory defaults step concerns instrument settings. It is unnecessary for the file copy experiment.

Table 2-8 gives DL3031A CV readback limits of 0.0005 times voltage plus 30 mV on the 150 V range or 3 mV on the 15 V range. Compare the load reading to the DMM at the load terminals. Programming accuracy instead compares the regulated terminal voltage to the load setpoint. A supply setpoint cannot substitute for the load setpoint.

An exploratory 160-sample dwell capture near 19.98 and 23.83 V showed a maximum absolute difference of 7.073 mV at 23.82837 V reference, versus 41.914 mV using the high-range formula. This is a numerical comparison only. The capture does not establish regulated CV operation or full test conditions. One current sample reported 45.517 mA while the other 159 reported zero. Investigate separately before assuming zero current. No stored coefficient can be inferred uniquely from this comparison.

## DL3031A record validation and offline replay

The supplied primary and backup files were identical, each 3332 bytes with a valid CRC. Both offset words and both range bytes matched the LAN snapshot. A separate 32-byte MODEL.CONF contained the model at byte 0 and serial at byte 10 matching IDN. The same CRC algorithm over bytes 0 through 29 matched the little-endian word at 30. This observation on one instrument does not bind a calibration file to a serial.

```sh
python tools/replay_cal.py CalData.txt --csv coefficients.csv
python tools/replay_cal.py CalData.txt bench_log1.json bench_log2.json
```

CSV includes all 275 slots across ten groups, including padding or defaults. Keep binary originals for recovery. Use only high-range voltage logs from bench_adc.py for replay. Across seven runs, 16 rows were excluded because the bracketing ADC codes differed. All 1119 remaining rows reproduced the instrument voltage to within 0.5 microvolt using V0 slots 0, 1 and 2 (471, 371 and 277 rows). This checks the digital conversion against displayed precision, not absolute accuracy or untested segments. Archive extraction was byte-verified offline. Device write-back remains untested.

## Reverse copy and existing files (static analysis only)

The confirmed export does not validate restoration. Do not test overwriting either calibration file on a working unit.

* At 0x4055E598 the C destination path checks the name via 0x40557964, which prefixes /user/ and returns one when 0x4058B014 returns zero. A match posts event 0x70 with argument 3 and exits with 0x89020010 before the direct copy. A failed lookup can proceed directly to the copy routine.
* A separate path at 0x40563204 checks and clears the pending copy flag and calls 0x4055E4A0. For C, that routine calls 0x4055E2E4 at 0x4055E4BC. This is consistent with overwrite confirmation. The actual dialog sequence remains unverified.
* The inward copy opens the internal destination with flags 0x101 before allocating the buffer or reading the USB data. It writes the source size at 0x4055E37C. No calibration length check, CRC check, temporary file swap or readback is visible in this routine. Allocation failure can reach cleanup with the result register still zero.

A success message alone cannot establish a valid restore. Keep the independent export even after any future recovery.
