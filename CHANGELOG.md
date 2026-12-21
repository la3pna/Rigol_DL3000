# Analysis history
## Revision 10 – 2026-12-21

- Added optional ADC and DAC code pairs to the LAN reader and traced their RAM sources.

## Revision 9 – 2026-12-21

- Distinguished two CC offset paths and added optional operating range readback.

## Revision 8 – 2026-12-21

- Traced calibration file I/O into UFFS and added optional ADC range queries.

## Revision 7 – 2026-12-21

- Traced startup diagnostics and runtime temperature caches. Added optional paired temperature sampling to the LAN reader.

## Revision 6 – 2026-12-21

- Linked all ten calibration groups to working arrays and added an offline verifier.
- Added optional read-only calibration session flags to the Ethernet tool.

## Revision 5 – 2026-12-21

- Added a read-only Ethernet calibration snapshot tool and loopback tests.
- Traced both live offset words, twenty working values and the diagnostic reply ordering.


## Revision 4 – 2026-12-21

- List-mode RAM structures, step compiler, A0–A4 frame format and mixed byte order.
- CC transient timing encoding and relation to opcode 04.
- Battery capacity and energy integration from 0E elapsed-time count; stop logic.
- Opcode 09 temperature conversion and 02 status bit mapping / 20 acknowledgement candidate.
- Offline advanced-mode decoder and hash-checked reproducibility tests.
- GitHub publication of the reports and evidence in English; proprietary binary and photos excluded.

## Revision 3 – 2026-12-20

- Calibration file structure and CRC-16, ten piecewise coefficient groups.
- Measurement conversion, range selection, diagnostic fields, CC/CV/CR/CP setpoint calculations.
- Offline read-only calibration and measurement decoder, verification scripts.

## Revision 2

- Runtime startup reconstruction, MQX initialization, SPI CRC-8, frame catalogue, measurement cache and embedded web-resource metadata.

## Revision 1

- Firmware package format, decoded image map, preliminary hardware and SCPI indices, Ghidra labels.
