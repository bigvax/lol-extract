#!/usr/bin/env python3
"""Recover explicit equipment arguments of initMonster; unknown is not zero."""
import argparse
import csv
from pathlib import Path
from monster_stack import recover


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('emc', type=Path)
    p.add_argument('output', type=Path)
    a = p.parse_args()
    with a.emc.open() as f, a.output.open('w', newline='') as out:
        w = csv.writer(out, delimiter='\t', lineterminator='\n')
        w.writerow(['source','pc','monster_type','flags','variant','mode','equipment1','equipment2','equipment3','equipment4','status'])
        source = ''; ins = []; targets = set()
        def flush():
            for i, (pc, op, arg) in enumerate(ins):
                if op != 'call_engine' or arg != 0x38: continue
                v = recover(ins, targets, i, 11)
                slots = []
                resolved = True
                for x in v[7:11]:
                    if x is None or not 0 <= x <= 4:
                        resolved = False; break
                    if x == 0: break
                    slots.append(x)
                w.writerow([source, pc, v[4], v[5], v[5]&7 if v[5] is not None else None, v[6], *v[7:11], 'known' if v[4] is not None and resolved else 'partial'])
        for line in f:
            if line.startswith('# '):
                flush(); source = '/'.join(Path(line[2:].strip()).parts[-2:]); ins = []; targets = set(); continue
            r = line.rstrip('\n').split('\t')
            if r[0] == 'ins':
                pc, op, arg = int(r[1]), r[2], int(r[3]); ins.append((pc,op,arg))
                if op in ('jump','jump_if_zero'): targets.add(arg&32767)
            elif r[0] == 'entry' and int(r[2]) != 65535: targets.update((int(r[2]),int(r[2])+1))
        flush()

if __name__ == '__main__': main()
