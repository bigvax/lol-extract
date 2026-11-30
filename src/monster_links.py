#!/usr/bin/env python3
"""Join static monster property calls to candidate SHP slot loads in the same script."""
import argparse
import csv
from collections import defaultdict
from pathlib import Path
from monster_stats import FIELDS


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('input', type=Path)
    p.add_argument('output', type=Path)
    a = p.parse_args()
    loads = defaultdict(list)
    properties = []
    source = None
    for line in a.input.read_text(encoding='utf-8').splitlines():
        if line.startswith('# '):
            source = '/'.join(Path(line[2:]).parts[-2:])
            continue
        row = line.split('\t')
        if source is None:
            continue
        if row[0] == 'monster-shapes':
            _, pc, name, slot, mode = row
            loads[source, int(slot)].append((int(pc), name, mode))
        elif row[0] == 'monster-property':
            _, pc, count, *args = row
            if int(count) != len(args) or len(args) > len(FIELDS):
                raise ValueError('invalid property record')
            properties.append((source, int(pc), args))
    with a.output.open('w', encoding='utf-8', newline='') as f:
        w = csv.writer(f, delimiter='\t', lineterminator='\n')
        w.writerow(['source','pc','recovered','shape_candidates','preceding_candidate','load_sites','link_status','name_en','name_ru'] + FIELDS)
        for source, pc, args in properties:
            sites = loads.get((source, int(args[1])), []) if len(args) >= 2 else []
            names = sorted({name for _, name, _ in sites})
            preceding = [s for s in sites if s[0] < pc]
            last = max(preceding)[1] if preceding else ''
            status = 'single-static-candidate' if len(names)==1 else 'ambiguous-static' if names else 'unresolved'
            w.writerow([source,pc,len(args),';'.join(names),last,';'.join(f'{at}:{name}:{mode}' for at,name,mode in sites),status,'',''] + args + ['']*(len(FIELDS)-len(args)))

if __name__ == '__main__':
    main()
