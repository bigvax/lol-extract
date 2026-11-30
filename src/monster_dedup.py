#!/usr/bin/env python3
"""Audit identical decoded monster sets, including variants and decorations."""
import argparse
import csv
import hashlib
import struct
from pathlib import Path
from PIL import Image


def signature(folder):
    h = hashlib.sha256()
    paths = sorted(p for p in folder.rglob('frame-*.png') if not any(part.startswith('equipment-') for part in p.relative_to(folder).parts[:-1]))
    if not paths:
        raise ValueError(f'No frames: {folder}')
    for path in paths:
        with Image.open(path) as src:
            im = src.convert('RGBA')
            data = bytearray(im.tobytes())
            for i in range(0, len(data), 4):
                if data[i+3] == 0:
                    data[i:i+3] = b'\0\0\0'
            name = path.relative_to(folder).as_posix().encode()
            h.update(struct.pack('<III', len(name), *im.size))
            h.update(name)
            h.update(data)
    return h.hexdigest(), len(paths)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('exported', type=Path)
    p.add_argument('output', type=Path)
    a = p.parse_args()
    with (a.exported / 'catalog.tsv').open() as f:
        folders = sorted({r['image_dir'] for r in csv.DictReader(f, delimiter='\t') if r.get('image_dir')})
    groups = {}
    # Never merge different resource identities, even if their pixels match.
    with (a.exported / 'catalog.tsv').open() as f:
        identities = {}
        for r in csv.DictReader(f, delimiter='\t'):
            identities.setdefault(r.get('image_dir'), set()).add(r['resource'])
    with a.output.open('w', newline='') as f:
        w = csv.writer(f, delimiter='\t', lineterminator='\n')
        w.writerow(['image_dir', 'canonical_dir', 'frames', 'sha256'])
        for folder in folders:
            digest, count = signature(a.exported / folder)
            canonical = groups.setdefault((tuple(sorted(identities[folder])), digest), folder)
            w.writerow([folder, canonical, count, digest])
    print(f'{len(folders)} sets, {len(groups)} distinct, {len(folders)-len(groups)} duplicates')

if __name__ == '__main__':
    main()
