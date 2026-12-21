# DL3000 firmwareanalyse v1.05 – revisjon 2

Start med **DL3000_Firmwareanalyse.md** og **HARDWARE.md**. Rapportene dokumenterer binærformat, maskinvare, operativsystem, SCPI, minne, komponenter, kjente adresser, kildegrunnlag og usikkerhet. Original eller dekodet proprietær firmware redistribueres ikke.

**Nytt:** RUNTIME_SPI.md – oppstartsdata, CRC, måleprotokoll, kalibreringsstruktur og selvtest.

## Filer

| Fil | Innhold |
|---|---|
| DL3000_Firmwareanalyse.md | Hovedrapport |
| RUNTIME_SPI.md | Ny detaljrapport for oppstart, intern protokoll og målekjede |
| tools/analyze_runtime.py | Oppstartsekspansjon, CRC-verifikasjon og serielle indekser |
| evidence/runtime/ | Startup, CRC, ressurskatalog, serial frames/xrefs, MQX init og nye Ghidra-labels |
| HARDWARE.md | Maskinvareblokkdiagram, EEVblog-fotoindeks og komponentobservasjoner |
| tools/analyze_dl3000.py | Reproduserbar Python-analyse av original GEL/ZIP |
| tools/ImportDL3000Labels.py | Ghidra Jython-script for import av etiketter (ikke runtime-testet i Ghidra) |
| evidence/hashes.txt | Fingeravtrykk for encoded/decoded/payload |
| evidence/header_words.csv | Headerord før og etter dekoding |
| evidence/vectors.csv | ARM-vektorer og deres targets |
| evidence/tasks.csv | Ni MQX-taskmaler |
| evidence/scpi_nodes.csv | 433 noder med child/sibling-links |
| evidence/scpi_commands.csv | 351 kommandoer med lange/korte stier og handleradresser |
| evidence/scpi_direct_calls.csv | 1 106 direkte kallsteder, lineær ARM-kandidatdisassembly |
| evidence/scpi_call_frequency.csv | Frekvens for target-adresser |
| evidence/ghidra_labels.csv | Symbolforslag med RAM-adresser |
| evidence/entry_disassembly.csv | Dekodede entry-prefixer (0x100 byte, lineært) |
| evidence/mmio_candidates.csv | 241 PC-relative literal-load-kandidater |
| evidence/mmio_pages.csv | Gruppering av MMIO-kandidater |
| evidence/blocks.csv | Entropi og deskriptive data per 64 KiB |
| evidence/signatures.csv | Resultat av begrenset format-signatursøk |
| evidence/serial_call_candidates.csv | Direkte kallkandidater til SSP0- og serielle funksjoner |
| evidence/serial_disassembly.csv | Manuelt avgrensede serielle funksjoner |
| evidence/literal_xrefs.csv | Eksakte PC-relative LDR-kandidater til tabeller og tekstankere |
| evidence/string_anchors.csv | Søkbare tekstankere |
| evidence/validation.txt | Reproduksjonskontroll |

CSV er UTF-8 med komma som skilletegn. Adresser gis med prefiks 0x, i det dekodede GEL-bildets filrom eller i rekonstruert RAM-rom. Størrelsesfiler/antall gjelder akkurat firmware v1.05.

## Reproduksjon

```
python tools/analyze_dl3000.py /sti/til/DL3000_Firmware_Update_v1.05.zip -o extracted
```

Python 3 standardbibliotek er tilstrekkelig til å reprodusere strukturelle CSV-filer. Installer valgfritt Capstone (`python -m pip install capstone`) for kalltabeller og entry-disassembly. Legg til `--extract` for å skrive det fullstendige dekodede bildet, payload for Ghidra og et RGB565-forhåndsutsnitt lokalt. Skriptet kontrollerer SHA-256 og nekter å bruke de v1.05-spesifikke offsetene på en annen versjon. Det skriver ikke til originalfilen og lager ikke en oppdateringsfil.

Adressebase i Ghidra: 0x40000000 for payload; ARM little-endian 32 bit, ARMv5T. Se hovedrapporten for flere detaljer.

Reproduser revisjon 2 med `python tools/analyze_runtime.py /sti/til/DL3000_Firmware_Update_v1.05.zip -o runtime_evidence`. Med `--extract` skrives lokalt rekonstruerte RAM-segmenter og webressurser; standardmodus skriver metadata.
