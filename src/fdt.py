#!/usr/bin/env python3
"""Export the CD FILEDATA.FDT resource directory as TSV."""
import argparse
import csv
import struct
import sys
from pathlib import Path


def parse(data):
    if len(data) < 20:
        raise ValueError('truncated FDT')
    end, = struct.unpack_from('<I', data)
    if end < 20 or end > len(data) or end % 20:
        raise ValueError('invalid name table offset')
    records = []
    for pos in range(0, end, 20):
        name, size, unknown, offset, parent, flags = struct.unpack_from('<IIIIHH', data, pos)
        if not any(data[pos:pos+20]):
            if pos != end-20:
                raise ValueError('unexpected zero record')
            break
        if not end <= name < len(data):
            raise ValueError('invalid name offset')
        stop = data.index(0, name)
        records.append((data[name:stop].decode('ascii'), size, unknown, offset, parent, flags))
    for i, (name, size, unknown, offset, parent, flags) in enumerate(records):
        nested = bool(flags & 0x1000)
        if nested and parent >= len(records):
            raise ValueError('invalid parent index')
        yield (i, name, size, offset, parent, records[parent][0] if nested else '', f'0x{flags:04x}', unknown)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('fdt', type=Path)
    args = p.parse_args()
    w = csv.writer(sys.stdout, delimiter='\t', lineterminator='\n')
    w.writerow(('index','name','size','offset','parent_index','archive','flags','unknown'))
    w.writerows(parse(args.fdt.read_bytes()))


if __name__ == '__main__':
    main()
