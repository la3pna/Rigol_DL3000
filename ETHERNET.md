# Read calibration fields over Ethernet

The reader captures two live calibration words and optionally reads working points and diagnostic values. **This is a partial snapshot.** No complete export of the 3,332-byte CalData record has been identified in the v1.05 SCPI tree. The snapshot cannot restore an instrument or establish calibration accuracy.

## Usage

Use Python 3.9+ from the repository root. Replace the example IP with the instrument's LAN address. The tool uses only the standard library and the adjacent dl3000_read.py module.

```sh
python tools/read_cal_lan.py 192.168.1.50 -o offsets.json
python tools/read_cal_lan.py 192.168.1.50 --points --diagnostics -o extended.json
python tools/read_cal_lan.py 192.168.1.50 --compare CalData.txt -o comparison.json
python tools/test_cal_lan.py
```

Raw TCP defaults to port 5555 from the embedded LXI XML. Use --port or --timeout (seconds) as needed. Commands end with CR LF. Replies must end with LF or CR LF. No VISA dependency. Only explicitly listed queries are issued. The tool never starts calibration, saves settings, clears status, runs self-test or changes input state.

The first query is *IDN?. A Rigol DL3021, DL3021A, DL3031 or DL3031A identity is required. The firmware version is recorded but not enforced. The analysis applies to v1.05 only. Internal queries may be unavailable in normal operation or on other firmware. A user capture confirms the basic queries on a DL3031A running 00.01.05.00.01 over TCP port 5555. An extended capture on the same model and firmware also returned all 24 requested replies. Use an idle instrument. If a query times out, check the pending field, LAN configuration and raw socket availability. The reader stops on error to avoid associating a delayed reply with a later query.

Output is a new JSON file with timestamp, host, replies, parsed values and completion status. Existing files are never overwritten. A failed session can leave partial JSON. The complete flag refers to requested queries only. The identity can contain the serial number, so keep snapshots private. With --compare, the existing offline decoder checks local record length, CRC and floating-point validity, then compares only the two words. Exit code 2 indicates disagreement after a completed comparison. A match does not verify the remaining bytes or device identity.

## Evidence from the v1.05 ARM image

Addresses below are RAM addresses. See [the SCPI tree](evidence/scpi_commands.csv), [wrapper calls](evidence/scpi_direct_calls.csv) and [record layout](CALIBRATION.md).

| Query | ID | Wrapper → implementation | Returned data |
|---|---:|---|---|
| CAL:BIAS:CCOF? | 239 | 0x40533EB0 → 0x40546D4C | Two unsigned halfwords formatted as decimal integers |
| CAL:OFFS? | 214 | 0x405332A0 → 0x40545E78 | Independent read of first word |
| CAL:ADC? | 220 | 0x40533644 → 0x405463EC | One working float per query |
| CAL:DAC? | 217 | 0x405333D4 → 0x40546040 | One working float per query |
| CAL:DATA:GET? | 236 | 0x40533D88 → 0x40546B78 | Twelve cached diagnostic floats |

The two LDRH instructions at 0x40546D60 and 0x40546D68 read 0x40A3882A and 0x40A3882C. Subtracting the calibration base 0x40A37B2C gives 0xCFE and 0xD00. The format at 0x40818990 is %d,%d. The alternate path loads the first halfword at 0x40545E88 with format %d. Defaults of 0x8082 are possible. These are live RAM values. Their equality to persistent storage requires independent checking.

### Optional working points

The ADC and DAC wrappers accept three arguments. The implementation compares mode and X/Y strings and checks index below two. Example query syntax inferred from the parser is `:CAL:ADC? CC,X,0`. For each row below the tool reads indices 0 and 1 from both axes. Addresses are offsets from **0x40A020A8** plus four times index. This is separate from the active coefficient arrays. The fields may contain defaults or stale session values.

| Query | Mode | X offset | Y offset |
|---|---|---|---|
| ADC | CC | 0x1F4 | 0x26C |
| ADC | CV | 0x6A4 | 0x71C |
| DAC | CC | 0x014 | 0x08C |
| DAC | CV | 0x3D4 | 0x488 |
| DAC | CR | 0x884 | 0x8D4 |

### Diagnostic ordering

CAL:DATA:GET? formats twelve %f values at 0x40546CB0 using format 0x407A04D8. The source is the diagnostic cache at 0x40A388E0. The first load at 0x40546B88 uses +0x28, and 0x40546BE8 also uses +0x28. Thus the zero-based cache indices in reply order are **10, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11**. The first value cannot be assumed to be OppRef. The query does not refresh the cache in this handler. See [diagnostics](CALIBRATION.md) for index meanings.

## Validation scope

Eight local tests cover successful extended capture, refusal to overwrite, wrong instrument identity, inconsistent offsets, malformed fields and nonfinite values. The simulator validates client behavior. Actual query availability, field freshness, transport framing and persistence still require instrument confirmation.

## Hardware confirmation and offset selection

One DL3031A capture contained exactly three successful queries. The first integer returned by CAL:BIAS:CCOF? agreed with CAL:OFFS?. It differed from the startup default while the second matched that default. This observation establishes neither persistent file contents nor measurement accuracy. The capture and instrument identifiers are excluded.

Both words initialize to 0x8082 at 0x4058673C–0x40586758. The ARM routine at 0x40575D34 compares the byte at CC configuration base 0x40A35224 + 0x14 with the first byte at 0x40A3894C. Equality selects the second offset (record +0xD00) at 0x40575D50. Otherwise it selects the first (+0xCFE) at 0x40575D60. Both paths call 0x4056CBC8, which passes the selected word and selector zero to 0x4056CAA4. The latter serializes opcode 02, selector, high byte, low byte and CRC. This describes internal ARM behavior only. The LAN reader never transmits internal frames.

This supports two selectable CC offsets. Physical range assignment and the conversion from code counts to amperes remain unresolved. CAL:OFFS? always reads the first word regardless of the branch above.

## Extended capture on DL3031A v1.05

All 20 ADC/DAC working-point queries returned 0.000000 in one completed session. Both offset readings agreed with the earlier basic session. The zero values refer to the separate working area and cannot establish the contents of the active calibration tables.

The first and eleventh diagnostic values matched exactly, as predicted by the duplicate load of cache index 10. All ten fields with conditional checks were inside the approximate windows in [CALIBRATION.md](CALIBRATION.md). The two remaining positions have no conditional checks here. This snapshot cannot establish the age of the cached samples, the actual OppRef value or absolute calibration accuracy.

The client sets pending immediately before each query. A timeout with zero replies and no pending key indicates failure before the first query. Check the destination host and port before troubleshooting SCPI syntax. An existing output file is a separate local error.

## Optional session flags

Run the following from the repository root, substituting the instrument address.

```sh
python tools/read_cal_lan.py 192.168.1.50 --flags
```

The reader first performs the three basic queries. It appends four queries when --flags is supplied, after any optional point and diagnostic requests. Default timestamped filenames avoid overwriting previous captures. A DL3031A running 00.01.05.00.01 answered all 28 queries with --points --diagnostics --flags. Each of the four CAL:VAL? queries returned 0. This confirms the query syntax and the zero response on one unit. The 1 response remains untested.

| Query | Byte offset from 0x40C0A154 |
|---|---|
| CAL:VAL? CC,DAC | 0x01 |
| CAL:VAL? CC,ADC | 0x02 |
| CAL:VAL? CV,DAC | 0x05 |
| CAL:VAL? CV,ADC | 0x06 |

Wrapper 0x40533BF8 passes two arguments to 0x40546918. Mode and converter strings occur at 0x40546CC0, 0x40546D44, 0x40546CC4 and 0x40546CC8. The handler returns 1 when the corresponding byte equals 1, otherwise 0. Session initialization also writes these flags. Neither value establishes the validity of stored calibration or the accuracy of the instrument. No calibration session is started by this reader.

## Repeatability of the readout

The 24 replies shared by two captures taken about 13 minutes apart matched exactly after line-ending and whitespace removal. This includes the full diagnostic string, down to six decimal places on both temperatures. Treat CAL:DATA:GET? as a cached snapshot with unknown sample age. Repeating it does not establish thermal stability. Firmware handler 0x40546B78 reads the cache without requesting a conversion.

The four zero session flags can coexist with a non-default offset word. The test provides no basis for inferring loss of calibration or for initiating recalibration. No device identifiers or raw captures are included.

## Comparing startup and runtime temperatures

From the repository root, substitute your instrument address and run

```sh
python tools/read_cal_lan.py 192.168.1.50 --thermal 30 --interval 2
```

After the three standard queries, each sample reads CAL:DATA:GET? and DEB:TEMP? in that order. Each JSON temperature_samples entry retains diagnostic_C and runtime_C in Temp1, Temp2 order, with host UTC at completion of the pair. The interval is a delay between pairs. The replies and values dictionaries keep only the last response per command. Sampling stops on a missing or malformed response. Completed pairs remain in the file. No load change, self-test or debug enable command is sent. A DL3031A running 00.01.05.00.01 completed a 30-pair hardware capture.

### Why these readings can differ

| Source | ARM path in v1.05 | What the query reads |
|---|---|---|
| Startup diagnostics | FuncProcTask calls 0x405C9408 at 0x40772D70 before its main loop. After a successful check at 0x405C945C, it requests opcode 0A at 0x405C9464 and calls 0x40587B2C on success. | CAL:DATA:GET? reads diagnostic floats at 0x40A388E0. Zero-based fields 6 and 7 are the temperatures. |
| Runtime measurements | 0x405C9480 requests opcode 09 and writes two converted floats at 0x405C950C and 0x405C958C. | DEB:TEMP? (ID 287) calls 0x40547EAC. Loads at 0x40547EBC and 0x40547EC4 read 0x40A34B7C + 0x24 and + 0x28. Format at 0x408189F8 is %f,%f. |
| Self-test flags | The v1.05 *TST? handler at 0x4053A574 reads seven bytes at 0x40A38914 plus offsets 0, 1, 2, 4, 5, 6, 7 and calls the formatter at 0x4053A658. | The handler reports stored flags. It contains no call to acquire a new diagnostic frame. |

A scan of aligned ARM direct calls in 0x4052B000 through 0x407A0FFC found one caller of 0x405C9408 and six of 0x405C9480 (0x405CA620, 0x405CABEC, 0x405CB188, 0x405CB31C, 0x405CB4CC and 0x405CB538). Indirect calls and Thumb code can escape this scan. Neither query forces conversion. If runtime temperatures change while diagnostic temperatures remain constant, the two caches have different update histories. Constant readings alone cannot establish whether either cache was refreshed. The sensor locations and sample ages are unknown.

### Paired hardware observations

Over 58.596 seconds, all 30 diagnostic temperature pairs were identical while both runtime channels changed. Runtime channel 1 occupied five distinct levels and channel 2 occupied seven. Both ended four code steps above their respective starting values. The capture establishes different update histories. It cannot determine the internal refresh period, sensor location or absolute accuracy.

For each runtime reading T, reconstruct the nearest candidate code with round((T + 50) * 65535 / 500). Converting each candidate back with float32(code * 500 / 65535 - 50) and formatting to six decimals reproduced all 60 reported values. The implied code spacing is about 0.0076295 °C. This checks consistency with the firmware scaling model. Physical ADC resolution and sensor accuracy require independent evidence.

## Calibration ADC range bytes

Run from the repository root with your instrument address.

```sh
python tools/read_cal_lan.py 192.168.1.50 --ranges
```

This adds two read-only queries after the normal offset checks. When combined with thermal sampling the range queries run first. A DL3031A running 00.01.05.00.01 completed all 30 queries with --points --diagnostics --flags --ranges. Both range queries returned HIGH. The 28 shared replies matched the earlier capture. LOW remains untested on hardware. The new fields are independent of the two-word --compare check.

| Query | Active record offset | RAM | Handler load |
|---|---|---|---|
| CAL:ADC:RANG? C | 0xCEA | 0x40A38816 | 0x40546700 |
| CAL:ADC:RANG? V | 0xCEB | 0x40A38817 | 0x4054675C |

SCPI ID 223 passes one argument at 0x40533950 to 0x405466CC. The strings at 0x4054690C, 0x40546910 and 0x40546914 are C, LOW and V. HIGH is at 0x40818988. The handler reports LOW for byte 1 and HIGH for byte 0. Other values can return without formatting a reply. A timeout alone cannot establish the cause.

The observed HIGH/HIGH pair decodes to two zero bytes and inferred code 0. This is a prediction from the ARM code, without a physical SPI capture or persistent file comparison. The JSON field adc_range_bytes reconstructs the two bytes from the replies. The inferred_range_code field models (C << 1) OR V, observed at 0x4056FB0C–0x4056FB20 before the call to 0x4056DA04 (opcode 3D). This separate configuration path is never invoked by the reader. These are calibration range selections. Their relationship to the active measurement range during automatic operation remains unverified. See [storage analysis](STORAGE.md).

## Comparing the operating range with the calibration ranges

Two 30-query captures from one DL3031A had identical replies. The operator reported a 6 A selection for the first and 60 A with the load off for the second. Both calibration range replies were HIGH. Neither capture included the normal range query. The two settings therefore come from operator observations. The calibration replies alone cannot identify the operating range.

Use the new optional readout in steady CC mode. Replace the example host with the instrument address.

```sh
python tools/read_cal_lan.py 192.168.1.50 --ranges --operating-range
```

The extra query is :SOUR:CURR:RANG? (ID 71). The JSON values dictionary records the integer result separately from the calibration selections. The no-argument path at 0x4053C7EC loads the CC configuration byte at 0x40A35238. Depending on mode, the dispatcher can substitute transient configuration bytes at 0x40A35274, 0x40A35298 or 0x40A352B4. Formatting uses %d at 0x4053CB54. Two subsequent six-query captures on the same DL3031A confirmed the operating range readout at 60 A and 6 A. Only :SOUR:CURR:RANG? changed. Both calibration range queries returned HIGH in both captures and both offset replies remained identical. The calibration queries cannot distinguish these operating ranges under the observed conditions. These replies do not identify the applied offset or the measurement ADC range bit. It sends no range changes. See [the two offset paths](CALIBRATION.md#cc-range-and-offset-selection).

## Cached ADC and DAC codes

For a range comparison, leave the load off and keep the mode, setpoint and terminal conditions unchanged where possible. Run this command several times at each manually selected CC range (6 A and 60 A on the tested DL3031A). Each run creates a timestamped file by default.

```sh
python tools/read_cal_lan.py 192.168.1.50 --operating-range --ranges --codes
```

The optional queries below come from static analysis of v1.05. Two captures on the same DL3031A running 00.01.05.00.01 confirmed both queries with the `BOTH` argument and their integer reply format.

| Operating range | ADC current | ADC voltage | DAC current | DAC voltage |
|---|---:|---:|---:|---:|
| 6 A | 130048 | 99390 | 1 | 0 |
| 60 A | 130065 | 99390 | 1 | 0 |

Only the operating range and cached ADC current changed across the eight replies. Both calibration selectors remained HIGH and the CC offset pair stayed at 32961 and 32898. The +17 count difference cannot be attributed to switching ranges from one observation per range. Load state was not logged. Repeat a 6 A → 60 A → 6 A sequence with several captures per step to check repeatability and drift.

Each JSON array under `values` contains current first and voltage second.

| Query | ID | Wrapper call → handler | Current RAM | Voltage RAM |
|---|---:|---|---|---|
| `:DEB:ADC:COD? BOTH` | 282 | 0x405353F4 → 0x40547D5C | 0x40A34BA8 | 0x40A34BAC |
| `:DEB:DAC:COD? BOTH` | 283 | 0x405354BC → 0x40547E04 | 0x40A34BB0 | 0x40A34BB4 |

Both handlers accept C, V or BOTH and format signed decimal integers using `%d` or `%d,%d`. They read cached words without triggering a conversion. The two replies can represent different update times.

- ADC stores at 0x405CA6D0 and 0x405CA728 on the single acquisition path retain the integer quotient `(word & 0x7fffffff) // D` before floating-point scaling, with D equal to 21 or 25. The range bit and division remainder are lost. The code alone cannot reconstruct the original sample.
- DAC current stores include 0x4055FF70, 0x40563F38 and 0x405CB7EC. Voltage stores include 0x40560454 and 0x405CBA70. At 0x40560454 the firmware saves the low 16 bits before calling 0x4056C98C. These are software values and cannot verify the analog output.

Compare variation within each range before attributing a difference to range selection. Unchanged codes with the load off may reflect stale data. Neither result alone establishes which CC offset is applied.

## Automated input-off CC sweep

This separate DL3031A script writes operating settings. Start with the input and transient function OFF and avoid other controllers during the run.

```sh
python tools/sweep_cc.py 192.168.1.50 --delay 3
```

The script sets 0, 1 and 5 A on the 6 A range, then 1 and 5 A on the 60 A range. It waits three seconds by default after each write, including the zero level before range changes. It checks input state, mode, range and level and records ADC/DAC codes, offsets, calibration selectors and SCPI traffic in one timestamped JSON file. It never enables the input or writes calibration data.

On success the original range is restored with the level left at zero. On interruption or unexpected replies the script stops sending commands. Check settings before enabling the input, as the last programmed level may remain active. The first hardware run stopped before any writes because the initial guard expected FIX. The revised sequence completed all five points on a DL3031A after the TCP reader was corrected to recognize queries with arguments.

In v1.05 the handler at 0x4053BC68 reports LIST for state 7 and BATT for 8. The default instruction at 0x4053BCB0 references WAV at 0x4053BCCC (ARM PC + 0x14), skipping FIX at 0x4053BCC8. WAV alone cannot establish the operating function. On WAV the script explicitly selects CC with `:SOUR:FUNC CURR` after checking input and transient status, then checks both again and verifies `:SOUR:FUNC?`. The previous function is not restored. The original range means the CC range after function selection.

### DL3031A input-off sweep results

All input and transient checks returned 0. The instrument reported CC and WAV throughout the checks. The script waited three seconds after each write and verified the final 6 A range and 0 A setpoint.

| Range (A) | Setpoint (A) | Current ADC | Voltage ADC | Current DAC | Voltage DAC |
|---:|---:|---:|---:|---:|---:|
| 6 | 0 | 130086 | 99391 | 1 | 0 |
| 6 | 1 | 130074 | 99391 | 1035 | 0 |
| 6 | 5 | 130050 | 99391 | 5175 | 0 |
| 60 | 1 | 130078 | 99390 | 1035 | 0 |
| 60 | 5 | 130076 | 99390 | 5175 | 0 |

The cached current DAC code follows the programmed setpoint even with input disabled. Both ranges gave (5175 − 1035) / (5 − 1) = 1035 counts per programmed ampere between these points. At zero the observed code was 1, one count above the extrapolated line. More low-level points are needed to distinguish rounding, offset and a minimum code. Equal cached codes do not establish identical analog gain or current accuracy.

The CC pair stayed at 32961 and 32898. Both calibration range replies stayed HIGH. The current ADC spanned 36 counts with one observation per point. A repeated sweep in alternating order would help separate time drift from setpoint effects.

### Detailed sweep up to 60 A

Disconnect the source from the load terminals before running this experiment. Leave the input and transient function OFF. Avoid front-panel changes and other controllers. An interrupted run can leave a high programmed level in place. Verify zero before reconnecting.

```sh
python tools/sweep_cc.py 192.168.1.50 --detailed
```

The optional 76-point sequence takes about four minutes at the default three-second delay. Without the flag the original five points are used. Both ranges include a common grid from zero through 6 A. The 14/15 and 28/29 mA pairs straddle predicted half-count and whole-count transitions in the fractional part of the 1035 counts/A model. The high range adds points above 6 A through 60 A. Selected descending points check repeatability. Each level and range must read back as requested. A mismatch stops the run and preserves the traffic log.

Each sample includes `dac_delta_counts`, the cached current DAC code minus 1035 times the setpoint in amperes. The per-range summary reports the signed deviation with greatest magnitude, including zero. This is a comparison with a two-point reference from one instrument. It cannot measure analog accuracy. A DL3031A completed all 76 points and returned to 6 A range at 0 A.

### Detailed sweep analysis

Run `python tools/analyze_cc.py capture.json` offline. The 76 samples covered 43 distinct setpoints. All 26 shared levels matched across ranges and all repeated DAC codes matched. At 6 A the code was 6209, at 6.001 A it was 6211. At 60 A it was 62141, or 41 counts above the 1035 counts/A reference. The largest absolute residual was 41.035 counts at 59.999 A. This is digital curvature, not a measured current error.

The normal CC path at 0x4055FE9C selects among 25 I_set entries when calibration control +0xCEC is zero. It computes u = (I − b[i]) / a[i]. The bypass uses u = I. The call at 0x4055FF24 converts u before storing the low 16 bits at 0x4055FF70. For positive in-range inputs, 0x4056E490 implements truncation of 65535 × (u / 63.37877). The double literal at 0x4056E770 supplies the divisor, 0x4056E4BC loads the high word of 65535.0 and 0x405ADB18 converts to integer. The nominal scale is 1034.02133 counts per unit of u. Direct bypass would give 62041 at 60 A, inconsistent with the observed 62141.

For exact decimal setpoints and independent affine segments followed by truncation, the minimum is five pieces. One feasible partition follows. These endpoints are sampled levels, not recovered calibration thresholds.

| Observed span (A) | Approximate open slope interval (counts/A) |
|---|---|
| 0–0.25 | 1031.8182–1033.3333 |
| 0.5–15 | 1034.8889–1034.9091 |
| 20–35 | 1035.4000–1035.5000 |
| 40–50 | 1036.0000–1036.2000 |
| 55–60 | 1036.6073–1037.0000 |

For code y at level x require y ≤ m x + c < y + 1. Eliminating c gives (Δy − 1)/Δx < m < (Δy + 1)/Δx for each ordered pair with increasing x. The tool intersects these intervals using rational arithmetic. Taking the longest feasible prefix minimizes the number of pieces because removing leading points from any later piece preserves feasibility. The model ignores intermediate floating-point rounding and allows jumps. It cannot determine how many firmware entries are active or uniquely recover their coefficients.

### Adaptive refinement on the 60 A range

First preview the plan offline. Replace capture.json with the completed detailed sweep file. Disconnect the source before running the second command and keep the input and transient function OFF. A failed run can leave a high programmed level. Verify zero before reconnecting.

```sh
python tools/analyze_cc.py capture.json
python tools/sweep_cc.py 192.168.1.50 --refine capture.json
```

The planner uses only 60 A observations and compares the full instrument identity before changing settings. It bisects candidate transition gaps on a 1 mA grid, then fills wide gaps to look for curvature. It adds up to 32 new levels plus zero at both ends and a 60 A repeat. The new JSON keeps earlier samples in prior_samples separately from the current batch. Use the newest completed file for the next iteration. Conflicting codes at a repeated level block further deterministic refinement.

For the original 43 distinct levels, dynamic programming found 74 minimum five-piece partitions. The four cuts span candidate gaps within 0.001–0.5 A, 10–20 A, 30–40 A and 45–55 A respectively. These bounds assume exactly five independent affine pieces and exact truncation. They do not locate the firmware thresholds. The first batch contains 31 new levels plus three checks. The planner adapts between batches. The first refinement completed on a DL3031A. All input and transient checks returned zero. The DAC code at 0 A was 1 at both ends and the 60 A repeat gave 62141. The final readback was 6 A range, 0 A level.

### First refinement results

The 34 new samples brought the combined total to 110 observations, including 74 distinct levels on the 60 A range. The original five-piece model no longer reproduces all the codes. Two independent interval calculations gave six minimum pieces and 254 ways to partition the ordered levels. The greater partition count reflects a different model size.

| Cut | Envelope of candidate gaps (A) |
|---|---|
| 1 | 0.003–0.375 |
| 2 | 1.5–5.945 |
| 3 | 15–22.5 |
| 4 | 30–37.5 |
| 5 | 47.5–52.5 |

Dropping any single distinct level still requires six pieces. As a sensitivity check, widening each truncation bin from [y, y+1) to [y−0.05, y+1.05) allows five pieces. This is a hypothetical model tolerance, not a measured uncertainty. Do not infer six active firmware entries from this count. Using the new completed JSON with `--refine` plans 32 additional levels and three repeats.

### Second refinement and candidate coefficients

Run `python tools/fit_cc.py capture.json` offline with the latest refinement log. The script uses only the 60 A range. It fits earlier samples separately, evaluates previously unseen levels in the last batch, then refits all distinct levels. It never writes coefficients to the instrument.

The second batch completed 35 points. The earlier 74-level fit predicted 24 of 32 unseen codes exactly. Each of the other eight missed by one count. The combined 106 levels require at least seven independent affine pieces under exact truncation, with 2464 possible minimum partitions. The following candidate uses longest feasible prefixes, midpoint slopes and midpoint intercepts within the feasible intervals. It switches at the midpoint of each unsampled gap between pieces.

| Sample span (A) | a | b (mA) |
|---|---:|---:|
| 0–0.075 | 1.001675556 | −0.983855 |
| 0.087–0.312 | 1.002304414 | −1.334653 |
| 0.375–4.75 | 0.999320294 | −1.085495 |
| 5–18.75 | 0.999063888 | −0.052099 |
| 20–33.75 | 0.998636316 | 8.209123 |
| 35–51.25 | 0.998055054 | 27.793865 |
| 52.5–60 | 0.997270123 | 67.125653 |

For y = trunc(m I + c), use K = 65535 / 63.37877, a = K / m and b = −c / m in amperes. The script prints b in amperes. Full precision coefficients reproduced 106/106 training codes. A separate binary32 check rounding the input, coefficients, difference and quotient before double precision scaling also matched all 106 codes. This tests replay only. Neither physical current accuracy nor the actual stored coefficients or thresholds follow from this fit.

### Third refinement and repeat checks

The 35-point run completed with all input and transient checks at zero. The seven-piece fit matched 24 of 32 new codes exactly. The remaining eight differed by one count each. Fitting all 138 distinct 60 A levels requires eight independent pieces under exact truncation, with 402597 minimum partitions. The new candidate reproduces all 138 codes even when rounding inputs, coefficients, subtraction and division to binary32. This does not verify extrapolation.

Omitting any one of 0.175, 13.75, 23.75, 32.5 or 50 A reduces the minimum to seven pieces. This identifies influential observations, without establishing errors. The fit tool now reports this sensitivity and binary32 replay errors. The refinement planner reserves up to eight of the 32 interior slots for such repeats. For this file it schedules five interior repeats, 27 new points and three endpoint checks. Use the latest complete capture with the same input-off precautions. A different code at a repeated level blocks the next deterministic fit.

### Fourth refinement and local sampling

All five interior repeats matched earlier codes (175 mA → 181, 13.75 A → 14230, 23.75 A → 24582, 32.5 A → 33643, 50 A → 51773). The previous candidate predicted 21 of 27 unseen codes exactly. All six misses were one count. The new fit reproduces all 165 distinct 60 A levels including the binary32 check. The minimum remains eight pieces with 207441 possible partitions.

Only removing 175 mA reduces the minimum piece count. This does not identify a firmware threshold. The planner now reserves up to ten interior slots to probe unmeasured neighbors of influential levels at offsets of 1, 2, 5, 10 and 20 mA. For this capture the next batch contains 31 new levels, a 175 mA repeat and three endpoint checks. Disconnect the source and leave the input off before running the sweep.

### Fifth refinement and shared cut intervals

The 35-point batch completed with input and transient checks at zero. The previous model predicted 23 of 31 new codes exactly and missed the other eight by one count each. The new fit replays 196 distinct 60 A levels including binary32 checks. All 1,732,804 minimum nine-piece partitions place the first two cuts in the 56–62 and 177–180 mA gaps. These are conditional model results. The 155–195 mA samples alone admit one affine piece. In particular, 173 through 177 mA produced consecutive codes 179 through 183.

The planner now fills narrow gaps shared by every minimum partition before adding general midpoints. The next batch includes 57–61, 178 and 179 mA and repeats 29.375, 31.875 and 34.375 A. Removing any one of those three high-current levels reduces the minimum to eight pieces. The run still programs up to 60 A with the source disconnected and input OFF.

### Sixth refinement and low-current transitions

All 35 points completed with input and transient checks at zero. The earlier candidate matched 22 of 29 unseen levels exactly. Seven missed by one count. The updated candidate reproduced all 225 distinct 60 A levels including binary32 replay. No single level removal reduced the minimum below nine pieces. Of the 360720 minimum partitions, all split between 57 and 58 mA and between 177 and 178 mA.

| Setpoint (mA) | Cached current DAC code |
|---|---|
| 56, 57, 58, 59, 60, 61, 62 | 58, 59, 61, 62, 63, 64, 65 |
| 175, 176, 177, 178, 179, 180 | 181, 182, 183, 185, 186, 187 |

These intervals exhaust the 1 mA sampling grid locally. A two-count step can also result from quantization. The split locations depend on restricting the model to nine independent affine pieces. They do not identify physical gain changes or exact stored thresholds.

A targeted scan of the decompressed v1.05 image found no literal 0.06 in little-endian binary32 or binary64 and no 0.001 followed by 0.003 within 128 bytes in either format. Nearby uint16 values 60 and 180 did not form an ascending 25-entry table starting at 60. Other encodings and externally supplied calibration points remain possible. The [calibration path](CALIBRATION.md) initializes thresholds to zero and the direct store path writes Y as a threshold. A fixed 0.1% and 0.3% full-scale table remains unsubstantiated.

### Seventh refinement and sensitivity to rounding

The 35-point run added 32 new levels on the 60 A range. All input and transient checks returned zero. Endpoint codes were 1, 62141 and 1. The previous fit matched 21 of 32 unseen levels. Each of the 11 misses was one count low, including six consecutive new levels from 14.843 to 16.718 A.

The new fit replayed all 257 levels including binary32 checks. The exact truncation model required 11 pieces with 401667840 minimum partitions. All retained the 57–58 and 177–178 mA gaps from the prior data. This batch added no new nonzero points below 12 A.

The offline fit tool now widens each allowed code interval to [y−e, y+1+e) for a sensitivity check. With e = 0.0001, 0.01 or 0.05 counts, ten pieces suffice. At 0.1 counts eight suffice. These are hypothetical margins. The count of 11 is sensitive to the arithmetic model and cannot establish how many calibration entries the instrument uses. Binary32 replay checks a specific fitted candidate and does not test every lower-piece model.

## Input-off voltage DAC experiment

Disconnect the source from the DL3031A. Start in CC at 0 A with input and transient OFF. Avoid concurrent controllers. Run from the repository root.

```sh
python tools/sweep_cv.py 192.168.1.50
```

The script changes operating mode, voltage range and level. It never requests input ON or writes calibration. It waits three seconds after writes by default. It selects CV and checks ten common levels (0, 0.01, 0.1, 0.5, 1, 2, 5, 10, 14 and 15 V) on both ranges, then adds 20, 30, 50, 75, 100, 125 and 150 V on the high range. These are load settings. No external voltage is required. The timestamped cv_*.json records both code pairs and SCPI traffic. On success the script restores the initial CV range, leaves CV at zero and returns to CC at 0 A. On failure it stops sending commands. Verify mode, range, level and input before reconnecting. The standard 27-point voltage run completed on a DL3031A.

### Conversion arithmetic in v1.05

The 15 V branch selects V_set_15 at 0x405602A0 and multiplies the resulting value by 10.0f (0x41200000) at 0x40560308. The 150 V branch selects V_set_150 at 0x405603C4 when correction is enabled. Separate coefficient tables mean that the ratio of codes at equal programmed voltages need not be exactly ten.

The voltage path clamps negative values to zero before conversion. At 0x4056E4DC the helper converts to double, divides by 155.523397 (literal at 0x4056E800), multiplies by 65535, truncates to integer and keeps the low 16 bits. The store at 0x40560454 updates the voltage code. Nominal slopes before calibration are about 4213.835 and 421.384 counts/V for low and high ranges respectively.

The CC binary32 replay in fit_cc.py now divides the corrected value by 63.37877 in binary64 before multiplying by 65535, matching the order at 0x4056E4AC and 0x4056E4C0. All 257 fitted codes still match. This is a numerical model, not bit-level emulation of the ARM runtime.

### First CV hardware results

The 27-point run returned to CC at 0 A with the input off. Current DAC stayed at 1. Voltage ADC codes spanned 99381–99384. The cached voltage DAC changed with the programmed voltage.

| Range | Zero code | Full-scale code | Endpoint counts/V | Largest signed residual from endpoint line |
|---|---:|---:|---:|---|
| 15 V | 122 | 59419 | 3953.1333 | +1.333 counts at 5 V |
| 150 V | 72 | 60286 | 401.4267 | +3.667 counts at 50 V |

The endpoint slope ratio is 9.84771. Different offsets and slopes are consistent with separate calibration paths. The nominal factor of ten applies inside the converter after correction. These digital residuals cannot establish physical voltage accuracy. Under independent affine segments and exact truncation the sparse observations require at least two and five pieces respectively.

Run `python tools/analyze_cv.py capture.json` offline. For a denser experiment disconnect the source, start at CC 0 A with input and transient OFF, then run `python tools/sweep_cv.py 192.168.1.50 --detailed`. The optional profile includes 31 matched fractions on both ranges, the original levels, additional low voltages and descending repeats at half scale, 1 V and zero. It records 41 and 45 samples respectively. The detailed profile completed on the DL3031A.

### CV detailed results and independent validation

All 27 original levels and all six descending checks repeated exactly. The instrument returned to CC at 0 A. Each range was fitted independently with the longest feasible prefix method and the appropriate nominal voltage scale. The initial fit predicted 15 of 28 new low-range codes exactly (maximum error two counts) and 13 of 25 new high-range codes (maximum error three counts). The updated fits use five and six independent pieces respectively. Binary32 replay matched all 38 and 42 training levels. These candidate coefficients are not a calibration backup.

Disconnect the source and start at CC 0 A with input and transient OFF. The optional validation profile tests the detailed fit at intermediate levels. The high range uses only midpoints on a 10 mV grid. There are 70 new levels and six endpoint checks. The validation run completed on a DL3031A. Verify mode and settings before reconnecting.

```sh
python tools/sweep_cv.py 192.168.1.50 --validate
python tools/analyze_cv.py validation.json --reference detailed.json
```

Replace the filenames with the actual logs. The reference is fitted separately to score unseen levels. Candidate coefficients printed afterwards use the first file alone. The simulator rounds coefficients, inputs, subtraction, division and range scaling to binary32 before double precision conversion. The results describe cached codes only.

### CV validation results

All 76 samples completed with the input and transient checks at zero. The detailed fit predicted 31/37 unseen low-range levels and 25/33 unseen high-range levels exactly. Every miss was one count. All endpoint checks agreed. The analyzer now also reports a separate combined fit. Each range has 75 distinct levels requiring at least six independent pieces in the exact truncation model. Both combined fits reproduced every training code with simulated binary32 arithmetic. This is distinct from the independent prediction test.

## Read-only ADC baseline

With input OFF and no source connected, run:

```sh
python tools/read_adc.py 192.168.1.50
```

The logger runs 30 cycles separated by one second. It checks the input state before and after each cycle and brackets the current and voltage DC fetches with two ADC code queries. Each pair is current first and voltage second. Matching codes do not guarantee synchronization. An open input is not a calibrated zero. The optional --reference-v argument records a separately measured voltage as metadata only. No configuration or calibration commands are sent. A timestamped adc_*.json file retains traffic and completed samples even on interruption. The first 30-cycle DL3031A run completed with all 60 input checks reporting OFF.

### ADC baseline results

Run `python tools/analyze_adc.py baseline.json` with one or more actual log paths. The summary uses one initial code per cycle to avoid counting unchanged pairs twice.

| Channel | Initial code range | Mean | Sample SD | Changed across fetches |
|---|---|---:|---:|---:|
| Current | 130046–130080 | 130063.867 | 9.424 | 5/30 |
| Voltage | 99387–99390 | 99388.333 | 0.758 | 3/30 |

Both DC fetches returned 0.000000 throughout. The post-calibration voltage comparison at 0x405CA860 and current comparisons at 0x405CA8F4 and 0x405CA984 clamp negative results to zero. This could explain zero readings despite changing codes. The log does not establish which branches ran. The codes are pre-scaling integer quotients. Neither volts per count nor the ADC update rate can be determined from this capture. The next useful observation is a stable nonzero voltage with an independent terminal voltage measurement recorded via --reference-v. Keep the load OFF.

## Automated input-off voltage comparison

Use DP832A CH1 only, wired directly to the DL3031A input. Connect HP3457A voltage HI and LO directly across the load terminals with correct polarity. Select the matching meter terminals. Start with CH1 OFF, tracking and automatic output programs disabled, local sensing, and load OFF. Disconnect unrelated equipment. Do not operate other controllers during the run.

```sh
python -m pip install pyserial
python tools/bench_adc.py
python tools/bench_adc.py --run
```

The first invocation configures the Prologix and meter and checks identities, output status and initial voltage. It does not enable CH1. Defaults are COM3, GPIB 22, DP832A 192.168.1.46 and DL3031A 192.168.1.186. Override with --port, --addr, --dp and --dl. Both LAN sessions default to raw TCP port 5555. For a VXI-11 supply use python -m pip install python-vxi11 and add --vxi11 to each command.

Only --run enables CH1. The default sequence is 0, 0.05, 0.1, 0.2, 0.5, 1, 2, 5 and 10 V. Use --max-v 5 for a shorter run or --max-v 30 to extend through 12, 14, 15, 16, 20, 25 and 30 V. The current limit is 50 mA. Defaults are --delay 3 seconds and --count 5 readings per point. The meter is configured for DCV 30 and 10 PLC with single triggers. The script leaves the meter in hold and the adapter in manual read mode. Check the meter terminal selection and start with a zero reading.

The timestamped bench JSON contains HP readings, DL readings, bracketing codes, differences and per-level statistics. Measurements are sequential. The sign is DL minus HP. The load receives queries only. On exit from an active run the script requests CH1 OFF, verifies it and writes 0 V. A network or power failure can prevent cleanup. Verify CH1 OFF manually after any fault. Simulated tests only.

### Diagnosing an empty serial reply

Run `python tools/bench_adc.py --list-ports` to list ports without opening them. Use `python tools/bench_adc.py --adapter-only` to check the controller version and selected address without LAN sessions or instrument queries. This configures the adapter but cannot confirm the meter address. Use --port COMx if needed. The normal no-argument check also tests the meter and both LAN instruments. Keep CH1 and the load off.

The program allows two seconds for startup and retries an empty ++ver once. The serial_reads log records each response and labels adapter identification, controller address, meter identity, error query and single-trigger reads separately. An empty ++ver response occurs before the GPIB address is used. An empty ID? after a successful adapter check warrants checking the meter address, cable and meter power.

### Isolating the meter connection

Run `python tools/bench_adc.py --meter-only` to poll the selected GPIB address and request ID? without opening either LAN connection. The adapter address is a controller setting. It does not identify a connected device. Serial polling reads a status byte and may acknowledge a service request. A Prologix 6.95 at address 22 returned serial poll byte 88. Explicit reading with LF timed out, then automatic reading with CR LF returned HP3457A. These two settings changed together. The default now uses CR LF and enables automatic reading only for commands expecting a reply. Use --manual-read for the older LF and explicit read method. The --meter-only test can retry a manual timeout in automatic mode. Run the normal connection check without --run to verify ERR? and TRIG SGL before enabling the source.

### Supply setup check

The meter returned a valid DC reading, but the first sweep timed out before recording any samples. The original command was obscured by a cleanup error. With CH1 and load OFF, run `python tools/bench_adc.py --check-ch1`. This writes 0 V and 50 mA via :APPL CH1,0,0.05 and checks :APPL? CH1 and output state without enabling CH1. The program now records supply commands and replies and preserves primary and cleanup errors separately. Verify output state manually on any failure. The APPL path completed a physical 0–10 V sweep and verified CH1 OFF.

### First voltage ADC comparison

Run `python tools/analyze_bench.py bench_log.json` for an offline fit. The first 45 samples cover nine programmed levels, five readings each. The voltage code matched before and after each pair of DC fetches. Identical brackets cannot prove simultaneous sampling.

With q the cached voltage quotient, equal-weight regression on level means gave:

- HP voltage ≈ 14.83279040 µV × (q − 99387.9905). Peak residual 28.9 µV. Refitting while excluding each level in turn gave a peak prediction error of 60.8 µV.
- DL voltage ≈ 14.82892260 µV × (q − 99402.5789). Peak residual 0.138 µV on means and 0.710 µV on individual readings.
- DL minus HP ≈ −216.33 µV − 260.76 ppm × HP voltage. At the 10 V setting the measured difference was −2.8126 mV.

At the 0 V setting the HP reported 6.728 mV and the DL reported 6.528 mV. This was not a physical zero. The HP fit extrapolates to within 0.35 count of the earlier open-input mean. Neither that agreement nor the fit residual establishes absolute accuracy. The HP calibration status is unknown. Restrict this model to the observed region and inspect residuals for range changes before extrapolating.

### Extended voltage ADC run and transition search

All 80 samples completed and CH1 OFF was verified. A single line fitted to the 16 level means predicts HP voltage from the cached quotient with a peak residual of 38.1 µV and a leave-one-level-out peak of 43.3 µV. Its slope is 14.83278748 µV/count. The quotient shows no large gain step near 15 V.

Run `python tools/analyze_bench.py extended.json --baseline initial.json` with the new and original 0–10 V files. The comparison uses the baseline DL voltage versus code fit and excludes changing voltage pairs. Mean DL minus baseline predictions at 14, 15, 16, 20, 25 and 30 V were −0.740, −0.500, +0.189, +182.917, −471.150 and −664.874 µV respectively. Four pairs qualified at 30 V and five at each other level. This suggests a change in the digital correction above 16 V. The measurements cannot establish the exact transition or recover the hidden range bit.

With the same voltage bench wiring, load OFF, tracking disabled and CH1 initially OFF, run `python tools/bench_adc.py --run --max-v 30 --transition`. This energizes CH1 with the existing 50 mA limit. It steps through 0, 5, 10 and 12 V, then 14–30 V at 0.5 V intervals and returns through 25, 20, 16 and 14 V. The comparison output keeps these visits separate. Check CH1 OFF after faults. The transition profile completed 205 readings with CH1 verified OFF at shutdown.

### Voltage ADC branches

The 0.5 V sweep yielded 202 matching voltage code pairs. Three empirical lines reproduce the reported DL voltage within 2.06 µV. The earlier 30 V sweep is consistent with the lines within 1.4 µV for its 79 matching pairs. These differences measure digital reconstruction, not voltage accuracy against the meter.

| Programmed span | Slope (µV/count) | Intercept (V) | Matching pairs |
|---|---:|---:|---:|
| 0–19.5 V | 14.82892253 | −1.4740333774 | 90 |
| 20–23.5 V | 14.82706201 | −1.4711564845 | 45 |
| 24–30 V | 14.82834855 | −1.4734798832 | 67 |

For the same input-off voltage bench, with CH1 initially OFF, tracking disabled and meter across the load, run the following. This energizes CH1 up to 24.1 V with the existing 50 mA limit. The 30 V argument authorizes the profile ceiling. Verify CH1 OFF manually after errors.

```sh
python tools/bench_adc.py --run --max-v 30 --boundaries
python tools/fit_voltage_adc.py transition.json boundaries.json
```

Use the 0.5 V sweep as the first file and the new log as the second. The simulated profile samples 19.5–20 and 23.5–24 V every 50 mV in both directions. The classifier accepts a branch only when exactly one prediction agrees within 5 µV. Zero means no unique match. This heuristic is based on observed replay residuals. Use HP voltage and code to locate changes, since the programmed value differs from terminal voltage.

### Bidirectional 50 mV results

CH1 shutdown was verified after 235 samples. The 234 unchanged voltage code pairs each matched exactly one of the three earlier lines within 5 µV. Peak nearest-line residual was 2.124 µV. One rising sample at 19.9 V changed code during the fetches and was excluded.

| Branches | Programmed interval, both directions | Last lower code | First upper code |
|---|---|---:|---:|
| 1/2 | 19.95–20.00 V | 1444635 | 1447960 |
| 2/3 | 23.80–23.85 V | 1704115 | 1707486 |

The code bounds pool both directions under a common-threshold hypothesis. Smaller hysteresis remains possible. The observed slopes near 14.83 µV/count agree with nominal V0 (14.83464) much more closely than V1 (1.34861). This suggests correction segments on a single scale. The debug quotient does not expose bit 31.

With the same bench setup, tracking disabled, CH1 and load initially OFF, run `python tools/bench_adc.py --run --max-v 30 --fine`. This enables CH1 at a 50 mA limit and uses 5 mV steps in both windows, turning around at 23.9 V. Keep the source disconnected from unrelated equipment and check CH1 OFF manually after faults. The fine profile completed on the DL3031A. Use the original 0.5 V transition capture as the first argument to fit_voltage_adc.py and the fine run as the second.

### Fine sweep and conditional V0 thresholds

CH1 OFF was verified after 235 samples. Four changed voltage codes across the fetches. The other 231 matched the three earlier lines within 2.23 µV. Both directions changed branches in the same programmed intervals. Assuming a shared threshold and the V0 scale, x = float32(q × (248.884 / 16777215)). For adjacent pieces the lower region ends before t and the upper begins at t.

| Programmed interval (V) | Rising code bounds | Falling code bounds | Pooled internal threshold interval |
|---|---|---|---|
| 19.970–19.975 | 1445958–1446296 | 1445949–1446292 | (21.450271606, 21.455224991] |
| 23.825–23.830 | 1705780–1706115 | 1705781–1706129 | (25.304653168, 25.309606552] |

Internal values are before the affine correction. They are not terminal voltages. The V0 threshold array starts at CalData +0x964 but the indices and stored values are unknown. The classifier also converts the three slopes into conditional V0 gains. The hidden range flag and possible finer hysteresis remain unresolved.

For the same bench with tracking disabled, CH1 and load OFF, use `python tools/bench_adc.py --run --max-v 30 --millivolt`. This enables CH1 with a 50 mA limit and tests 19.969–19.976 and 23.824–23.831 V in both directions. Peak 23.84 V. The simulated profile relies on 1 mV programming resolution. Check CH1 OFF manually on failure.

### Millivolt sweep and fixed-level checks

The 1 mV run completed 175 samples with CH1 OFF verified. Of these, 169 had matching voltage codes across the fetches. The maximum nearest-line residual was 2.014 µV. During the descending 19.972 V visit both branches were observed at a single setpoint. Code 1446090 gave 19.969923 V and 1446092 gave 19.970139 V. The corresponding sequential HP readings differed by 10 µV. This does not establish hysteresis.

| Transition | Possible first upper code | Conditional V0 threshold | Fitted correction change at midpoint |
|---|---|---|---|
| 1/2 | 1446091 or 1446092 | (21.452228546, 21.452259064] | +186.41 µV |
| 2/3 | 1705786 through 1705840 | (25.304712296, 25.305528641] | −128.79 µV |

These bounds assume monotonic branch selection with a shared threshold in both directions. The correction changes compare two fitted lines at the same code, not two independent measurements of a terminal voltage step.

With the same input-off bench, tracking disabled and CH1 initially OFF, use `python tools/bench_adc.py --run --max-v 30 --dwell --count 40`. This enables CH1 with a 50 mA limit and visits 19.972, 23.825, 23.826 and 19.972 V. Repeats may capture the missing 1446091 code. The second gap may exceed the natural variation. Verify CH1 OFF manually after faults. The dwell run completed 160 readings and verified CH1 OFF. Combine evidence with `python tools/fit_voltage_adc.py transition.json millivolt.json dwell.json` using actual filenames.

### Fixed-level results and binary32 ambiguity

159 of 160 samples had matching voltage code pairs. During the first 19.972 V visit all 40 were in branch 1. During the second visit 17 were in branch 1 and 23 in branch 2. Code 1446091 yielded 19.969938 V three times and code 1446092 yielded 19.970139 V twice. The observed 201 µV difference includes the ordinary one-code increment and the fitted correction change of about 186.4 µV. It is not a measured step in terminal voltage.

Under deterministic monotonic selection the first branch-2 code is 1446092. Under V0 scaling, eight binary32 threshold encodings (0x41AB9E33 through 0x41AB9E3A inclusive) satisfy x(1446091) < t ≤ x(1446092). All give the same decision for integer codes. More measurements of this quotient alone cannot distinguish them. These are bit patterns, not memory addresses.

Pooling the millivolt and dwell logs leaves 44 candidates for the first branch-3 code, 1705786 through 1705829. The corresponding 342 V0 threshold encodings span 0x41CA700E through 0x41CA7163. The offline classifier now reports both counts.

## Series current bench (DL3031A, DP832A and HP3457A)

Turn CH1 and load OFF before rewiring. Remove the parallel voltmeter connection. Use the fused HP3457A current input and LO with the matching terminal selection. Wire CH1 positive to meter I, meter LO to load positive, and load negative to CH1 negative. No other supply or parallel connection. Never connect the current input across a voltage source. Do not run the voltage bench script with this wiring.

Start in ordinary CC at 0 A, load OFF, short and transient OFF, CH1 OFF with tracking and output programs disabled. Use the same pyserial installation and bench addresses as the voltage experiment.

```sh
python tools/bench_current.py
python tools/bench_current.py --run --max-ma 10
python tools/bench_current.py --run
```

The first command configures the meter for DCI 0.3 and 10 PLC, checks the three identities and reads the initial current. It cannot verify wiring or fuse continuity. Inspect wiring before the second command. Both --run commands energize CH1 at 5 V with a 150 mA limit and enable the load after checking its terminal voltage and idle current. The 10 mA option limits the requested load current only. Review the short run before proceeding to 100 mA.

The full run uses 14 levels from 0 to 100 mA and five readings each. The timestamped current JSON records the external series current, load current, terminal voltage, ADC brackets, DAC codes and traffic. Current values are in amperes. The reference includes any input leakage. The script attempts to turn both devices off independently and clear both setpoints, leaving the 6 A range selected. Verify both OFF manually after any fault. The instrument sequence has only been simulated.
