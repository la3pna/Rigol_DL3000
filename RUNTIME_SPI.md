# DL3000 v1.05 — RAM-initialisering, SPI, måling og diagnostikk (revisjon 2)

20. desember 2026. Statisk analyse av original GEL-fil med SHA-256
`a4f04fea98d3f8b509557c8f877c77f9a93d6aabfa6fe2e5103fa3cbfca8bb62`.
Alle adresser i dette dokumentet er RAM-adresser (hex). For adresser i
GEL-bildet gjelder filoffset = RAM-adresse − 0x3FFFFF8C.
B = binært bekreftet, H = hypotese/tolkning. Ingen instrumenttilkobling,
live SPI-trafikk, firmwaremodifisering eller flashing er utført.

## 1. Oppstart og scatter-loading (B)

Thumb-funksjonen 0x4079EEB4 dispatcher relative linkerdeskriptorer
0x407A0C10–0x407A0C67. De har ingen ELF-header og er interne strukturer.
Funksjonen ved 0x40421080 (Thumb) nullstiller tre områder. Funksjonen
0x407799F0 (Thumb) ekspanderer to segmenter. Funksjonspekere har bit 0 satt.

| Type | Kilde | Kildelengde | Destinasjon | Dest lengde |
|---|---|---:|---|---:|
| Null | — | — | 0x40A30970 | 2 725 500 |
| Null | — | — | 0x41C00000 | 279 824 |
| Null | — | — | 0x00018000 | 4 512 |
| Ekspander | 0x40818E60 | 96 858 | 0x40A01900 | 192 624 |
| Ekspander | 0x408308BA | 3 | 0x40CCA000 | 4 |

**Implikasjon:** CRC-tabeller, webressurser og oppstartsdata eksisterer ikke
i utransformert form på sine RAM-adresser i filen. Et lineært Ghidra-bilde
med bare GEL-payloaden mangler dette. Det finnes også Thumb-kode i et
tidligere grovt klassifisert grafikkdominert område.

### Komprimering (B)

Egen implementasjon basert på disassembly, ikke antakelse om et standardformat:

1. Les token T. Literal-kode L = T & 3. Hvis L=0, les neste byte og adder 3.
   Antall literalbyte er L−1.
2. Match-kode M=T>>4. Hvis M=15, les neste byte og adder 15.
   Match-lengdeutvidelsen kommer før literaldata.
3. Kopier literalbyte. Når M er ulik null, les avstandens lavbyte, ta
   høybyte som (T>>2)&3, men les en ytterligere byte når høybyte=3.
4. Kopier M+2 byte fra allerede ekspandert output med denne avstanden;
   overlapping tillates.
5. Begge deskriptorene konsumerer nøyaktig deklarert kilde- og mållengde.
   Første stream 7 054 token; andre stream ett token, fire nullbyte.

Første segments SHA-256:
`1410cef3200e4d13389da122c891b2bc0a0fbd908cb66da1356bca3a67dc8238`.
Andre:
`df3f619804a92fdb4057192dc43dd748ea778adc52bc498ce80524c014b81119`.

En MQX-initialiseringspost ved 0x40A3069C inneholder 12 ord, kopieres
til stack ved 0x4079BDF8 og sendes til 0x407716E8. Ord +0x10 peker på
MQX-taskmalene 0x407874BC. 0x40CCA000 og 0x411FFFFF er mulige
minnegrenser; deres nøyaktige semantikk er ikke fastslått.
Se mqx_init_words.csv.

## 2. SPI-transport (B for ARM-kode; H for fysisk FPGA-link)

| Adresse | Funksjon |
|---|---|
| 0x405B1CE4 | SSP0 initialisering |
| 0x405B1DE8 | SSP0 RX |
| 0x405B1EC8 | SSP0 TX |
| 0x405B1FC0 | Tabellbasert CRC |
| 0x4056C434 | Handshake/recovery |
| 0x40A30C94 | TX-buffer |
| 0x40A32C08 | RX-buffer |
| 0x40CC9F8F | Byte-lengdevariabel |
| 0x40CC9F8E | Skyggekontrollbyte (nøyaktige bitsemantikker uavklart) |

SSP0 DATA-register 0x80010090. I sendeloopen laster 0x405B1F44 denne
adressen og 0x405B1F48 skriver databyte. Ut fra kortfoto/tredjepart og
funksjonene nedenfor er ekstern FPGA sannsynlig, men den fysiske forbindelsen
er ikke sporet eller målt. Se HARDWARE.md og hovedrapportens kilder [5–7].

CRC-tabell ved 0x40A02A88 (literal ved 0x405B2018). 256/256 oppslag
matcher MSB-first polynom 0x31, init 0xFF, XORout 0, ingen refleksjon.
Teststreng 123456789 gir 0xF7. Dette er transportens CRC, ikke GEL-headerens
integritetsmekanisme. Ordinært er TX opcode, payload, CRC; multi-byte
payload observeres big-endian. Respons starter vanligvis med opcode-ekko.
Enkelte skrivetransaksjoner ber om ett responsbyte. Ikke påvist generell RX-CRC.

0x4056C434 sender 0x00 alene, ber om 3 responsbyte og tester RX[1]==0xBD.
Retrier og teller forekommer. 0x4056C4B4 og 0x4056C5EC bruker ordinært
to-byte forespørsel. Init-funksjonen FuncProcTask 0x40772D18 kaller
SSP0-init, handshake og flere konfigurasjons- og versjonsrelaterte rutiner.

### Katalog og usikkerhet

evidence/runtime/verified_calls.csv inneholder 18 manuelt valgte og
instruksjonsverifiserte direkte BL-kall. runtime_labels.csv inneholder
analytikeretiketter, ikke originale symboler.

evidence/runtime/serial_frames.csv: 154 sendekall, 153 observerte mottakskall
koblet til sendestedene, 58 forskjellige opcode-kandidater. Reproduserbar
Capstone-analyse av 91 direkte refererte prologkandidater, hvor 78 har
sendesteder. Katalogen er **et indeksverktøy, ikke en komplett protokollspec
eller emulert trace.** Lineær konstantpropagering følger ikke alle grenene,
kan beholde gamle bufferbyte, og kan inkludere feilaktige funksjonsgrenser.
Spørsmålstegn er ukjente. Retri/alternativ forgrening kan avvike fra
førstesending. For eksempel initialt ber 0x4056C8EC om 18 TX-byte, mens
0x4056C940 ber om 17. 0x4056EE84 og 0x4056F8CC har avvikende opcode i
observerte retry-paths (C5/C4, CE/CD). Ikke konkludert at dette er tilsiktet
eller en feil i fysisk drift.

| Opcode | Funksjon | TX/RX-lengde første path |
|---|---|---|
| 00 | 0x4056C434, handshake | 1/3 |
| 00 | 0x4056C4B4, versjonsrelatert | 2/3 |
| 01 | 0x4056C5EC, versjonsrelatert | 2/3 |
| 03 | 0x4056C98C | 4/1 |
| 04 | 0x4056C7BC, seks parametere | 18/1 |
| 07 | 0x4056F094, lesing | 2/(2*N+1) |
| 08 | 0x4056F1B8, måling | 2/(8*N+1) |
| 09 | 0x4056F2E0 | 2/5 |
| 0A | 0x4056F3D8, diagnostikk | 2/46 |

N er uint16-argument for mottakslengden, ikke en byte som sendes med opcode.
Det er ikke fastslått hvordan eksternt system bestemmer/leverer antall samples.

## 3. Måledata og SCPI (B)

FuncProcTask 0x40772D18 → hovedløkke 0x40772FD0 → 0x40586808
→ 0x405C974C (batch) og 0x405CA65C (én måling).
Begge bruker 0x4056F1B8, opcode 08.

**N=1:** 9 responsbyte. RX[0] forventes å ekko 0x08. Første
big-endian 32-bit ord RX[1..4] brukes i strømkanalen, andre ord
RX[5..8] brukes i spenningskanalen. Bit 31 behandles som egen flaggbit,
resten som usignert magnitude. Det er ikke verifisert om flagget betyr
polaritet, måleområde eller en kombinasjon.

**N=20:** 161 byte. Første 20 ord etter opcode tilhører første kanal,
neste 20 ord andre kanal. Batchkoden beregner min/maks og middel med
betingelser på flaggbitene. Den leser også et uint16-tall ved
0x40CC9F2C som divisor; init velger 25 eller 21. Valget avhenger av en
flyttallsverdi fra 0x40571D6C sammenlignet med intervaller 45–55 og
55–65. Nettfrekvenskompensasjon er en plausibel tolkning, ikke bevist.

Målecache 0x40A34B7C:

| Offset | Type | Tolkning/bruk |
|---|---|---|
| 0x00 | float32 | V DC |
| 0x04 | float32 | V max |
| 0x08 | float32 | V min |
| 0x10 | float32 | I DC |
| 0x14 | float32 | I max |
| 0x18 | float32 | I min |
| 0x1C | float32 | P |
| 0x20 | float32 | R |
| 0x2C | uint32 | I etter heltallsdivisjon, før skalering |
| 0x30 | uint32 | V etter heltallsdivisjon, før skalering |

0x405CA6D0/0x405CA728 lagrer heltallskvotientene før skalering. 0x405CA9A8
flyttallsmultipliserer strøm og spenning; 0x405CAA04 dividerer for
motstand (null hvis strøm er null). MEAS- og FETCh-handlerne leser
den samme cachen, deretter float→double og tekstformatering. En spørring
er altså ikke i seg selv dokumentasjon på en ny, synkron ADC-konvertering.
Bølgeformleser ved 0x4053B050 itererer 400 entries fra 0x40A34BE0.
Batteridata cache ved 0x40A38860: kapasitet +0, Wh +4, tidskomponenter
+8/+12/+16 (leser 0x4053B110).

### Skalering og kalibrering (B/H)

0x4056E6A4 konverterer 31-bit magnitude til double, multipliserer med
en av fire double-konstanter, og returnerer float.

| Kanal | Gren r2=1 | Annen gren |
|---|---:|---:|
| I | 7.952690598529017e-6 | 7.228851749232516e-7 |
| V | 1.4834643294491963e-5 | 1.3486147730716929e-6 |

Konstantadresser 0x4056EA28, EA30, EA38, EA40 (full base 0x40560000).
Verdiene er prekalibreringsfaktorer, ikke dokumenterte ADC-enheter
eller maskinvarespesifikasjoner. Videre benyttes 0x4059119C
til valg av kalibreringsindeks via float-terskler; multiply+add med
0x4056BA80 og 0x405A8F64 gir stykkevis lineær korrigering.

Base for kalibreringsdata: 0x40A37B2C, i nullstilt RAM.
Tabellinnholdet må lastes eller beregnes under drift, og fabrikkverdiene
for et enkelt instrument er derfor ikke tilgjengelige fra denne GEL-filen.

| Kanal/alternativ | Terskeladresse | Antall | Helning base+ | Offset base+ |
|---|---|---:|---|---|
| I A | 0x40A37E38 | 30 | 0x21C | 0x294 |
| I B | 0x40A37F50 | 20 | 0x384 | 0x3D4 |
| V A | 0x40A38490 | 30 | 0x874 | 0x8EC |
| V B | 0x40A385D0 | 25 | 0x9DC | 0xA40 |

V-grenen fra 0x405CA7A0; I-grenen fra 0x405CA8E4/0x405CA974.
Grennavn A/B er analysens egne, ikke Rigols symboler. Fysisk range og
enheter for hvert kalibreringssett trenger instrumentdata.

## 4. Intern diagnostikk (B)

*TST? wrapper ID 11 → 0x4053A574. Selve måleinnsamlingen
0x405C9408 → 0x4056F3D8 (opcode 0A), deretter 0x40587B2C.
Sistnevnte dekoder 12 big-endian 16-bit verdier og skalerer dem.
Resultat float på 0x40A388E0+4*i; tilstand på 0x40A38914+i.
Tekstformat 0x4079BC48 kobler sju flagg til konkrete navn:

| i | RX-bytepar | Navn brukt av *TST? | Floatadresse | Flaggadresse |
|---:|---|---|---|---|
| 0 | 1,2 | OppRef | 0x40A388E0 | 0x40A38914 |
| 1 | 4,5 | VmonTrig | 0x40A388E4 | 0x40A38915 |
| 2 | 7,8 | ImonTrig | 0x40A388E8 | 0x40A38916 |
| 3 | 10,11 | Ikke navngitt her | 0x40A388EC | 0x40A38917 |
| 4 | 13,14 | OcpRef | 0x40A388F0 | 0x40A38918 |
| 5 | 16,17 | OvpRef | 0x40A388F4 | 0x40A38919 |
| 6 | 25,26 | Temp1 | 0x40A388F8 | 0x40A3891A |
| 7 | 28,29 | Temp2 | 0x40A388FC | 0x40A3891B |
| 8 | 31,32 | Ikke navngitt her | 0x40A38900 | 0x40A3891C |
| 9 | 34,35 | Ikke navngitt her | 0x40A38904 | 0x40A3891D |
| 10 | 37,38 | Ikke navngitt her | 0x40A38908 | 0x40A3891E |
| 11 | 40,41 | Ikke navngitt her | 0x40A3890C | 0x40A3891F |

OPP/OCP/OVP trolig overpower/overcurrent/overvoltage reference;
de fysiske koblingene, enhetene og tersklene er ikke dokumentert her.
Ikke alle 46 byte er tolket. Ikke en oppfordring til å endre
beskyttelsesgrenser eller sende interne rammer.

## 5. Settpunktkoden (delvis kartlagt)

| SCPI-familie | Wrapper-handler | Neste relevante rutine |
|---|---|---|
| SOUR:CURR:LEV:IMM | 0x4053BF30 | 0x40563E68 (én mode-gren), 0x4055FE6C annen gren |
| SOUR:VOLT:LEV:IMM | 0x4054027C | 0x40560254 |
| SOUR:RES:LEV:IMM | 0x40540CF8 | 0x40560788 |
| SOUR:POW:LEV:IMM | 0x405417B8 | 0x40560A18, 0x40560A4C |

Strømkode 0x40563E68 regner om settpunktet og kaller validerings/
konverteringsrutiner før den kaller opcode-04-funksjonen (0x40563F6C).
Spenningskoden 0x40560254 kaller 0x4056C98C (opcode 03) ved 0x40560464.
R/P-baner inkluderer flyttallsdivisjon. Dette er funn i
applikasjonskoden, ikke en karakterisering av lukket sløyfe eller en
komplett registeroversikt. Kalibrerings- og vernefunksjoner er ikke endret.

## 6. Webserverens statiske ressurser (B)

30 deskriptorer à 24 byte ved 0x40A2FBA4–0x40A2FE73:
ID, pathname-peker, ressurspointer, lengde, callback-peker, felt5 (null).
6 CSS, 7 HTML, 15 JPEG og 2 XML/XSD-navngitte ressurser. Alle 15 JPEG-filer
ble dekodet med Pillow. Ressurslengder er eksakt fra katalogen. To XML/XSD-
ressurser avvises som ikke velformet XML i standardparser; dette kan være
maldata som trenger substitusjon eller encoding. De er ikke reparert.
Callback-pekere: NetworkSettings 0x4070CEAC, NetworkStatus 0x4070C904,
WelcomePage 0x4070C3F4. Ikke analysert HTTP-sikkerhet eller live server.
Katalogen er dokumentert i web_resources.csv (SHA-256 per objekt).
Ingen original grafikk, HTML eller dekodede firmwareblokker distribuert.

## 7. Reproduksjon og videre arbeid

Kjør i dokumentasjonspakken:
```
python tools/analyze_runtime.py DL3000_Firmware_Update_v1.05.zip -o runtime_evidence
```
Capstone er valgfritt, men nødvendig for de automatiske serielle
kandidatindeksene. --extract kan lokalt materialisere initialiserte segmenter
og webressurser fra din egen firmware. Ingen flashing, skrivekommandoer,
nettverkstilkobling eller produktspesifikke omgåelser inngår. Skriptet
kontrollerer input-SHA og output-lengder samt CRC-tabell og ressursformat.

Ghidra: importer originalpayload på 0x40000000, ARM little-endian.
Opprett minneblokker for de to init-segmentene og de nullstilte områdene
i minnekartet. Bruk faktiske bytes for init-segmentene, BSS som
uninitialized. Sett TMode på Thumb-funksjoner (f.eks. 0x407799F0).
Importer runtime_labels.csv via ImportDL3000Labels.py; dataetiketter
uten mapped region hoppes over. Ikke runtime-testet i Ghidra.

Videre prioritert: koble analogkortets faktiske ADC/DAC/FPGA-pinner
til seriemottakeren fra kretskortbilder eller egen passiv måling; avklar fysisk lagringsmedium for /user/ (leserutinen er kartlagt i revisjon 3);
kartlegg diagnosekanalene mot fysiske noder. Ingen nøyaktig FPGA-bitstream,
verifisert komponent-pinout for målekjeden eller originalt kretsskjema
er rekonstruert i denne runden.
