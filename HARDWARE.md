# Maskinvare: kort, minne og signalvei

## Systemstruktur

Skissen er en funksjonell modell: heltrukne bokser er observerte/rapporterte komponenter; sammenkoblingen av periferien og den detaljerte analoge reguleringen er delvis hypotetisk. Den er ikke et kretsskjema.

```
        Frontpanel / TFT 480 × 272      LAN / USB / RS232
                   │                              │
                   └─────────┬────────────────────┘
                             │
                      NXP i.MX283 (T)
                     ARM926EJ-S / MQX (B)
                             │
             ┌───────────────┼───────────────────┐
             │               │                   │
        DDR2 RAM        128 MB NAND         SPI flash / FRAM
        system-RAM      firmware / filer    boot / vedvarende data
                             │
                    CPU ↔ FPGA (SPI, T)
                             │
                   Xilinx Spartan-6 (F)
                   analogkort / kontroll
                             │
          ┌──────────────────┴───────────────────┐
          │                                      │
       Målekjede                          Styresignaler / vern
  shunt, spenning, ADC, temp           referanse → analog regulator (H)
          ▲                                      │
          └──────── DUT-terminaler ←── effekt-MOSFET-er
                                                 │
                                            kjøler / vifte
          Separat netttransformator og lokal strømforsyning
```

**Varme og effekt:** MOSFET-ene i en elektronisk last må dissipere energien. Effektgrensen bestemmes ikke bare av nominell MOSFET-strøm eller antall monterte transistorer, men også av DC SOA, kjøler, vifte, temperaturmåling, strømfordeling, kobber, shunt, drivkrets og vern. Spennings-, strøm- og effektgrensene kan ikke nås samtidig. Ikke endre rating eller fabrikkalibrering basert på visuelt likt PCB.

## Modeller

| Modell | Nominell maks. spenning | Maks. strøm | Maks. total effekt |
|---|---:|---:|---:|
| DL3021 / DL3021A | 150 V | 40 A | 200 W |
| DL3031 / DL3031A | 150 V | 60 A | 350 W |

Kilde: Rigol datasheet og User Guide [1,4]. A-varianter leveres med programvareopsjoner; dette gjør ikke andre modeller elektrisk identiske. Eksakte dynamikkgrenser/opsjoner må sjekkes i riktig modellhåndbok.

## Fotoindeks – EEVblog/Imgur

Kilde: [EEVblog – DL3021 to DL3031 conversion discussion](https://www.eevblog.com/forum/testgear/dl3021-to-dl3031-conversion-discussion/msg4004695/#msg4004695). Tråden lenker album som viser begge modellene; de relevante bildene ble undersøkt direkte. Bilder fra forumet er ikke redistribuert i pakken.

| Foto | Modell | Direkte observasjoner |
|---|---|---|
| [DL3021 album](https://imgur.com/a/Kjg2z5o) | DL3021 | 6 bilder |
| [gp95bCX](https://i.imgur.com/gp95bCX.jpeg) | DL3021 | Analogkort, silketrykk, DUT-tilkobling, komponentplassering |
| [Moq7WcH](https://i.imgur.com/Moq7WcH.jpeg) | DL3021 | Spartan-6, transformator, effekttrinn |
| [wJte1ms](https://i.imgur.com/wJte1ms.jpeg) | DL3021 | Effekttransistor; merking IRFP250N synlig |
| [DL3031 album](https://imgur.com/a/OFUONn9) | DL3031 | 7 bilder |
| [EjI73y7](https://i.imgur.com/EjI73y7.jpeg) | DL3031 | Oversikt, samme analogkortmerke |
| [JaEoU4h](https://i.imgur.com/JaEoU4h.jpeg) | DL3031 | Transformator, FPGA og tilstøtende deler |
| [JLxO4Nr](https://i.imgur.com/JLxO4Nr.jpeg) | DL3021 | Kontakter og effekttrinn med flere monteringsposisjoner |

### Sammenlikning

- Silketrykk `DL3000L_AnalogBoard_V01.01` og `2016-10-26` er synlig i begge modellalbumene. (**F**)
- U84 er en Xilinx Spartan-6-brikke. Den nærmere merkingen ser ut til å kunne være i XC6SLX9-familien, men suffiks, pakke og hastighetsklasse er ikke verifisert. (**F / H**)
- J15 er en båndkabelkontakt nær FPGA-området. Ut fra foto kan ikke pinout eller nøyaktig forhold til CPU-link bestemmes. (**F**)
- Begge modeller har store strømførende koblinger, flere MOSFET-posisjoner, kjøler og vifte, et relé (RL1), testpunkter og en komponent ved lastterminal som sannsynligvis er en strømmåleshunt. (**F / H**)
- E-028A2P3 er lesbar transformatormerking i bildene, med merking 8,0 VAC/1,5 A og to 17 VAC/0,5 A. (**F**) Dette fastslår ikke DC-railspenninger eller jordingspunkt.
- IRFP250N kan leses på en transistor i DL3021-bildet. Identisk full MOSFET-bestykning i alle modeller og alle produksjonsdatoer er ikke dokumentert. (**F**)
- i.MX283, 480×272, 64 MB DDR2, FPGA via CPU-SPI og AD7175-2 er oppgitt av det uavhengige prosjektet [7]. (**T**) Disse detaljene er ikke alle verifisert fysisk på eget instrument.
- FPGA-seriens funksjon og grensesnitt er beskrevet i [8], men den konkrete FPGA-logikken kan ikke utledes fra CPU-GEL alene.

## Minne

Produsentens DL3000 Declassification Guide [2] gir følgende tabell (oversatt og komprimert):

| Minne | Størrelse oppgitt | Formål | Bekreftelse |
|---|---|---|---|
| SPI-flash | 128 KB | Fabrikkbootloader | D, ikke inkludert som påvist separat bilde |
| NAND-flash | 128 MB | System- og FPGA-firmware, brukerdata | D, UFFS/GPMI i GEL støtter NAND |
| FRAM | Ikke oppgitt | Vedvarende systemdata, kalibrering og lisenser | D; dataformat og chip ikke verifisert |
| DDR2 | «64Mb» | Volatil applikasjons-/kernel-RAM | D; enhetsbruk usikker |

Viktig kildeforbehold: PDF-en har DL3000 i tittel/filnavn, men DG1000Z i enkelte innvendige sideføtter og ved hovedkortillustrasjonen. Bruk derfor tabellen som et nyttig, men ikke definitivt grunnlag for fysisk kortplassering. Tredjepart [7] oppgir 64 **MB** DDR2, 1 Gbit NAND; 64 Mb som skrevet i produsenttabellen er 8 MB, mens dette RAM-bildet alene er over 8 MiB og peker mot at tabellen har en enhetsfeil. RAM-kapasiteten bør bekreftes ved avlesning av minnebrikkens delenummer. 1 Gbit NAND tilsvarer ca. 128 MiB.

## Hvordan systemet sannsynligvis fungerer

1. Boot-ROM og/eller fabrikkens bootloader initialiserer nødvendig minne og laster hovedapplikasjonen til RAM. Prosessen før resetvektoren er ikke rekonstruert.
2. ARM-applikasjonen starter MQX og periferi. Tasks håndterer GUI, inn-/utdata, tilstander og SCPI-kommandoer.
3. Lastmodus (CC/CV/CR/CP), settpunkt, listetrinn og dynamiske funksjoner administreres av CPU. Innebygde SCPI-funksjoner viser at disse er separate programfunksjoner.
4. FPGA og analoge kretser håndterer sannsynligvis den raske dataveien: målinger, kontrollreferanser og eventuelle trigger-/vernfunksjoner. Hvilke løkker som er analoge, digitale eller hybride er uavklart.
5. ADC/måleverdier formidles til CPU og presenteres gjennom GUI/SCPI. FPGA- og CPU-grensesnitt må reverse-engineeres separat.

## Hva som mangler før skjema-/servicenivå

- Skarpe bilder av begge sider av CPU-kort, frontpanel og analogkort (lesbare IC-markeringer, egne nærbilder).
- Faktiske komponentbetegnelser for hovedprosessor, DDR2, NAND/SPI/FRAM, ADC, DAC, op-amp, komparator, temperaturkrets og driver.
- Kart over FPGA-pinout og kobling til analoge kretser. J15-pinout er ikke utledet fra foto.
- Ekstern SPI-protokoll: framing, adresse/register, retning, bitrekkefølge, signert/usignert råverdi, kontrollfelt.
- Separate sikre dump av egen enhets SPI/NAND/FRAM om tilgjengelig. NAND OOB/ECC-format, bootstruktur og per-enhets kalibreringsområde skal dokumenteres før eventuelle endringer.
- En eksplisitt, revisjonsbundet BOM med avlest tekst og foto per IC.

Ved fysisk arbeid: ikke ha åpnet instrument tilkoblet nettspenning eller DUT. Det finnes potensielt farlig spenning og lagret energi. For denne analysen ble ingen instrumenter åpnet, probet eller flashet; den er utelukkende statisk og basert på offentlig foto/dokumentasjon.

Kildehenvisninger [1]–[8] finnes i hovedrapportens seksjon 9.
