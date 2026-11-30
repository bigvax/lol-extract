#!/usr/bin/env python3
"""Join stack and flow evidence; compare editions without assuming equal PCs."""
import argparse
import csv
from collections import defaultdict, Counter
from pathlib import Path


def read(path):
    with path.open(encoding='utf-8', newline='') as f:
        return list(csv.DictReader(f, delimiter='\t'))


def write(path, rows):
    with path.open('w', encoding='utf-8', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), delimiter='\t', lineterminator='\n')
        w.writeheader(); w.writerows(rows)


def key(r):
    return r['source'], r['pc']


def join(stack, flow):
    index = {key(r): r for r in flow}
    if len(index) != len(flow) or len({key(r) for r in stack}) != len(stack):
        raise ValueError('Duplicate call keys')
    if set(index) != {key(r) for r in stack}:
        raise ValueError('Stack and flow call keys differ')
    out = []
    for r in stack:
        f = index[key(r)]
        for k,v in r.items():
            if k not in ('source','pc','recovered','status') and f.get(k) and f[k] != v:
                raise ValueError(f'Conflicting argument {key(r)} {k}')
        out.append(dict(r, flow_candidates=f['flow_candidates'], flow_status=f['flow_status'], static_candidates=f['shape_candidates'], name_en=f['name_en'], name_ru=f['name_ru']))
    return out


def compare(a,b):
    groups = [defaultdict(list), defaultdict(list)]
    for g, rows in zip(groups,(a,b)):
        for r in rows: g[Path(r['source']).name].append(r)
    result=[]
    fields=list(a[0])[4:46]
    for script in sorted(set(groups[0]) | set(groups[1])):
        aa,bb=(g[script] for g in groups)
        sig=lambda r: tuple(r[k] for k in fields)
        ca,cb=Counter(map(sig,aa)),Counter(map(sig,bb))
        for i in range(max(len(aa),len(bb))):
            x=aa[i] if i<len(aa) else None; y=bb[i] if i<len(bb) else None
            diff=[k for k in fields if x and y and x[k]!=y[k]]
            result.append(dict(script=script,ordinal=i+1,floppy_pc=x['pc'] if x else '',cd_pc=y['pc'] if y else '',status='missing' if not x or not y else 'argument-difference' if diff else 'equal',different_fields=';'.join(diff),script_argument_multiset_equal=str(ca==cb).lower()))
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('directory',type=Path); p.add_argument('output',type=Path)
    a=p.parse_args(); a.output.mkdir(parents=True,exist_ok=True)
    rows=[]
    for edition in ('floppy','cd'):
        r=join(read(a.directory/f'monster-stack-{edition}.tsv'),read(a.directory/f'monster-links-flow-{edition}.tsv'))
        write(a.output/f'monster-catalog-{edition}.tsv',r); rows.append(r)
    write(a.output/'monster-edition-comparison.tsv',compare(*rows))

if __name__=='__main__': main()
