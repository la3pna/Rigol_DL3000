# RIGOL DL3000 – firmware, systemarkitektur og maskinvare

**Analyse av DL3000 Firmware Update v1.05 (00.01.05.00.01)**  
20. desember 2026 · statisk binæranalyse og dokumentstudie

**Revisjon 3** dekker CalData, divisjon, reguleringskoeffisienter og selvtest i KALIBRERING.md.

**Revisjon 2:** Se også RUNTIME_SPI.md for rekonstruert startup-komprimering, CRC-tabell, måledata, kalibrering og diagnostikk.

## 1. Sammendrag

DL3000 er bygget som et todelt system: en ARM-basert applikasjonsprosessor som håndterer frontpanelet, måledata, brukerfunksjoner, I/O, lagring og SCPI, og et analogkort med FPGA og effektelektronikk. Firmwarebildet er en monolittisk binærfil med grafikk, ARM/Thumb-kode, RTOS, tabeller og ressurser. Det er ikke et vanlig Linux-rootfilsystem eller en selvstendig ELF-fil.

Analysen har rekonstruert adressekartet til applikasjonen, resetpunktet, syv unntaksmål, ni statisk deklarerte MQX-oppgaver og et komplett SCPI-tre med **433 noder og 351 kommandobehandlere**. Hver kommando er kartlagt til sin faktiske RAM-adresse, og 1 106 direkte kallsteder er ekstrahert fra wrapperfunksjonenes avgrensede adresseintervaller. De fleste kommandowrapperne kaller en felles sluttrutine. Dette er et langt mer anvendelig utgangspunkt for videre reversering enn en ren liste med tekststrenger.

Kretskortfotoene av DL3021 og DL3031 viser samme merking på analogkortets design og revisjon, men det er ikke dokumentasjon på at bestykning, termisk kapasitet, målekjeder eller fabrikkalibrering er identiske.

### Bevisnivå

- **B (binært bekreftet)**: reproduserbart fra det medfølgende firmwarebildet.
- **F (foto)**: direkte synlig i de lenkede bildene, med forbehold om lesbarhet.
- **D (dokumentert)**: oppgitt i produsentdokumentasjon.
- **T (tredjepart)**: uavhengig prosjekt eller innlegg; ikke selv verifisert i instrument.
- **H (hypotese)**: arkitektonisk tolkning, ikke etablert ved måling/kretsskjema.

## 2. Originalpakken og versjon

| Objekt | Størrelse eller verdi |
|---|---|
| ZIP | 2 258 137 byte |
| GEL | 8 587 599 byte (0x83094F) |
| Versjon i binær | 00.01.05.00.01 (GEL 0x813A40) |
| Dato i release notes | 2020-12-01 |
| Modeller angitt i pakken | DL3021, DL3021A, DL3031, DL3031A |
| ZIP SHA-256 | ff264e8a1c2dd651e6febe141d7b4fdaf43c80ec920e2a01daa3081377fe0718 |
| GEL SHA-256 | a4f04fea98d3f8b509557c8f877c77f9a93d6aabfa6fe2e5103fa3cbfca8bb62 |
| Dekodet GEL SHA-256 | 2ba01ce9e0ea14c23c3150b50f45ed27a200eab828ff25d9a16ec6cbaf7efd81 |
| RAM-payload SHA-256 | a2ba405931543f2fac37c15399d25e3579218f29f35fabfbaa4a41e868a03a8a |

Endringsloggen dokumenterer rettelser i dynamisk CC-modus, frekvens-/pulsinnstillinger og effektbeskyttelse i siste revisjon. Forrige 2020-revisjon rettet blant annet SCPI-frekvenspresisjon og strømoversving ved innkobling, mens 2019-revisjonen utvidet SCPI for batteri, OCP og OPP. Dette er historisk motivasjon for å bevare og undersøke variantens vern, ikke et bevis for implementasjonen av hvert enkelt fix.

Pakken inneholder GEL, release notes og oppdateringsinstruksjoner (de to tekstfilene er UTF-16LE). Oppdateringsinstruksjonene beskriver FAT32-USB-medie, GEL-filen i rotmappen og oppstart med Help-tasten. Dette er **oppdateringspakke**, ikke en komplett rå NAND/SPI/FRAM-dump. En timestamp i arkivet fra 2025 er ikke bevis for en ny firmwarebyggdato. Senere DL3041 står i en nyere håndbok [4], men ikke i denne pakken.

## 3. Dekoding og binærformat (B)

GEL er bytevis maskert. Følgende transformasjon dekoder akkurat denne filen:

```python
decoded = bytes((byte - index - 0x74) & 0xFF
                for index, byte in enumerate(encoded))
```

Indeksen teller fra starten av GEL-filen. Dette er reversibel obfuskering, ikke i seg selv kryptografisk sikkerhet. Den sier ingenting om eventuell annen autentisering eller integritetskontroll i oppdateringsprosessen. Transformasjonen ble validert med ASCII-strenger, strukturer, ARM-instruksjoner, grafikk og pekere på tvers av filen.

### Header: 0x00–0x73

Alle offsets i denne rapporten er offsets fra starten av **dekodet hele GEL** med mindre annet er angitt. Headerens felter er ikke fullstendig forstått.

| GEL-offset | Dekodet verdi | Status |
|---|---|---|
| 0x00 | 0x899AAE2D | Ukjent; rå byte A1 23 10 00 |
| 0x04 | 0x4F594000 | Ukjent |
| 0x08 | 0 | Ukjent |
| 0x0C | 0x0083091E | 49 mindre enn filstørrelsen; semantikken ukjent |
| 0x10–0x17 | null | Ukjent |
| 0x18 | RIGOLL | Signatur |
| 0x20–0x27 | null | Ukjent |
| 0x28–0x47 | ARM-vektorinstruksjoner | Delvis reservert |
| 0x48–0x67 | 8 målpekere | Reset og exceptions |
| 0x68 | 0x00000101 | Ukjent |
| 0x6C | 0x00000040 | Ukjent |
| 0x70 | 0xBD088300 | Ukjent |
| 0x74 | Start på hovedbildet | RAM-base 0x40000000 |

Standard CRC32 var ikke funnet å stemme med de undersøkte, enkle avgrensningene. Det er ikke grunnlag for å erklære noen av ukjente headerord som CRC, modell-ID, signatur eller lengdefelt uten ytterligere analyse. Ingen repakking eller flashing er utført.

### Adressekart (B)

```
RAM = GEL_offset + 0x3FFFFF8C
GEL_offset = RAM - 0x3FFFFF8C
payload_offset = GEL_offset - 0x74
```

Ta bort de første 0x74 bytene ved import som flat binær med base **0x40000000**. Payload er 0x8308DB byte, altså RAM 0x40000000–0x408308DA inklusivt. Headervektorene er utenfor det importerte hovedbildet; det er ikke fastslått hvordan bootloader plasserer dem ved kjøring. Adressemappingen er bekreftet både for SCPI-tabeller, strengpekere, tasks og resetkode – og stemmer med i.MX28 eksternminnevindu [6].

| GEL-område (omtrentlig der angitt) | Funksjon |
|---|---|
| 0x000074–ca. 0x52B000 | Store områder med RGB565-grafikk, laventropidata og også kode (bl.a. Thumb 0x40421080) |
| 0x52B89C–0x53726B | SCPI-wrappere (351 funksjonspekere; siste intervall avgrenset til felles sluttrutine) |
| ca. 0x52B000–0x620000 | Koderikt område; grenser er ikke formelle seksjoner |
| ca. 0x6E0000–0x7A0000 | Blandet kode, tabeller, konstanter og kildekodestrenger |
| 0x70F1E4–0x710CF3 | SCPI-tre |
| 0x75DF7C–0x75E4F7 | SCPI-funksjonspekere |
| 0x787530–0x78764F | MQX-tasktabell |
| 0x7954C8 | ARM-resetkode |
| 0x79EEF4 | Videre startup |
| ca. 0x810000–slutt | Strengtabeller og delvis uidentifiserte data |

Områdene overlapper fordi noen rader beskriver innhold inne i større regioner. Nøyaktig full linker-layout og dynamiske allokeringer er uavklart; revisjon 2 identifiserer tre nullstilte RAM-regioner og to init-segmenter.

### Grafikk (B)

Begynnelsen av bildet fra GEL 0x74 kan tolkes som little-endian RGB565 med stride 480 × 2 byte. Verifisert ved direkte visualisering av flere sammenhengende utsnitt: rutemønstret bakgrunn, panelgrenser, tabeller og I/O-grafikk med GPIB, USB, RS232 og LAN. Dette samsvarer med et 480 × 272 display rapportert av [7]. Det er ikke en serie standard PNG-filer, heller ikke nødvendigvis komplette skjermbilder: bildene ligger tett med varierende høyde. Verktøyet kan eksportere første 480 × 272 utsnitt som PPM for egen inspeksjon (kun lokalt).

### Signatursøk (B)

Ingen treff for ELF, ZIP, gzip, standard Xilinx synkord i de to testede byteordningene, UBI, SquashFS eller PNG. Ett JPEG APP1-lignende treff på 0x81CD73, men påfølgende header er ikke normal Exif; ikke identifisert som en komplett JPEG. HTML/CSS-fragmenter og JPEG-lignende data finnes mot slutten, og kan være pakket med en separat ressursmekanisme. Revisjon 2: Startup-dekomprimeringen er nå rekonstruert, med 30 verifiserte webressursposter i initialisert RAM (se RUNTIME_SPI.md). Fravær av signatur er ikke bevis for fravær av komprimerte eller transformerte filer/FPGA-data.

## 4. Prosessor, oppstart og operativsystem

### CPU

**B:** Little-endian ARM-kode, ARM exceptionvektorer, CP15, ARM/Thumb interworking og periferiadresser som samsvarer med i.MX28. **T:** DL3031 er rapportert å benytte NXP/Freescale i.MX283 med ARM926EJ-S. **D:** NXP beskriver kjernen som ARM926EJ-S, i.MX283 med display, Ethernet, USB- og SPI-kontrollere [5,6]. Kombinasjonen gir høy sikkerhet for plattformfamilien; eksakt CPU-brikke bør avleses på eget hovedkort. Ikke fastslått hvilken faktisk klokkehastighet Rigol benytter.

### Reset og exceptions (B)

Vektorblokken består hovedsakelig av ARM `LDR PC, [PC,#0x18]` og tilhørende absolutte adresser. Den reserverte slotten har FFFFFFFF.

| Vektor | RAM-mål | GEL-offset |
|---|---|---|
| Reset | 0x40795454 | 0x7954C8 |
| Undefined | 0x4057C698 | 0x57C70C |
| SWI | 0x4057C6D0 | 0x57C744 |
| Prefetch abort | 0x4057C708 | 0x57C77C |
| Data abort | 0x4057C740 | 0x57C7B4 |
| IRQ | 0x4057C7B0 | 0x57C824 |
| FIQ | 0x4057C7F0 | 0x57C864 |

Reset handler setter CP15 kontrollregister og prosessormodus, initialiserer ulike bankede stackpekere, og grener til 0x4079EE80. Videre startup har følgende direkte kall (innholdet til disse er ikke fullt reverse-engineered):

```
4079EE80  boot_continue
4079EE84  BL  4079EEAC
4079EE90  BLX 4079EEB4  (Thumb)
4079EE9C  BL  4079BDF8
4079EEA0  BL  405F74DC
4079EEA4  BL  405C11EC
```

Dette er applikasjonsstartup, ikke identifisert i.MX boot-ROM eller fabrikkens SPI-bootloader.

### RTOS og taskmaler (B)

Tekststrengen `Freescale/Freescale MQX` finnes ved 0x81195C. Tasklisten ved GEL 0x787530 (RAM 0x407874BC) har 9 records på 32 byte og en nullterminator. Størrelse, pekere og taskverdier er konsistente med MQX-taskmaler. Det interne prosjektnavnet LemonSharkPrj forekommer i flere kildekodestier.

| ID | Task | Entry RAM | Stack (byte) | Prioritet |
|---:|---|---|---:|---:|
| 5 | SystemInitTask | 0x4077122C | 2000 | 2 |
| 6 | KeyProcTask | 0x4079AF58 | 2000 | 9 |
| 7 | GuiProcTask | 0x4079FEA4 | 2000 | 8 |
| 9 | SsmProcTask | 0x407999C0 | 3000 | 4 |
| 8 | FuncProcTask | 0x40772D18 | 5000 | 10 |
| 10 | ParseProcTask | 0x4079AFB8 | 5000 | 6 |
| 11 | PeriodicProcTask | 0x407970D4 | 2000 | 9 |
| 12 | usbTask | 0x407723F0 | 2500 | 3 |
| 14 | SaveFileTask | 0x40576AE0 | 2500 | 11 |

Recordstruktur, 8 little-endian uint32: ID, entry, stackstørrelse, prioritet, navnpeker, attributt/flags, parameter, timeslice. Det siste feltnavnesettet er tolket ut fra MQX-konvensjoner, ikke symbolinformasjon. Første task har flagg 1, de øvrige 0; alle parametere/timeslice er 0. I MQX betyr lavere prioritetsnummer normalt høyere prioritet. Tasklisten omfatter ikke nødvendigvis alle runtime-tråder: bl.a. finnes `tcpip_thread`, `webServer` og mDNS-trådnavn. 

**Tolkning av roller (H):** SystemInitTask setter opp globale tjenester og andre tasks; KeyProcTask behandler frontpanelinput; GuiProcTask presenterer data; SsmProcTask er trolig en sentral tilstandsmaskin (forkortelsen er ikke verifisert); FuncProcTask er et godt inngangspunkt for funksjonslogikk; ParseProcTask behandler fjernkommandoer; PeriodicProcTask periodisk arbeid; usbTask og SaveFileTask I/O og lagring. De faktiske meldingskøene og taskinteraksjonene krever kryssreferanser. MQX-semafornavnene `Scp_CmdSem4ID` og `Scp_InQSem4ID` er påvist.

### i.MX28-periferi (B + D)

Et begrenset skann av to kode-rike intervaller finner 241 PC-relative ARM LDR-kandidater som henter konstanter i området 0x80000000–0x800FFFFF. Nedenfor er grupperingen etter sidebase, med navn fra NXP reference manual [6]. Fordi skannet er lineært og inneholder ukjente dataområder, er tallene kandidater, ikke antall verifiserte registeroperasjoner.

| Base | NXP-blokk | Kandidatref. |
|---|---|---:|
| 0x80004000 | APBH DMA | 1 |
| 0x8000A000 | BCH ECC | 3 |
| 0x8000C000 | GPMI NAND-grensesnitt | 10 |
| 0x80010000 | SSP0 (SPI/SD/MMC) | 6 |
| 0x80018000 | PINCTRL | 87 |
| 0x8001C000 | DIGCTL | 1 |
| 0x80024000 | APBX DMA | 7 |
| 0x8002A000 | PXP pikselprosessor | 20 |
| 0x80030000 | LCDIF | 38 |
| 0x80040000 | CLKCTRL | 22 |
| 0x80044000 | POWER | 8 |
| 0x8006A000 | UARTAPP0 | 1 |
| 0x80072000 | UARTAPP4 | 2 |
| 0x80080000 | USB controller 0 | 6 |
| 0x800F0000 | ENET | 29 |

IRQ-kode har i tillegg referanse til ICOLL 0x80000000. Kandidatene er en sterk plattformindikasjon, og en konkret start for å kartlegge SPI-transaksjoner, GPIO og display – men identifiserer ikke hvilken chip-select eller ekstern periferikrets som er tilkoblet.

## 5. SCPI – rekonstruert kommandotre (B)

Den viktigste nye dokumentasjonen er det fullstendige maskinlesbare treet. Innebygde strengnavn kan alene gi falske treff; her er både forbindelser og funksjonspekere bekreftet.

```
GEL 0x70F1E4 = RAM 0x4070F170: 433 × 16-byte records
GEL 0x75DF7C = RAM 0x4075DF08: 351 × 4-byte handlers
GEL 0x79B084/88: begge tabellpekere står ved siden av hverandre
```

Hver node er fire LE32-ord: long-name-peker, short-name-peker, linkord (høy 16 bit = neste sibling, lav 16 bit = child) og flags/handlerord. 0xFFFF markerer fraværende link. Alle 433 noder kan nås fra node 0 uten sykler eller duplikatbesøk. Terminalflagg er 0x100 (313) eller 0x101 (38); den eksakte semantiske forskjellen mellom disse er ikke etablert. Lav 16 bit i terminalordet er handler-ID. ID-ene dekker 0–350 nøyaktig én gang.

| Toppgren | Antall terminaler |
|---|---:|
| SOURce | 155 |
| DEBug | 52 |
| SYSTem | 43 |
| CALibration | 30 |
| FETCh | 13 |
| MEASure | 13 |
| LXI | 10 |
| STATus | 9 |
| TRIGger | 3 |
| PROJ | 3 |
| LIC | 3 |
| Standardkommandoer (*) | 17 |
| **Totalt** | **351** |

Interne grener kan være skjult, fabrikksensitive, tilstandsavhengige eller ikke støttet på alle modeller. Tabellen dokumenterer hva som ligger i parserens statiske tre, ikke et anbefalt kommandosett. Bruk den offisielle programmeringsmanualen [3] for støttede kommandoer og gyldige parametere; ingen eksperimentelle kalibrerings-, service- eller lisenskommandoer er kjørt.

Eksempel på faktiske address mappings:

| Handler-ID | Kommando | Handler RAM | Primært videre kall (kandidat) |
|---:|---|---|---|
| 4 | *IDN? | 0x4052B8C8 | 0x4053A520 |
| 39 | MEASure:VOLTage:DC? | 0x4052BE08 | 0x4053AE30 |
| 42 | MEASure:CURRent:DC? | 0x4052BE98 | 0x4053AEE4 |
| 55 | SOURce:INPut:STATe | 0x4052C1A0 | 0x4053B508 |
| 61 | SOURce:FUNCtion | 0x4052C488 | 0x4053B7C8 |
| 68 | SOURce:CURRent:LEVel:IMMediate | 0x4052C7A0 | 0x4053BF30 |
| 94 | SOURce:CURRent:TRANsient:FREQuency | 0x4052DBB8 | 0x4053F988 |

Eksempel: IDN-handleren utfører BL til 0x4053A520 og deretter BL til 0x405371F8. Målewrapperne starter med å kalle hvert sitt måle-/formatteringslag og har 0x405371F8 ved slutten av vellykket forløp. SOURCE-wrappere behandler argumenter med validerings-/parserkandidater før funksjonsspesifikt kall. Tre adresser forekommer svært ofte:

- 0x405371F8: 338 av 351 wrappere; sannsynlig felles slutt-/resultathåndtering.
- 0x40537F54 og 0x40537F60: begge funnet i 208 wrappere; sannsynlig argumentbearbeiding.

Dette bygger på lineær ARM-disassembly mellom hver neste stigende handlerpeker. Det er ikke en komplett kontrollflyt-/kallgraf; inline literal pools, betingede grener og indirekte kall er ikke fullt analysert. CSV inneholder faktiske call-site-adresser slik at alt kan etterprøves. Kommandoenes lange/korte stier representerer navnevalgene i treet, ikke nødvendigvis hvilke mellomnivåer SCPI-parseren tillater å utelate.

## 6. Kommunikasjon, lagring og firmwaremoduler

### Nettverk og USB (B)

lwIP er påvist via 27 forekomster og kildekodestier til bl.a. Ethernet, ARP, IPv4, DHCP, AutoIP, ICMP, TCP, UDP, sockets og buffersystem. LXI-identifikasjon, VXI-11, webserver, mDNS/DNS-SD og LXI XML er identifisert. Et XML-fragment på 0x79B7BC oppgir socket-format med port **5555**. Dette er statisk evidens, ikke en nettverksskan av instrumentet. Aktivering av LAN og tilgjengelige protokoller kan avhenge av variant/opsjoner.

USB host-stakk er identifisert med EHCI-kildebaner og mass storage-strenger; USB-device-stakk har også referanser. Firmwarepakken oppdateres fra USB ifølge instruksjonene. Det er ikke bevist inntil hvilken grad USB-oppdateringsfunksjonen kjøres av separat bootloader kontra hovedapplikasjon.

### NAND og FRAM (B/D)

UFFS (Ultra-low-cost Flash File System) refereres i NAND-stakkens kildebane ved 0x79BEB4, hvilket er evidens for en NAND-filsystemkomponent. Dette er en del av kjørbar applikasjon – oppdateringsfilen er ikke dermed et rått UFFS-filsystem med OOB/ECC-data.

| String/funksjon | Eksempel på GEL-offset | Tolkning |
|---|---|---|
| CalDataBack.txt | 0x813A20 | Kalibreringsbackup-kandidat |
| CalData.txt | 0x815EBC | Kalibreringsdatafil |
| SysLog.txt | 0x8139B0 | Systemlogg |
| DL_RecordData | 0x8139D0 | Måle-/record-data |
| checkfs.txt | 0x8161EC | Filsystemkontroll-kandidat |
| c:/DL3000Update.GEL | 0x812498 | Update-filbane |
| Scp_CmdSem4ID | 0x813A60 | SCPI-semafornavn |

Revisjon 3 beskriver formatet for begge CalData-filene. Brukerhåndboken angir intern Disk C og ekstern Disk D. Innholdet på et konkret instrument er ukjent. Rigols declassification guide [2] beskriver FRAM for vedvarende settings og kalibrerings-/lisensdata, NAND for system- og FPGA-firmware og SPI-flash for bootloader. Bevar enhetsspesifikk kalibrering ved enhver videre undersøkelse.

### Diagnostikk og analog kontroll (B/H)

I binærfilen finnes SPI-kommunikasjonsfeil ved 0x722E17 og alarmer knyttet til OVP (0x7228BD), OCP (0x7228E5), OPP (0x722D9C), OTP og reversert polaritet. Et diagnostikkformat på 0x79BCBC refererer til OppRef, VmonTrig, ImonTrig, OcpRef, OvpRef, Temp1 og Temp2. Det er konkrete søkeankere, ikke et kart over registeradresser eller målekretser i FPGA.

Måle- og kontrollsystemet har sannsynligvis hurtigere sanntidsfunksjoner i FPGA og dedikert analog regulering enn MQX kan garantere. ADC, FPGA, referanse-/styresignalene og direkte effekttrinn er derfor prioritert ved videre analysesteg. Hvilke komparatorer og vern som virker uavhengig av CPU, faktisk oppdateringsfrekvens på FPGA-link, og signalkoding er ikke fastslått.

### SSP0-transport – nytt konkret inngangspunkt (B/H)

En manuell inspeksjon av ARM-koden bekrefter faktiske send/mottaksløkker rundt SSP0, ikke bare literal-kandidater:

| RAM-adresse | Analysert funksjon | Observasjon |
|---|---|---|
| 0x405B1CE4 | Initialisering | Registerkonfigurasjon, GPIO-lignende hjelpefunksjoner, SSP0 CONTROL/TIMING |
| 0x405B1DE8 | Mottak | Leser 0x80010090, lagrer byte i en buffer, har statuspolling og begrenset venteløkke |
| 0x405B1EC8 | Sending | Leser byte fra buffer, skriver 0x80010090, har tilsvarende statuspolling |
| 0x405B1FC0 | Tabellbasert CRC-8 (poly 0x31, init 0xFF) | Startverdi 0xFF, oppdatering med oppslag indeksert av akkumulert verdi XOR neste byte |
| 0x4056C434 | Handshake-/utvekslingskandidat | Sender og leser respons med SSP0-rutinene; repeterer ved avvik |
| 0x4056C4B4 | Transaksjonskandidat | Bygger buffer; kaller sjekksum, sender og leser svar |

Ved RAM 0x405B1FBC står literalpekeren 0x80010090 (SSP0 DATA). 0x405B1F44 henter den i sendeloopen, og 0x405B1F48 skriver databyte. RX-rutinen ved 0x405B1E5C henter samme peker, leser register og lagrer laveste byte. Sjekksumtabellen er pekt til fra RAM 0x405B2018 → 0x40A02A88, **utenfor** GEL-payloaden; revisjon 2 rekonstruerer tabellen fra oppstartens komprimerte data. Alle 256 verdier matcher polynom 0x31, init 0xFF, uten refleksjon eller slutt-XOR.

Det er et stort klyngemønster med gjentatte BL-kall fra området 0x4056C434–0x405726A0 til både send og mottak. Dette er svært interessant som serialisert kommando-/registerlag. Tredjepart [7] beskriver CPU↔FPGA over SPI, så den identifiserte transporten er en konkret FPGA-link-kandidat, men SSP0-enhetens eksterne mottaker, transaksjonsformat og alle registersemantikker må bekreftes med videre analyse. CSV-filene serial_call_candidates.csv, serial_disassembly.csv og literal_xrefs.csv dokumenterer adressegrunnlaget. Sjekksummen ovenfor gjelder denne transporten, ikke GEL-headerens ukjente integritetskontroll.

Ytterligere literal-XREFs:
- ParseProcTask henter tre og handlerpekere ved 0x4079AFC0 og 0x4079AFC8, og kaller 0x4053A1FC med disse dataene; dette bekrefter forbindelsen til parseren.
- Semaformerkene for SCPI brukes fra instruksjoner ved 0x40539F40 og 0x40539F64.
- CalData.txt og CalDataBack.txt har direkte literal-loads ved RAM 0x407712AC og 0x407712BC.

## 7. Fysisk arkitektur og kretskort

Se den separate, detaljerte [maskinvaredokumentasjonen](HARDWARE.md) for blokkdiagram, fotoindeks, merking på analogkortet, minnekart, modellforskjeller, kildeforbehold og forslag til videre arbeid. Bilder fra EEVblog/Imgur er lenket, ikke kopiert.

Kort fortalt:

- **F/D/T:** CPU-/applikasjonsdelen er rapportert i.MX283, i en familie hvis registerkart er uavhengig bekreftet fra firmware. Det separate analogkortet er synlig med Spartan-6, MOSFET-er, termisk kjøling, transformator og måle-/kontrollkomponenter.
- Analogkortmerkingen DL3000L_AnalogBoard_V01.01 og dato 2016-10-26 er synlig i både DL3021 og DL3031-albumene. Dette er evidens for felles designrevisjon i de to fotograferte eksemplarene, ikke lik kapasitet.
- Rigols guide [2] angir separat SPI-bootloader, NAND for FPGA- og systemsoftware og FRAM for vedvarende data; DDR2 oppgis med tvetydig enhet. Dokumentet inneholder også eldre DG1000Z-sideføtter, så fysisk layout må kryssjekkes. En FPGA-bitstream er ikke identifisert separat i denne GEL.
- CPU-applikasjonen er en sannsynlig styrings-/brukergrensesnittdel av den komplette elektroniske lasten. Verken CPU-binären eller fotoene alene gir et fullstendig analogskjema.

## 8. Anbefalt arbeidsrekkefølge for videre reversering

### 8.1 Ghidra-oppsett og symboler

Installer Python 3 og valgfritt Capstone 5, kjør verktøyet fra ZIP-mappen:

```bash
python -m pip install capstone
python tools/analyze_dl3000.py /sti/til/DL3000_Firmware_Update_v1.05.zip --out extracted --extract
```

1. Importer `extracted/DL3000_ram_40000000.bin` som **Raw Binary**. Velg ARM little-endian 32-bit, ARMv5T/ARMv5 i Ghidra-versjonen din (ofte ARM:LE:32:v5t); standard/default compiler convention dersom ikke nærmere kjent. Base 0x40000000.
2. Opprett funksjon ved 0x40795454 (ARM), og de 6 øvrige vektormålene. Headeren finnes i fullstendig dekodet GEL dersom du trenger vektorordene.
3. Sett Thumb-kontekst for 0x4079EEB4 fra BLX-instruksjonen. Ikke la global ARM-disassembly tolke grafikk og alle datablokker som kode.
4. Bruk `evidence/ghidra_labels.csv` for navn på tasks, vektorer, SCPI-handlere og tabeller. Medfølgende Jython-script kan importere etiketter; kjør det i Ghidras Python/Jython Script Manager. Scriptet er syntax-kontrollert, men ikke kjørt inne i Ghidra.
5. Definer tabeller med datatyper (strukturen i seksjon 4–5). La xrefs fra oppstart, tasks og parser styre den videre automatiske analysen.

```c
/* Deklarasjoner: rekonstruert datalayout, ikke original kildekode */
typedef struct {
    uint32_t id, entry, stack_bytes, priority;
    uint32_t name_ptr, attributes, parameter, timeslice;
} DL_TaskTemplate;

typedef struct {
    uint32_t long_name_ptr, short_name_ptr;
    uint16_t child, next_sibling;
    uint16_t handler_id, flags;
} DL_ScpiNode;
```

### 8.2 Prioriterte startpunkter

| Mål | Inngangspunkt | Hva bør fastslås |
|---|---|---|
| Boot og RTOS | 0x40795454, 0x4079EE80, 0x4077122C | Initsekvens, init task creation, scheduler |
| SCPI | 0x4079AFB8, 0x4070F170, 0x4075DF08 | Dispatcher, semaforer, feilkoder og svar |
| Dataflyt | 0x4053AE30, 0x4053AEE4 | Hvor måleverdier leses og skaleres, tidspunkt/ferskhet |
| Settpunkt-logikk | 0x4053BF30, 0x4053F988 | Flyt fra kommando til kontrollmodul |
| Sanntid/tilstand | 0x407999C0, 0x40772D18, 0x407970D4 | State machine, funksjonsmoduser, periodic processing |
| FPGA-transport | 0x405B1CE4, 0x405B1DE8, 0x405B1EC8, 0x4056C434 | SPI-driver, bufferlayout, chip select, registerprotokoll |
| Lagring | 0x40576AE0, UFFS-strenger, NAND/MMIO | Lagringsformat, NAND-partisjon og kalibreringsreferanser |
| GUI | 0x4079FEA4, 0x40000000 | Ressurstabeller og draw routines |

Disse målene er statiske startpunkter for dokumentasjon, ikke anbefalte modifikasjoner eller parametere til instrumentets vern.

### 8.3 Hva som ikke er ferdig rekonstruert

- Full CPU-dekompilering og komplette symbolske funksjonsnavn, grensesnitt og datatyper.
- Headerfelt, autentisering/integritetskontroll, headerens runtimeplassering og oppdateringsmekanismens interne kall.
- Bootloader som separat bilde, full NAND-layout, FRAM-dataformat og originale FPGA-bitstream/RTL.
- Eksakt analogkrets, partnummer for alle IC-er og FPGA-registerkart.
- Full ressurskatalog for frontpanelgrafikken og eventuell separat FPGA-konfigurasjon. Oppstartens dekomprimerte webressurser er nå kartlagt.
- Dynamisk analyse på fysisk instrument. Ingen firmwareendringer, ingen kommunikasjon med instrument eller testing av beskyttelsesfunksjoner.

Funnene er dermed et reproduserbart statisk kart, ikke original kildekode eller et komplett service- og reparasjonsskjema.

## 9. Kilder

**Primærkilde:** Brukerens opplastede ZIP, med GEL og de to medfølgende tekstfilene. Alle B-funn og CSV-data kan reproduseres lokalt fra den.

1. [Rigol DL3000 Data Sheet](https://beyondmeasure.rigoltech.com/acton/attachment/1579/f-0778/1/-/-/-/-/DL3000_DataSheet_EN.pdf) – modeller og rating.
2. [Rigol DL3000 Declassification Guide](https://cdn-aorpci9.actonsoftware.com/acton/cdna/1579/f-3a451199-f2d3-47d5-9ffb-641e2377ab4d/1/0/DL3000_Declassification%20Guide.pdf) – minnetyper og tiltenkt datalagring; se forbehold om gjenbrukt sidefot/layout.
3. [Rigol DL3000 Programming Guide](https://int.rigol.com/Images/DL3000_ProgrammingGuide_EN_tcm7-3979.pdf) – dokumenterte SCPI-kommandoer.
4. [Rigol DL3000 User Guide](https://www.rigol.com/dam/global/downloads/brochures/en/user-manual/dc-load/DL3000_UserGuide_EN.pdf) – funksjoner, modeller, sikkerhet og spesifikasjoner. Inkluderer nyere DL3041, som ikke er angitt støttet i v1.05-pakken.
5. [NXP i.MX28 datasheet](https://www.nxp.com/docs/en/data-sheet/IMX28CEC.pdf) – CPU, periferiblokker, varianter.
6. [NXP i.MX28 reference manual](https://www.nxp.com/docs/en/reference-manual/MCIMX28RM.pdf) – minne- og registerkart, særlig kapittel om memory map.
7. [Uavhengig DL3031-prosjekt, aioscilloscope](https://aioscilloscope.com/rigol-dl3031/) – rapporterte CPU-, DDR2-, ADC-, SPI- og skjermdetaljer; sekundærkilde, ikke en erstatning for fysisk verifikasjon.
8. [AMD/Xilinx Spartan-6 family overview DS160](https://docs.amd.com/v/u/en-US/ds160) – FPGA-familien.
9. [EEVblog DL3021/DL3031 tråd](https://www.eevblog.com/forum/testgear/dl3021-to-dl3031-conversion-discussion/msg4004695/#msg4004695), [DL3021 fotoalbum](https://imgur.com/a/Kjg2z5o), [DL3031 fotoalbum](https://imgur.com/a/OFUONn9) – direkte visuelt underlag, se HARDWARE.md.

Kilder besøkt 20. desember 2026.
