# DL3000 v1.05 · Revision 3

Start with KALIBRERING.md for the new findings and the correction to the raw measurement buffer types. Read RUNTIME_SPI.md for startup, SPI and SCPI. DL3000_Firmwareanalyse.md and HARDWARE.md contain the main analysis and the PCB photo index. Reports are in Norwegian.

Run `python tools/check_rev3.py DL3000_Firmware_Update_v1.05.zip verify` to verify the Rev 3 anchors and synthetic tests. Run `python tools/dl3000_read.py -h` for offline decoding. The Python standard library suffices for these commands. No instrument connection is needed. See evidence/rev3 and evidence/runtime. The previous file index is retained in INDEX_NO.md.
