#!/usr/bin/env python3
"""Compose statically linked equipment at neutral lighting; preserve source frames."""
import argparse,csv,re,shutil
from pathlib import Path
from collections import defaultdict
from PIL import Image

def rows(p):
    with p.open() as f: return list(csv.DictReader(f,delimiter='\t'))
def level(s): return m.group() if (m:=re.search(r'LEVEL\d+',s)) else ''
def main():
    p=argparse.ArgumentParser(description=__doc__)
    for n in ('source','equipment','properties','output'): p.add_argument(n,type=Path)
    p.add_argument("--molder-candidates",action="store_true",help="include renderable dynamic MOLDER candidates (experimental)")
    p.add_argument("--include-base",action="store_true",help="include original sets and variants in output")
    a=p.parse_args()
    if a.output.exists(): p.error('output exists')
    links=defaultdict(set)
    for r in rows(a.properties):
        if r['type'] and r['flow_status']=='flow-single': links[level(r['source']),r['type']].add(r['flow_candidates'])
    catalog={(r['level'],r['resource']):r for r in rows(a.source/'catalog.tsv')}
    jobs=set(); audit=[]
    for r in rows(a.equipment):
        if r['status']!='known' or r['equipment1'] in ('','0'): continue
        lv=level(r['source']); candidates=links[lv,r['monster_type']]; slots=[]
        for i in range(1,5):
            v=r[f'equipment{i}'];
            if not v or v=='0': break
            slots.append(int(v))
        if len(candidates)!=1: audit.append((lv,r['pc'],'','ambiguous link')); continue
        shp=next(iter(candidates)); c=catalog.get((lv,shp))
        if not c: audit.append((lv,r['pc'],shp,'missing catalog')); continue
        jobs.add((lv,shp,c['image_dir'],tuple(slots),r['variant']))
    if a.molder_candidates:
        c=catalog.get(("LEVEL17","MOLDER.SHP"))
        if c:
            for slots in ((1,3),(2,3),(1,6),(2,6)):
                jobs.add(("LEVEL17","MOLDER.SHP",c["image_dir"],slots,"0"))
            audit.append(("LEVEL17","77","MOLDER.SHP","dynamic candidates 1+3 and 2+3; slot 6 unresolved"))
    a.output.mkdir(parents=True)
    outrows=[]
    if a.include_base:
        outrows=rows(a.source/"catalog.tsv")
        for group in sorted({r["image_dir"] for r in outrows if r.get("image_dir")}):
            shutil.copytree(a.source/group,a.output/group)
    composed=0
    for lv,shp,group,slots,variant in sorted(jobs):
        base=a.source/group; folder=base if variant in ('','0') else base/f'variant-{variant}'
        key=f'{lv}/{Path(shp).stem}/equipment-'+ '-'.join(map(str,slots))+('-variant-'+variant if variant not in ('','0') else '')+('-unknown-variant' if not variant else '')
        images=[]; changed=0; reason=''
        for i in range(16):
            f=folder/f'frame-{i}.png'
            if not f.exists(): reason='missing base'; break
            im=Image.open(f).convert('RGBA'); before=im.tobytes()
            for slot in slots:
                if not 1 <= slot <= 4:
                    reason=f"equipment slot {slot} outside resource groups 1..4"; break
                f=base/f'frame-{17+16*(slot-1)+i}.png'
                if not f.exists():
                    reason=f"missing equipment slot {slot}, frame {i}"; break
                layer=Image.open(f).convert('RGBA')
                # ScummVM drawItemOrMonster converts center to top-left;
                # drawDoorOrMonsterEquipment uses that origin without CENTER.
                w=max(im.width,layer.width); h=max(im.height,layer.height)
                canvas=Image.new('RGBA',(w,h)); canvas.alpha_composite(im,(0,0)); canvas.alpha_composite(layer,(0,0)); im=canvas
            if reason: break
            changed+=im.tobytes()!=before; images.append(im)
        if reason: audit.append((lv,'',shp,reason)); continue
        dest=a.output/key; dest.mkdir(parents=True)
        for i,im in enumerate(images): im.save(dest/f'frame-{i}.png')
        outrows.append(dict(resource=shp,archive=catalog[lv,shp]['archive'],level=lv,palette=catalog[lv,shp]['palette'],status='provisional equipment',image_dir=key))
        composed+=1
        audit.append((lv,'',shp,f'{key}: {changed}/16 changed'))
    with (a.output/'catalog.tsv').open('w') as f:
        w=csv.DictWriter(f,fieldnames=['resource','archive','level','palette','status','image_dir'],delimiter='\t'); w.writeheader(); w.writerows(outrows)
    with (a.output/'equipment-audit.tsv').open('w') as f:
        w=csv.writer(f,delimiter='\t'); w.writerow(['level','pc','resource','result']); w.writerows(audit)
    print(composed,'compositions;',len(outrows),'catalog rows')
if __name__=='__main__': main()
