#!/usr/bin/env python3
"""Recover unambiguous FX flags from the actual EMC disassembly."""
import argparse,csv,subprocess,sys,tempfile
from pathlib import Path
from collections import defaultdict
p=argparse.ArgumentParser(description=__doc__);p.add_argument('emc',type=Path);p.add_argument('output',type=Path);a=p.parse_args()
with tempfile.TemporaryDirectory() as t:
    t=Path(t)
    for script,name in [('monster_stack.py','stack'),('monster_flow.py','flow')]:
        subprocess.run([sys.executable,str(Path(__file__).with_name(script)),str(a.emc),str(t/name)],check=True)
    def rows(name):
        with (t/name).open() as f:return list(csv.DictReader(f,delimiter='\t'))
    flow={(r['source'],r['pc']):r for r in rows('flow')}; groups=defaultdict(set)
    for r in rows('stack'):
        f=flow.get((r['source'],r['pc']),{}); names=f.get('flow_candidates','').split(';')
        for name in filter(None,names):
            groups[r['source'],name].add(bool(int(r['flags'])&0x800) if r['flags'] and f.get('flow_status') in ('flow-single','flow-multiple') else None)
    with a.output.open('w') as o:
        o.write('source\tresource\tfx\n')
        for (source,name),v in sorted(groups.items()):
            o.write(f'{source}\t{name}\t'+('1' if v=={True} else '0' if v=={False} else '?')+'\n')
