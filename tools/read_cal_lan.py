"""Read a partial DL3000 calibration snapshot via raw SCPI over TCP."""
import argparse
import re
import json
import math
from datetime import datetime, timezone
from pathlib import Path
import socket
import time
import sys

from dl3000_read import calibration

ID = '*IDN?'
CALADC = tuple(f':DEB:CALADC:DATA? CH{i}' for i in (1, 2, 3))
NAND_STATE = ':DEB:SELF:NAND?'
CODES = (':DEB:ADC:COD? BOTH', ':DEB:DAC:COD? BOTH')
PAIR = ':CAL:BIAS:CCOF?'
SINGLE = ':CAL:OFFS?'
DIAG = ':CAL:DATA:GET?'
OPERATING = ':SOUR:CURR:RANG?'
RANGES = (':CAL:ADC:RANG? C', ':CAL:ADC:RANG? V')
TEMP = ':DEB:TEMP?'
FLAGS = tuple(f':CAL:VAL? {mode},{unit}' for mode in ('CC','CV') for unit in ('DAC','ADC'))
POINTS = tuple(f':CAL:{unit}? {mode},{axis},{i}'
               for unit, modes in [('ADC', ('CC','CV')), ('DAC', ('CC','CV','CR'))]
               for mode in modes for axis in 'XY' for i in (0,1))


def parse(query, reply):
    if query == ID:
        fields = reply.upper().split(',')
        if (len(fields) < 4 or 'RIGOL' not in fields[0] or
                fields[1].strip() not in ('DL3021','DL3021A','DL3031','DL3031A')):
            raise ValueError('Unexpected instrument identity')
        return reply
    if query == NAND_STATE:
        value = int(reply)
        if not 0 <= value <= 255:
            raise ValueError('Expected a NAND status byte')
        return value
    if query == OPERATING:
        value = int(reply)
        if not 0 < value <= 255:
            raise ValueError('Unexpected operating range')
        return value
    if query in RANGES:
        if reply.upper() not in ('LOW', 'HIGH'):
            raise ValueError('Expected LOW or HIGH for calibration ADC range')
        return reply.upper()
    if query in FLAGS:
        if reply not in ('0','1'):
            raise ValueError('Expected a binary session flag')
        return int(reply)
    fields = reply.split(',')
    if query in CODES:
        if len(fields) != 2 or any(not re.fullmatch(r'-?[0-9]+', x.strip()) for x in fields):
            raise ValueError('Expected current and voltage integer codes')
        codes = [int(x) for x in fields]
        if any(not -2**31 <= x < 2**31 for x in codes):
            raise ValueError('Code outside signed 32-bit range')
        return codes
    count = {PAIR: 2, DIAG: 12, TEMP: 2}.get(query, 2 if query in CALADC else 1)
    if len(fields) != count:
        raise ValueError('Unexpected field count')
    if query in (PAIR, SINGLE):
        result = [int(x) for x in fields]
        if any(not 0 <= x <= 65535 for x in result):
            raise ValueError('Offset outside uint16 range')
    else:
        result = [float(x) for x in fields]
        if not all(map(math.isfinite, result)):
            raise ValueError('Nonfinite response')
    return result if count > 1 else result[0]


def capture(host, port, timeout, output, points=False, diagnostics=False, local=None, flags=False, thermal=0, interval=2.0, ranges=False, operating_range=False, codes=False, service=False):
    expect = list(calibration(local.read_bytes())['tail_u16']) if local else None
    commands = [ID, PAIR, SINGLE]
    if points:
        commands.extend(POINTS)
    if diagnostics:
        commands.append(DIAG)
    if flags:
        commands.extend(FLAGS)
    if ranges:
        commands.extend(RANGES)
    if operating_range:
        commands.append(OPERATING)
    if codes:
        commands.extend(CODES)
    if service:
        commands.extend((NAND_STATE, *CALADC))
    if thermal:
        commands.extend([DIAG, TEMP] * thermal)
    report = dict(utc=datetime.now(timezone.utc).isoformat(), host=host, port=port,
                  full_backup=False, complete=False, replies={}, values={})
    if thermal:
        report['temperature_samples'] = []
    values = report['values']
    with output.open('x', encoding='utf8') as f:
        try:
            with socket.create_connection((host, port), timeout) as sock, sock.makefile('rb') as stream:
                for index, query in enumerate(commands):
                    sampling = index >= len(commands) - 2*thermal
                    if sampling and query == DIAG and report['temperature_samples']:
                        time.sleep(interval)
                    report['pending'] = query
                    sock.sendall((query+'\r\n').encode('ascii'))
                    raw = stream.readline(4097)
                    if len(raw) > 4096 or not raw.endswith(b'\n'):
                        raise ValueError('Oversized, missing or incomplete reply')
                    reply = raw.decode('ascii').strip()
                    report['replies'][query] = reply
                    values[query] = parse(query, reply)
                    if sampling and query == TEMP:
                        sample = dict(utc=datetime.now(timezone.utc).isoformat(),
                                      diagnostic_C=values[DIAG][6:8], runtime_C=values[TEMP])
                        report['temperature_samples'].append(sample)
                        print(sample['utc'], 'Diagnostic C', sample['diagnostic_C'],
                              'Runtime C', sample['runtime_C'])
                    if query == PAIR and expect is not None:
                        report['local_tail_matches'] = values[PAIR] == expect
                    if query == SINGLE and values[SINGLE] != values[PAIR][0]:
                        raise ValueError('Offset readings disagree')
            if ranges:
                current, voltage = (int(values[q] == 'LOW') for q in RANGES)
                report['adc_range_bytes'] = {'0xCEA': current, '0xCEB': voltage}
                report['inferred_range_code'] = (current << 1) | voltage
            del report['pending']
            report['complete'] = True
        except (ValueError, OSError) as exc:
            report['error'] = str(exc)
            raise
        finally:
            json.dump(report, f, indent=2, allow_nan=False)
            f.write('\n')
    return report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('host')
    p.add_argument('--port', type=int, default=5555)
    p.add_argument('--timeout', type=float, default=4)
    p.add_argument('--points', action='store_true', help='Include 20 working values')
    p.add_argument('--diagnostics', action='store_true', help='Include cached diagnostic fields')
    p.add_argument('--flags', action='store_true', help='Read four calibration session flags')
    p.add_argument('--compare', type=Path, help='Compare two words with a local CRC-checked CalData file')
    p.add_argument('-o','--output', type=Path, default=Path(datetime.now(timezone.utc).strftime('dl3000_%Y%m%dT%H%M%S%fZ.json')))
    p.add_argument('--thermal', type=int, default=0, metavar='N',
                   help='Read N pairs of diagnostic and runtime temperatures (1..600)')
    p.add_argument('--interval', type=float, default=2, help='Seconds between pairs (default 2)')
    p.add_argument('--ranges', action='store_true', help='Read calibration ADC range fields for C and V')
    p.add_argument('--service', action='store_true', help='Read NAND status and three diagnostic pairs')
    p.add_argument('--codes', action='store_true', help='Read cached ADC and DAC codes (current, voltage)')
    p.add_argument('--operating-range', action='store_true', help='Read ordinary current range in amperes')
    a = p.parse_args()
    if not 0 <= a.thermal <= 600 or not 0.1 <= a.interval <= 300:
        p.error('Invalid sample count or interval')
    if not 1 <= a.port <= 65535 or not 0 < a.timeout <= 300:
        p.error('Invalid port or timeout')
    try:
        r = capture(a.host,a.port,a.timeout,a.output,a.points,a.diagnostics,a.compare,a.flags,a.thermal,a.interval,a.ranges,a.operating_range,a.codes,a.service)
    except (ValueError,OSError) as e:
        sys.exit(f'Capture failed: {e}. Output path: {a.output}')
    print('Partial calibration snapshot:', a.output)
    print('Offsets 0xCFE and 0xD00:', *r['values'][PAIR])
    if a.service:
        for query in (NAND_STATE, *CALADC):
            print(query, r['values'][query])
    if a.codes:
        for label, query in zip(('ADC', 'DAC'), CODES):
            print(label, 'codes (C, V):', *r['values'][query])
    if a.operating_range:
        print('Operating current range (A):', r['values'][OPERATING])
    if a.ranges:
        print('Calibration ADC ranges (C, V):', *(r['values'][q] for q in RANGES))
    if a.compare:
        print('Both words match local file:', r['local_tail_matches'])
        if not r['local_tail_matches']:
            sys.exit(2)


if __name__ == '__main__':
    main()
