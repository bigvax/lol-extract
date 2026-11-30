#!/usr/bin/env python3
"""Conservative intraprocedural reaching SHP loads from lol-emc TSV."""
import argparse
import csv
from collections import defaultdict, deque
from pathlib import Path


def analyze(ins, entries, loads, props):
    # ORDR points to a marker word in LoL init scripts; execution starts after it.
    roots = {p + 1 for p in entries if p + 1 in ins}
    states = {}
    queue = deque()
    slots = {s for s, _ in loads.values()} | set(props.values())
    unknown = {s: frozenset({None}) for s in slots}
    def merge(pc, state):
        if pc not in ins:
            return
        old = states.get(pc)
        new = state if old is None else {s: old[s] | state[s] for s in slots}
        if old != new:
            states[pc] = new
            queue.append(pc)
    for root in roots:
        merge(root, unknown)
    while queue:
        pc = queue.popleft()
        state = states[pc].copy()
        op, arg, nxt = ins[pc]
        if pc in loads:
            slot, name = loads[pc]
            state[slot] = frozenset({name})
        elif op == 'call_engine' and arg == 11:
            state = unknown.copy()
        if op == 'jump':
            merge(arg & 0x7fff, state)
        elif op == 'jump_if_zero':
            merge(arg & 0x7fff, state)
            merge(nxt, state)
        elif op == 'pop_ret_or_pos' and arg != 0:
            continue
        elif op == 'push_ret_or_pos' and arg != 0:
            # Calls/return addresses are not modeled; do not propagate certainty.
            merge(nxt, unknown)
        else:
            merge(nxt, state)
    for pc, slot in props.items():
        names = states.get(pc, unknown)[slot]
        yield pc, ';'.join(sorted(n for n in names if n is not None)), ('not-reached-by-model' if pc not in states else 'unknown-path' if None in names else 'flow-single' if len(names)==1 else 'flow-multiple')


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('input', type=Path)
    p.add_argument('output', type=Path)
    a = p.parse_args()
    with a.input.open(encoding='utf-8') as f, a.output.open('w',encoding='utf-8',newline='') as o:
        w = csv.writer(o,delimiter='\t',lineterminator='\n')
        w.writerow(['source','pc','flow_candidates','flow_status'])
        source = None
        ins, entries, loads, props = {}, [], {}, {}
        def flush():
            if source:
                for row in analyze(ins,entries,loads,props):
                    w.writerow([source,*row])
        for line in f:
            if line.startswith('# '):
                flush()
                source = '/'.join(Path(line[2:].strip()).parts[-2:])
                ins, entries, loads, props = {}, [], {}, {}
                continue
            r = line.rstrip('\n').split('\t')
            if r[0]=='ins': ins[int(r[1])] = (r[2],int(r[3]),int(r[4]))
            elif r[0]=='entry': entries.append(int(r[2]))
            elif r[0]=='monster-shapes': loads[int(r[1])] = (int(r[3]),r[2])
            elif r[0]=='monster-property' and int(r[2])>=2: props[int(r[1])] = int(r[4])
        flush()

if __name__=='__main__': main()
