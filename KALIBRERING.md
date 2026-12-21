# DL3000 v1.05 · Kalibrering, regulering og diagnostikk

Revisjon 3, 20. desember 2026. Grunnlaget er ARM-koden og de gjenskapte RAM-segmentene fra GEL med SHA-256 a4f04fea98d3f8b509557c8f877c77f9a93d6aabfa6fe2e5103fa3cbfca8bb62.
Adressene angir RAM, med mindre de står som filoffset. Navnene på tabellene er beskrivende navn brukt i analysen.

## Hvordan kalibreringen kommer inn ved oppstart

Ved 0x407712A4 kalles 0x40585CF4. Denne rutinen initialiserer blant annet ti grupper med identitetskalibrering. Hver helning settes til 1, hver konstant og terskel til 0. Deretter prøver programmet å lese hovedfilen ved 0x407712B0. Negativ retur leder til et nytt forsøk ved 0x407712C0 med reservefilen. Etter det siste forsøket fortsetter programmet ved 0x407712C4.

| Funksjon | Observasjon |
|---|---|
| 0x405565F0 | Bygger sti med prefikset /user/ fra 0x40793934 |
| 0x40559A10 | Leser /user/CalData.txt eller /user/CalDataBack.txt i en midlertidig buffer |
| 0x40559A84 | Beregner kontrollord over 0xD02 byte |
| 0x40559A9C | Sammenligner med uint16 little-endian ved offset 0xD02 |
| 0x40559AB4 | Kopierer 0xD04 byte til 0x40A37B2C ved samsvar |
| 0x40559AE8 | Lagringsrutine. Kalles ved 0x40572B20 og 0x40572B2C med samme RAM-base og begge filnavn |

En forventet post er 3 332 byte. Koden ber om denne lengden. Det er ikke påvist en eksplisitt kontroll av filens totale lengde i leserutinen. Analyseverktøyet krever presis postlengde. Ved to mislykkede leseforsøk har ingen av disse kallene kopiert inn nye koeffisienter. Identitetsverdiene ved oppstart er ingen bekreftelse på målenøyaktighet.

Filsystemstien er etablert. Koblingen mellom /user/, fysisk NAND og eventuell separat FRAM-kopi er fortsatt ukjent. Rigols brukerhåndbok kap. 1 beskriver Disk C som internt minne og Disk D som eksternt. Dette alene knytter ikke en bestemt partisjon til /user/. Se [brukerhåndboken](https://int.rigol.com/Images/DL3000_UserGuide_EN_tcm7-3981.pdf).

### CRC for kalibreringsposten

0x40588F88 bruker startverdi 0xEBCC. Tabellen på 0x40A02B90 inneholder 256 little-endian 16-bitsord. Alle er verifisert mot MSB-først 0x1021 uten refleksjon eller slutt-XOR. ASCII 123456789 gir 0x6809. Dette er en separat CRC fra SPI-transportens CRC-8. Integritetsmekanismen for GEL er fortsatt uavklart.

## Filkart

Hver av de ti gruppene består av tre sammenhengende blokker av float32 little-endian. Først kommer alle a-verdiene, deretter alle b-verdiene og til slutt alle tersklene t. Hvert felt med indeks i ligger på oppgitt offset + 4i. For RAM legges 0x40A37B2C til filoffset.

| Gruppe | Antall | a | b | t | Identifikasjon |
|---|---:|---:|---:|---:|---|
| I_set | 25 | 000 | 064 | 0C8 | CC-settpunkt |
| aux1 | 20 | 12C | 17C | 1CC | Uavklart |
| I0 | 30 | 21C | 294 | 30C | Strøm, bit 31 klar |
| I1 | 20 | 384 | 3D4 | 424 | Strøm, bit 31 satt |
| V_set_150 | 40 | 478 | 518 | 5B8 | CV, områdekode 150 |
| V_set_15 | 45 | 658 | 70C | 7C0 | CV, områdekode 15 |
| V0 | 30 | 874 | 8EC | 964 | Spenning, bit 31 klar |
| V1 | 25 | 9DC | A40 | AA4 | Spenning, bit 31 satt |
| aux2 | 20 | B08 | B58 | BA8 | Uavklart |
| aux3 | 20 | BF8 | C48 | C98 | Uavklart |

275 plasser × 3 × 4 = 3 300 byte. Tabellenes kapasitet sier ikke hvor mange fabrikkpunkter som faktisk er brukt. 32 andre byte fordeler seg på mellomfeltet 0x474–477 og slutten 0xCE8–D03. Initialiseringen på 0x405861B4–0x40586214 nuller bl.a. halvord ved 0x474 og 0xCE8. To byte ved 0xCEA og 0xCEB kombineres av 0x4056FB0C–20. 0xCEC styrer om korreksjon benyttes i undersøkte CC- og CV-grener. En datostreng kopieres til 0xCEE med standardtekst 2016/11/2. Datoen er en standardverdi i programmet. Den kan ikke brukes til å fastsette instrumentets kalibreringsdato. 0xCFE og 0xD00 initialiseres til 0x8082. Kontrollordet ligger ved 0xD02. Resten av feltenes betydning er åpen.

## Målekjede og rettelse av revisjon 2

Ved enkeltmåling 0x405CA65C deles hvert av de to 32-bitsordene i en områdeindikator og en akkumulert størrelse. Koden bruker ikke fortegnsutvidelse. De to heltallsdivisjonene 0x405CA6C4 og 0x405CA71C skjer før flyttallskonvertering. Resultatet q lagres som uint32 ved målebuffer +0x2C og +0x30. Disse feltene ble feilaktig merket float32 i revisjon 2.

    q = (ord & 0x7fffffff) // D
    x = float32(q × k)
    i = tabellindeks(x, t)
    y = float32(float32(a[i] × x) + b[i])

| Kanal | Bit 31 | k × (2²⁴ − 1) | Tabell |
|---|---:|---:|---|
| I | 0 | 133,424 | I0 |
| I | 1 | 12,128 | I1 |
| V | 0 | 248,884 | V0 |
| V | 1 | 22,626 | V1 |

Disse fire verdiene følger av literalene på 0x4056EA28–40. To opptrer også uavhengig i CR- og CP-koden. Dette gir sterk støtte for to måleskalaer per kanal og en normalisering til 24 bit. Den fysiske ADC-typen, effektiv oppløsning og klokkefrekvens kan ikke utledes av dette alene.

For stigende terskler og vanlige endelige tall returnerer 0x4059119C indeks 0 dersom de to første tersklene er null eller x er mindre enn eller lik første terskel. Ellers velges intervallet t[i] ≤ x < t[i+1], med siste indeks for verdier over siste terskel. Begge kanaler begrenses nedad til null. Spenning før denne begrensningen lagres på +0x0C.

Effekt beregnes ved 0x405CA9A8. Hvis byte 0x40CC9F96 er null, nulles deretter strømfeltet ved 0x405CA9CC. Motstand beregnes etter dette, med resultat null for null strøm. Dekoderen beregner P og R med forutsetningen at denne statusbyten er ulik null. Status kan ikke leses ut av selve 09-byte svaret. Bølgeformbufferen på 0x40A34BE0 har 400 plasser. 0x40CC9F91 velger strøm (0), spenning (1), motstand (2) eller effekt (øvrige). Ett nytt punkt skyves inn etter at de 399 foregående flyttes.

### Hvorfor D er 21 eller 25

Ved 0x40772E40 hentes en verdi fra 0x40571D6C. Ved gyldig 0F-svar kreves øverste bit i første databyte satt. Fra de to databytene tolket som BE16 W beregnes f = 1000 × (W & 127) / (W >> 7). Bit 15 er med i nevneren. Sammenligningskonstantene er nær 45, 55 og 65. D er 21 for 55 < f < 65, ellers 25 for de undersøkte normale verdiene. 55 og 65 gir 25. Reservegrenen setter 25. Nærheten til 50 og 60 Hz tyder på nettfrekvenstilpasning. Signalkilden er uavklart.

Valget sendes videre til kortet. 0x40772EC0 kaller 0x4056ED78 med D−1 og 0x40772ECC kaller 0x40570F34 med D. Sistnevnte koder heltallsdelen av 2²⁰ / D. Dette knytter to tidligere uklassifiserte kommandoer til samme divisor som ligger i 0x40CC9F2C.

| D | C4 data | 8A data, desimalt |
|---:|---:|---:|
| 25 | 24 | 41 943 |
| 21 | 20 | 49 932 |

## Hva ARM gjør i reguleringsmodusene

I uttrykkene nedenfor er aI og aV helningene for valgt strøm- og spenningssegment, bI og bV er konstantleddene. Formlene er algebraiske beskrivelser før heltallskonvertering. Flyttallsavrunding kan påvirke siste bit.

| Modus | Start | Dataflyt |
|---|---|---|
| CC | 0x4055FE6C | Leser 0x40A35224. Velger I_set og beregner (Isett − b)/a når kontrollfeltet er null. Kall til 04 ved 0x4055FFC4. |
| CV | 0x40560254 | Leser 0x40A3523C og områdebyte +4. Ved 15 velges 45 plasser og korrigert verdi multipliseres med 10. Ved 150 brukes 40 plasser. Kall til 03 ved 0x40560464. |
| CR | 0x40560788 | Leser R fra 0x40A3524C og V fra målecachen. Danner V/R ved 0x405607C0 og velger I0-segment ved 0x405607D4. |
| CP | 0x40560A4C | Leser P fra 0x40A35264 og V fra målecachen. Danner P/V ved 0x40560A90. Velger I0 og I_set ved 0x40560AA4 og 0x40560AB8. |

### Fire felt som forbinder kalibrering og kortkommunikasjon

| Opcode | ARM-rutine | Beregnet uttrykk | Feltbredde |
|---|---|---|---|
| 80 | 0x40570C54 | 65535 × bV / (aV × 248,884) | 16 bit |
| 81 | 0x40570DC8 | 65535 × bI / (aI × 133,424) | 16 bit |
| 82 | 0x4057106C | 1024 × R × (aI × 133,424) / (aV × 248,884) | 32 bit |
| 83 | 0x4057135C | 65536 × 65535 / (aI × aV × 133,424 × 248,884) | 32 bit |

I CR-banen kommer 82 fra 0x40560814. CP-banen kaller 83 fra 0x40560B20. Dermed er 83 en skaleringskoeffisient. Den alene uttrykker ikke ønsket effekt. ARM bruker V/R og P/V til å finne aktuelle kalibreringssegmenter. At mottakeren også får koeffisienter, støtter at den utfører videre beregninger. De raskeste reguleringssløyfene kan ikke plasseres entydig mellom FPGA og analogdel ut fra disse ARM-kallene.

## Diagnoseverdier i 0A

For hver av tolv kanaler leses et big-endian uint16-par. Med r som råverdi beregnes r × faktor / 65535. Temperaturkanalene behandles videre med divisjon på 0,01 og tillegg av −50. Dermed er temperaturuttrykket 500 × r / 65535 − 50. Navnene på de syv kjente kanalene kommer fra selvtestformatet. De øvrige navnene er posisjonsnummer.

| Indeks | Kanal | Første byte | Faktor | Omtrentlig kontrollvindu |
|---:|---|---:|---:|---|
| 0 | OppRef | 1 | 25,1 | Flagg settes direkte til 1 |
| 1 | VmonTrig | 4 | 5 | 0 til 0,5 |
| 2 | ImonTrig | 7 | 5 | 0 til 0,5 |
| 3 | felt 3 | 10 | 5 | Flagg settes direkte til 1 |
| 4 | OcpRef | 13 | 12,525 | 1,8 til 3 |
| 5 | OvpRef | 16 | −25,55 | −10,6 til −9 |
| 6 | Temp1 | 25 | 5 | −10 til 125 etter omregning |
| 7 | Temp2 | 28 | 5 | −10 til 125 etter omregning |
| 8 | felt 8 | 31 | −37,5 | −17 til −12 |
| 9 | felt 9 | 34 | 5 | 1 til 1,5 |
| 10 | felt 10 | 37 | 39,05 | 12 til 15,6 |
| 11 | felt 11 | 40 | 5 | 3,1 til 3,5 |

Sammenligningsgrensene er avrundet fra float32. Ved de ti vindussjekkene blir flagget 1 innenfor vinduet. Dekoderen setter også byte +12 i flaggbufferen til 1. Identiteten til forsyningsskinnene er foreløpig en hypotese. Vinduene beskriver intern diagnose og gir ingen tillatte belastningsgrenser for instrumentet. Særlig viktig ved feilsøking er at OppRef får et ubetinget flagg i denne rutinen. En slik status alene bekrefter ikke at referansen er målt innenfor toleransen.

## Reproduksjon og begrensninger

Kjør fra utpakket ZIP med Python 3. Skriptene leser kun lokale filer. Eksempelfilene med svar og kalibrering er ikke del av firmwarepakken.

```
python tools/check_rev3.py DL3000_Firmware_Update_v1.05.zip kontroll
python tools/dl3000_read.py cal CalData.txt
python tools/dl3000_read.py timing svar0f.bin
python tools/dl3000_read.py diag svar0a.bin
python tools/dl3000_read.py measure svar08.bin --divisor 25 --cal CalData.txt
```

Siste kommando forutsetter at D er fastslått til 25 og at kalibreringsfilen tilhører samme instrument. Uten --cal vises de ukorrigerte verdiene. For 161-byte svar oppgis grupperte råord og flagg uten kalibrering eller batchstatistikk. Svarfilene skal inneholde ekkobyten først, uten tidsstempler eller SPI-adapterens ekstra innramming. Programmet skriver JSON til standard ut. Det finnes ingen kode for å endre eller skrive kalibrering til instrumentet.

check_rev3.py kontrollerer 29 ARM-kall, ti initialiseringsløkker, skaleringskonstanter, hele CRC-tabellen og filnavn fra den originale v1.05-pakken. Den tester dekoding på syntetiske data i minnet. Filene i evidence/rev3 inneholder adressene og feltkartet. Diagnosenavn og tolkning av funksjonene er basert på manuell disassembly. Full ARM-emulering, prøving på et fysisk instrument og sammenligning med faktisk CalData og SPI-opptak gjenstår.
