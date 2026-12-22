"""Offline DL3000 v1.05 calibration preservation. Never communicates with hardware."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import mmap
from pathlib import Path
import struct
from zipfile import ZipFile, BadZipFile

from dl3000_read import calibration

NAMES = ('CalData.txt', 'CalDataBack.txt')
SIZE = 0xd04


def inspect(raw):
    info = {'bytes': len(raw), 'sha256': hashlib.sha256(raw).hexdigest()}
    try:
        fields = calibration(raw)
    except ValueError as error:
        return dict(info, valid=False, error=str(error))
    return dict(info, valid=True, offsets=list(fields['tail_u16']),
                date_raw=raw[0xcee:0xcfe].hex(), control=fields['control'])


def backup(folder, archive, serial):
    files = {n: (folder/n).read_bytes() for n in NAMES if (folder/n).is_file()}
    if not files:
        raise ValueError('No original calibration files found')
    manifest = dict(serial=serial, utc=datetime.now(timezone.utc).isoformat(),
                    files={n: inspect(v) for n, v in files.items()},
                    missing=[n for n in NAMES if n not in files],
                    identical=files[NAMES[0]] == files[NAMES[1]] if len(files)==2 else None)
    with ZipFile(archive, 'x') as z:
        for name, raw in files.items():
            z.writestr(name, raw)
        z.writestr('manifest.json', json.dumps(manifest, indent=2))
    return verify(archive, serial)[0]


def verify(archive, serial):
    with ZipFile(archive) as z:
        manifest = json.loads(z.read('manifest.json'))
        if not serial.strip() or manifest['serial'] != serial:
            raise ValueError('Serial label mismatch')
        names = manifest['files']
        if not names or not set(names) <= set(NAMES) or sorted(z.namelist()) != sorted([*names, 'manifest.json']):
            raise ValueError('Unexpected archive entries')
        files = {n: z.read(n) for n in names}
        if any(inspect(raw) != names[n] for n, raw in files.items()):
            raise ValueError('Record does not match manifest')
        return manifest, files


def stage(archive, folder, serial):
    manifest, files = verify(archive, serial)
    if not all(inspect(v)['valid'] for v in files.values()):
        raise ValueError('Invalid record in archive. Preserve originals for inspection.')
    folder.mkdir(exist_ok=False)
    for name, raw in files.items():
        with (folder/name).open('xb') as out:
            out.write(raw)
        if (folder/name).read_bytes() != raw:
            raise ValueError('Readback mismatch')
    return manifest


def find(image, offsets, folder):
    """Search a logical image for contiguous records matching two known words."""
    needle = struct.pack('<HH', *offsets)
    results = []
    with image.open('rb') as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as buf:
        pos = buf.find(needle, 0xcfe)
        while pos >= 0:
            start = pos-0xcfe
            raw = buf[start:start+SIZE]
            if len(raw) == SIZE and inspect(raw)['valid']:
                if not results:
                    folder.mkdir(exist_ok=False)
                with (folder/f'candidate_{start:08X}.bin').open('xb') as out:
                    out.write(raw)
                results.append(dict(offset=hex(start), **inspect(raw)))
            pos = buf.find(needle, pos+1)
    return results


def readback(archive, folder, serial):
    """Compare independent device file copies with the preserved originals."""
    _, originals = verify(archive, serial)
    result = {}
    for name in NAMES:
        path = folder/name
        actual = path.read_bytes() if path.is_file() else None
        entry = inspect(actual) if actual is not None else {'valid': False}
        entry['present'] = actual is not None
        entry['archived'] = name in originals
        entry['exact'] = actual is not None and actual == originals.get(name)
        if actual is not None and name in originals:
            original = originals[name]
            entry['different_bytes'] = sum(a != b for a,b in zip(actual, original)) + abs(len(actual)-len(original))
        result[name] = entry
    return dict(files=result, both_verified=all(e['valid'] and e['exact'] for e in result.values()))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest='cmd', required=True)
    for name in ('backup','verify','stage','readback'):
        q = sub.add_parser(name)
        q.add_argument('archive', type=Path)
        if name != 'verify':
            q.add_argument('folder', type=Path)
        q.add_argument('--serial', required=True)
    q = sub.add_parser('find')
    q.add_argument('image', type=Path)
    q.add_argument('folder', type=Path)
    q.add_argument('--offsets', type=int, nargs=2, required=True)
    args = p.parse_args()
    try:
        if args.cmd == 'find':
            result = find(args.image, args.offsets, args.folder)
        elif args.cmd == 'readback':
            result = readback(args.archive, args.folder, args.serial)
            print(json.dumps(result, indent=2))
            return 0 if result['both_verified'] else 2
        elif args.cmd == 'verify':
            result = verify(args.archive, args.serial)[0]
        elif args.cmd == 'backup':
            result = backup(args.folder, args.archive, args.serial)
        else:
            result = stage(args.archive, args.folder, args.serial)
        print(json.dumps(result, indent=2))
    except (ValueError, OSError, BadZipFile, KeyError, struct.error) as exc:
        p.error(str(exc))


if __name__ == '__main__':
    raise SystemExit(main())
