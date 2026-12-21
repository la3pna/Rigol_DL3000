# Import address labels from ghidra_labels.csv into the currently open DL3000 image.
#@category Firmware
# This script is for Ghidra's Jython Script Manager, not standalone Python.
import csv
from ghidra.program.model.symbol import SourceType

src = askFile("Select ghidra_labels.csv", "Open")
count = 0
skipped = 0
with open(src.getAbsolutePath(), 'r') as f:
    for row in csv.DictReader(f):
        a = toAddr(row['ram'])
        if not currentProgram.getMemory().contains(a):
            skipped += 1
            continue
        sym = currentProgram.getSymbolTable().getPrimarySymbol(a)
        if sym is None or sym.getSource() == SourceType.DEFAULT or sym.getSource() == SourceType.ANALYSIS:
            createLabel(a, row['label'], True, SourceType.USER_DEFINED)
            count += 1
        else:
            skipped += 1
println("Added %d labels; skipped %d (existing user label or unmapped)." % (count, skipped))
