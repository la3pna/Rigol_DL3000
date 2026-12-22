# Rigol DL3000 firmware and hardware research

Independent reverse engineering of the Rigol DL3000 series, firmware **v1.05**, revision 10 (2026-12-21). Focus: construction, internal architecture, measurement, regulation and reproducible analysis. All current reports and navigation are in English.

## Calibration workbench

Open both USB exports, compare calibration tables, plot corrections and create an Excel workbook. See the [desktop guide](WORKBENCH.md) for file validation and candidate generation.

```powershell
python -m pip install matplotlib openpyxl
python tools/cal_gui.py
```

## Documentation

| Document | Contents |
|---|---|
| [Ethernet calibration reader](ETHERNET.md) | Read two live calibration words, optional ADC/DAC working values and diagnostics |
| [Storage](STORAGE.md) | Calibration file I/O, UFFS evidence and export limits |
| [Main technical report](FIRMWARE.md) | Firmware container, processor, memory map, MQX, SCPI and sources |
| [Hardware](HARDWARE.md) | PCB photographs (source links), component observations and architecture |
| [Runtime and SPI](RUNTIME_SPI.md) | Startup data, CRC, internal transport, measurement buffers |
| [Calibration and regulation](CALIBRATION.md) | Calibration file, piecewise coefficients, measurement conversion, setpoints and diagnostics |
| [Advanced operating modes](ADVANCED.md) | List mode, transient CC, battery integration, temperature and status |
| [Evidence index](INDEX.md) | Earlier evidence inventory and reproduction instructions |
| [Changelog](CHANGELOG.md) | Analysis history |

The ARM image is specific to firmware v1.05. Addresses in the documents are reconstructed RAM addresses unless stated otherwise. Labels are analyst-generated. Static analysis is not a substitute for a schematic or physical instrument verification.

## Reproduce the findings

Obtain the original v1.05 firmware ZIP separately. The repository contains original research notes, metadata, hashes, selected evidence and analysis scripts, not the proprietary firmware, extracted web resources, PCB photographs, nor calibration data from any particular instrument.

```sh
python tools/analyze_dl3000.py DL3000_Firmware_Update_v1.05.zip -o evidence_local/base
python tools/analyze_runtime.py DL3000_Firmware_Update_v1.05.zip -o evidence_local/runtime
python tools/check_rev3.py DL3000_Firmware_Update_v1.05.zip evidence_local/rev3
python tools/check_rev4.py DL3000_Firmware_Update_v1.05.zip evidence_local/rev4
```

Python 3 standard library is sufficient for the checks; optional Capstone enables additional disassembly indices. The original firmware is hash-checked, and optional extraction only writes to a local output folder. [dl3000_read.py](tools/dl3000_read.py) and [decode_advanced.py](tools/decode_advanced.py) are offline decoders. No tools here are designed to modify the instrument or flash its firmware.

Read [HARDWARE.md](HARDWARE.md) for the original PCB-photo source links and uncertainty notes. See [evidence/](evidence/) for CSV datasets; the SCPI command index contains 351 commands.
