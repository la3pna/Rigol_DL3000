"""Read cached DL3000 ADC codes and DC measurements with input OFF."""
import argparse
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import socket
import time

import read_cal_lan as lan

STATE = ':SOUR:INP:STAT?'
CURRENT = ':FETC:CURR:DC?'
VOLTAGE = ':FETC:VOLT:DC?'


def capture(host, port, count, interval, path, reference=None):
    report = dict(complete=False, reference_V=reference, samples=[], traffic=[])
    with path.open('x', encoding='utf8') as out:
        try:
            with socket.create_connection((host, port), 5) as sock, sock.makefile('rb') as stream:
                def query(cmd):
                    event = dict(utc=datetime.now(timezone.utc).isoformat(), query=cmd)
                    report['traffic'].append(event)
                    sock.sendall((cmd+'\r\n').encode('ascii'))
                    line = stream.readline(4097)
                    if len(line) > 4096 or not line.endswith(b'\n'):
                        raise ValueError(f'Missing or invalid reply to {cmd}')
                    reply = event['reply'] = line.decode('ascii').strip()
                    if cmd == STATE:
                        if reply.upper() not in ('0', 'OFF'):
                            raise ValueError('Input must be OFF')
                        return
                    return lan.parse(cmd, reply)

                report['identity'] = query(lan.ID)
                for i in range(count):
                    if i:
                        time.sleep(interval)
                    query(STATE)
                    start = datetime.now(timezone.utc).isoformat()
                    before = query(lan.CODES[0])
                    current = query(CURRENT)
                    voltage = query(VOLTAGE)
                    after = query(lan.CODES[0])
                    query(STATE)
                    sample = dict(utc=start, before_CV=before, current_A=current,
                                  voltage_V=voltage, after_CV=after,
                                  same_C=before[0] == after[0], same_V=before[1] == after[1])
                    report['samples'].append(sample)
                    print(i+1, before, current, 'A', voltage, 'V', after, flush=True)
                report['complete'] = True
        finally:
            json.dump(report, out, indent=2, allow_nan=False)
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('host')
    parser.add_argument('--port', type=int, default=5555)
    parser.add_argument('--count', type=int, default=30)
    parser.add_argument('--interval', type=float, default=1)
    parser.add_argument('--reference-v', type=float, help='Optional external meter reading, volts')
    args = parser.parse_args()
    if not 1 <= args.count <= 3600 or not 0.1 <= args.interval <= 300:
        parser.error('Use 1..3600 samples and 0.1..300 seconds')
    if args.reference_v is not None and not math.isfinite(args.reference_v):
        parser.error('Expected a finite voltage')
    path = Path(datetime.now(timezone.utc).strftime('adc_%Y%m%dT%H%M%S%fZ.json'))
    print('Log:', path)
    try:
        capture(args.host, args.port, args.count, args.interval, path, args.reference_v)
    except (OSError, ValueError, KeyboardInterrupt) as exc:
        raise SystemExit(f'Stopped: {exc or "Interrupted"}')
