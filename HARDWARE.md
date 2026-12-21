# Hardware: boards, memory and signal path

## System structure

The functional model combines observed/reported components with partly hypothetical peripheral connections and analog regulation. It is not a schematic.

```text
        Front panel / TFT 480 × 272      LAN / USB / RS232
                     |                              |
                     +-------------+----------------+
                                   |
                           NXP i.MX283 (T)
                          ARM926EJ-S / MQX (B)
                                   |
              +--------------------+--------------------+
              |                    |                    |
         DDR2 RAM            128 MB NAND          SPI flash / FRAM
         system RAM          firmware/files       boot/persistent data
                                   |
                          CPU ↔ FPGA (SPI, T)
                                   |
                        Xilinx Spartan-6 (F)
                         analog/control board
                                   |
            +----------------------+--------------------+
            |                                           |
      Measurement chain                        Control / protection
     shunt, voltage, ADC, temp           reference → analog control (H)
            ^                                           |
            +------- DUT terminals ←---------- power MOSFETs
                                                        |
                                                   heatsink/fan
              Separate mains transformer and local supply
```

Power MOSFETs dissipate the load energy. Ratings depend on DC SOA, heatsinking, fan, temperature sensing, sharing, copper, shunt, driver and protection, not just advertised MOSFET current or transistor count. Maximum voltage, current and power cannot be attained simultaneously. Visually similar boards do not justify changing ratings or factory calibration.

## Models

| Model | Rated max voltage | Max current | Max total power |
|---|---:|---:|---:|
| DL3021 / DL3021A | 150 V | 40 A | 200 W |
| DL3031 / DL3031A | 150 V | 60 A | 350 W |

Sources: Rigol datasheet and user guide [1,4]. A variants include software options; this does not establish electrical identity with other models. Check model-specific manuals for precise dynamic limits/options.

## Photo index – EEVblog / Imgur

[EEVblog – DL3021 to DL3031 conversion discussion](https://www.eevblog.com/forum/testgear/dl3021-to-dl3031-conversion-discussion/msg4004695/#msg4004695) links both albums. Relevant photographs were directly examined, without redistributing them.

| Photo | Model | Direct observations |
|---|---|---|
| [DL3021 album](https://imgur.com/a/Kjg2z5o) | DL3021 | 6 photos |
| [gp95bCX](https://i.imgur.com/gp95bCX.jpeg) | DL3021 | Analog PCB, silkscreen, DUT connection, placement |
| [Moq7WcH](https://i.imgur.com/Moq7WcH.jpeg) | DL3021 | Spartan-6, transformer, power stage |
| [wJte1ms](https://i.imgur.com/wJte1ms.jpeg) | DL3021 | Power transistor, IRFP250N marking visible |
| [DL3031 album](https://imgur.com/a/OFUONn9) | DL3031 | 7 photos |
| [EjI73y7](https://i.imgur.com/EjI73y7.jpeg) | DL3031 | Overview, same analog PCB marking |
| [JaEoU4h](https://i.imgur.com/JaEoU4h.jpeg) | DL3031 | Transformer, FPGA and adjacent parts |
| [JLxO4Nr](https://i.imgur.com/JLxO4Nr.jpeg) | DL3021 | Connectors and power stage with multiple mounting positions |

### Comparison

- DL3000L_AnalogBoard_V01.01 and 2016-10-26 are visible in both albums (**F**).
- U84 is a Xilinx Spartan-6; the marking may identify the XC6SLX9 family, but suffix, package and speed grade are unverified (**F/H**).
- J15 is a ribbon connector near FPGA; photos do not establish pinout or its precise relation to the CPU link (**F**).
- Both show high-current connections, multiple MOSFET positions, cooling, relay RL1, test points and a likely current shunt near the load terminal (**F/H**).
- Transformer marking E-028A2P3, 8.0 VAC/1.5 A and two 17 VAC/0.5 A outputs are legible (**F**); these do not establish DC rail voltages or grounding.
- IRFP250N is legible in a DL3021 photo. Full population across models/production dates is unverified (**F**).
- i.MX283, 480×272, 64 MB DDR2, FPGA via CPU SPI, and AD7175-2 are reported by independent project [7] (**T**), not all physically verified.
- Spartan-6 capabilities are described by [8], but specific FPGA logic cannot be recovered from the CPU GEL alone.

## Memory

Manufacturer declassification guide [2], summarized:

| Memory | Listed size | Role | Evidence |
|---|---|---|---|
| SPI flash | 128 KB | Factory bootloader | D, no separately identified image |
| NAND flash | 128 MB | System/FPGA firmware, user data | D, supported by UFFS/GPMI evidence |
| FRAM | Not given | Persistent system, calibration and license data | D, chip and layout unverified |
| DDR2 | “64Mb” | Volatile application/kernel RAM | D, ambiguous units |

Important caveat: the PDF title/filename says DL3000, but some internal footers and a mainboard illustration mention DG1000Z. The table is useful but not definitive physical layout evidence. Third party [7] reports 64 **MB** DDR2 and 1 Gbit NAND; 64 Mb literally means 8 MB, whereas the RAM image alone exceeds 8 MiB, suggesting a unit error. Read memory IC markings to confirm capacity. 1 Gbit NAND is approximately 128 MiB.

## Likely system operation

1. Boot ROM or factory bootloader initializes necessary memory and loads the application into RAM. Pre-reset-vector behavior is unresolved.
2. ARM starts MQX and peripherals. Tasks handle GUI, I/O, state and SCPI.
3. ARM manages operating mode, setpoints, list/transient functions; code identifies distinct SCPI paths.
4. FPGA and analog circuits probably provide fast measurement, references, triggering/protection; partitioning between analog, digital and hybrid control loops remains open.
5. ADC measurements are conveyed to CPU for GUI and SCPI. FPGA and CPU interface require separate analysis; see ADVANCED.md and RUNTIME_SPI.md for the decoded portions.

## Requirements for schematic/service-level documentation

- Sharp photos of both sides of CPU, front-panel and analog boards, with close-up legible IC markings.
- Confirm processor, DDR2, NAND/SPI/FRAM, ADC, DAC, op amps, comparators, temperature circuitry and driver designators.
- Trace FPGA pinout and analog connections; J15 pinout is unverified.
- Confirm physical SPI framing, registers, directions, bit order, signed/unsigned data and control fields via existing capture or passive measurement by qualified personnel.
- If available, preserve separate read-only device SPI/NAND/FRAM backups; document NAND OOB/ECC, boot structure and per-device calibration before modifications.
- Revision-specific BOM with visible markings and photo references.

Do not work on an opened instrument attached to mains or a DUT; hazardous voltages and stored energy may be present. No instrument was opened, probed or flashed for this static investigation.

Sources [1]–[9] are listed in [FIRMWARE.md](FIRMWARE.md), section 9.
