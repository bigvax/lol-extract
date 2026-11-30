#!/usr/bin/env python3
"""Join monster export catalog with SHP audit without guessing animation roles."""
import argparse
import csv
from pathlib import PurePosixPath
from collections import defaultdict

def read(path):
    with open(path, encoding='utf-8', newline='') as f:
        return list(csv.DictReader(f, delimiter='\t'))

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('catalog'); p.add_argument('audit'); p.add_argument('output')
    a = p.parse_args()
    index = defaultdict(list)
    for row in read(a.audit):
        index[row['resource'].upper()].append(row)
    fields = ['level','image_dir','palette','resource','frame','width','height','flags','map_size','map_hex','status']
    matched = missing = frames = 0
    with open(a.output, 'w', encoding='utf-8', newline='') as f:
        w = csv.DictWriter(f, fields, delimiter='\t'); w.writeheader()
        for m in read(a.catalog):
            key = (m['archive']+'/'+m['resource']).upper()
            rows = index.get(key, [])
            base = {k:m[k] for k in ('level','image_dir','palette')}
            if not rows:
                missing += 1; w.writerow(dict(base, resource=key, status='missing-audit')); continue
            matched += 1
            for r in sorted(rows, key=lambda r:int(r['frame'])):
                w.writerow(dict(base, **{k:r[k] for k in fields if k in r})); frames += 1
    print(f'matched={matched} missing={missing} frame_rows={frames}')
    return int(bool(missing))

if __name__ == '__main__':
    raise SystemExit(main())
