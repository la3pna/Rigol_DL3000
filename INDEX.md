# Evidence and tools index

See README.md for current revision and reproduction instructions. Original or decoded vendor firmware is not redistributed.

| Path | Contents |
|---|---|
| FIRMWARE.md | Main report |
| HARDWARE.md | Hardware architecture and EEVblog PCB source index |
| RUNTIME_SPI.md | Startup, SPI, measurement and diagnostics |
| CALIBRATION.md | Calibration, regulation and diagnostics |
| ADVANCED.md | List, CC transient, battery test, status |
| tools/analyze_dl3000.py | Reproducible Python analysis of original GEL/ZIP |
| tools/analyze_runtime.py | Startup expansion, CRC and serial index |
| tools/ImportDL3000Labels.py | Ghidra Jython label importer (not runtime-tested within Ghidra) |
| tools/check_rev3.py | Calibration and measurement verification |
| tools/dl3000_read.py | Offline calibration/measurement/diagnostic decoder |
| tools/check_rev4.py | Advanced-mode instruction/literal verification |
| tools/decode_advanced.py | Offline A0/02/09/0E decoder |
| evidence/hashes.txt | Encoded/decoded/payload hashes |
| evidence/header_words.csv | Header words before/after decode |
| evidence/vectors.csv | ARM exception targets |
| evidence/tasks.csv | Nine MQX task templates |
| evidence/scpi_nodes.csv | 433 child/sibling-linked nodes |
| evidence/scpi_commands.csv | 351 commands, long/short paths and handler addresses |
| evidence/scpi_direct_calls.csv | 1,106 linear ARM direct-call candidates |
| evidence/scpi_call_frequency.csv | Target reference frequency |
| evidence/ghidra_labels.csv | Proposed symbols with RAM addresses |
| evidence/entry_disassembly.csv | Linear decoded entry prefixes (0x100 bytes) |
| evidence/mmio_candidates.csv | 241 PC-relative literal-load candidates |
| evidence/mmio_pages.csv | MMIO page groups |
| evidence/blocks.csv | Entropy and descriptive data per 64 KiB |
| evidence/signatures.csv | Limited signature scan |
| evidence/serial_call_candidates.csv | Candidate BL references to serial functions |
| evidence/serial_disassembly.csv | Manually bounded serial functions |
| evidence/literal_xrefs.csv | PC-relative LDR candidates to known anchors |
| evidence/string_anchors.csv | Searchable string anchors |
| evidence/validation.txt | Reproduction validation |
| evidence/runtime/ | Startup regions, CRC, web metadata, frame and XREF indices, MQX init and labels |
| evidence/rev3/ | Verified calls, calibration groups, diagnostic layout and tests |
| evidence/rev4/ | Verified calls, instruction/literal anchors and tests |

CSV files are UTF-8 comma-separated. Addresses use 0x prefixes in decoded GEL or RAM space as indicated. Counts and offsets apply to firmware v1.05 only. Ghidra payload base 0x40000000, 32-bit ARM little-endian ARMv5T. See the main report for details.
