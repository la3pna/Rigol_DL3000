# DL3000 calibration workbench

Use Python 3.10 or newer with Tk support. From the repository root on Windows run

```powershell
python -m pip install matplotlib openpyxl
python tools/cal_gui.py
```

1. Copy the [USB exports](STORAGE.md) into a private folder outside the repository. Keep the originals unchanged.
2. Open CalData.txt. The viewer checks length, CRC and finite coefficients. When present, CalDataBack.txt and MODEL.CONF load from the same directory. Opening the backup first reverses the comparison. Check the displayed filenames.
3. Select a group. Highlighted rows differ numerically. The overall byte count includes metadata and CRC. Compare can load a different binary. See [table definitions](CALIBRATION.md).
4. Check LAN is optional. Enter the load address. The program queries *IDN? on TCP 5555 and checks model and serial against MODEL.CONF. Only on a match does it query :CAL:BIAS:CCOF? for both offsets. The window may pause during the check. The files do not independently prove ownership or validate live tables.
5. Excel exports the working copy, all 275 slots and any comparison, including a byte difference sheet. Choose a new filename. Excel output is for analysis only.

## Reading plots

The graph covers intervals between positive thresholds only. It omits extrapolation, padding and hardware clipping. An empty plot means no such interval exists. The viewer shows the mathematical correction even if the instrument bypasses it. For setpoint tables it plots (x − b) / a − x. For measurement tables it plots a × x + b − x before clamping. Relative values are the correction divided by x times one million. Auxiliary groups have uncertain physical meaning. Their forward transform is exploratory. Graphs show internal correction, not measurement error against a reference.

## Editing and validation

Select a row and choose Edit selected slot. Enter comma-separated gain, intercept and threshold using decimal points. Changes apply in memory with binary32 rounding. The editor requires positive gain and increasing nonzero thresholds before zero padding. Reset edits restores the opened file. Save new binary creates a new .bin with an updated CRC and verifies the bytes after writing. The original date field is preserved. A matching CRC cannot establish calibration quality. Never install a candidate on a working instrument. The application has no device write function.

Run the offline tests with

```powershell
python -m unittest discover -s tools -p test_cal_gui.py
```
