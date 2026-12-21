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
