#!/usr/bin/env python3
"""Export statically recovered monster properties from lol-emc output."""
import argparse
import csv
from pathlib import Path

FIELDS = ['type','shape_index','hit_chance_pct','protection_pct','evade_chance','speed_pct','stat6','stat7','stat8'] + [f'might{i}' for i in range(8)] + [f'item_protection_pct{i}' for i in range(8)] + ['item_protection','base_hp','flags','arg28','arg29','distance_attacks','distance_weapons','weapon0','weapon1','weapon2','attack_skill_chance','attack_skill_type','defense_skill_chance','defense_skill_type','arg39','arg40','arg41']

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('input', type=Path)
    p.add_argument('output', type=Path)
    a = p.parse_args()
    source = ''
    with a.input.open(encoding='utf-8', errors='replace') as f, a.output.open('w', encoding='utf-8', newline='') as o:
        w = csv.writer(o, delimiter='\t', lineterminator='\n')
        w.writerow(['source','pc','recovered','status'] + FIELDS)
        for line in f:
            if line.startswith('# '):
                source = '/'.join(Path(line[2:].strip()).parts[-2:])
            elif line.startswith('monster-property\t'):
                _, pc, count, *args = line.rstrip('\n').split('\t')
                if int(count) != len(args) or len(args) > 42:
                    raise ValueError('invalid monster-property record')
                w.writerow([source, pc, count, 'complete' if len(args)==42 else 'partial'] + args + ['']*(42-len(args)))

if __name__ == '__main__':
    main()
