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
