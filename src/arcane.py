#!/usr/bin/env python3
"""Decode ArcaneCoast CD LANDS.GER (escape-coded Cyrillic, English fallback)."""
import argparse
import struct
from pathlib import Path

PRIMARY = ' etainosrlhcdupm'
SECONDARY = ('tasio wb',' rnsdalm','h ieoras','nrtlc sy','nstcloer',' dtgesio','nr ufmsw',' tep.ica','e oiadur',' laeiyod','eia otru','etoakhlr',' eiu,.oa','nsrctlai','leoiratp','eaoip bm')

def decode(data):
    h = int.from_bytes(data[:2], 'little')
    if h < 4 or h % 2 or h > len(data):
        raise ValueError('invalid offset table')
    offsets = struct.unpack_from('<' + 'H' * (h // 2), data)
    if offsets[-1] != len(data)-1:
        raise ValueError('invalid terminal offset')
    for idx, (start, end) in enumerate(zip(offsets, offsets[1:])):
        if not h <= start < end <= len(data) or data[end-1] != 0:
            raise ValueError(f'invalid string {idx}')
        raw = data[start:end].rstrip(b'\0')
        out = []
        pos = 0
        while pos < len(raw):
            c = raw[pos]; pos += 1
            if c == 27:
                if pos == len(raw): raise ValueError(f'truncated escape {idx}')
                c = raw[pos]; pos += 1
                if 1 <= c <= 32: out.append(chr(0x410+c-1))
                elif 33 <= c <= 48: out.append(chr(0x430+c-33))
                elif 97 <= c <= 112: out.append(chr(0x440+c-97))
                else: raise ValueError(f'unknown escape {c} in {idx}')
            elif c >= 128:
                k = (c >> 3) & 15
                out.extend((PRIMARY[k], SECONDARY[k][c & 7]))
            elif c == 127:
                if pos == len(raw): raise ValueError(f'truncated literal {idx}')
                out.append(chr(raw[pos])); pos += 1
            else: out.append(chr(c))
        yield idx, ''.join(out).replace('\n',r'\n').replace('\r',r'\r').replace('\t',r'\t')

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('lands_ger', type=Path)
    args = parser.parse_args()
    for idx, text in decode(args.lands_ger.read_bytes()):
        print(f'{idx}\t{text}')
