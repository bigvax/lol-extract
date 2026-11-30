#!/usr/bin/env python3
"""Audit the supplied DOS walkthrough automaps against exported SVG block IDs.

Optional tool: Pillow only. The PNG archive is not bundled. Uses the original
7x6 DOS cells, scaled to 14x14.4 in the supplied 640x480 images. Samples the
interior (not borders), recognizes parchment overlay and landmark colors,
and ignores most dark walkthrough digits. This measures visible tile masks,
not door states, wall collision or complete symbol equivalence.
"""
import argparse
import csv
import io
import re
import zipfile
from collections import Counter
from pathlib import Path
from PIL import Image

REFERENCES = ('01','02','05','03','04','06','07-emerald','08-emerald',
              '07-sapphire','08-sapphire','09','06','10','11','12','13',
              '14','15','16','17','24','22','18','20','21','19','23','25',
              '26','27','28','29')
COLORS = {(172,120,60),(164,112,60),(176,128,64),(140,88,48),(180,136,64),
          (0,168,0),(80,80,252),(228,200,56),(228,52,204),(220,48,44),
          (84,252,252),(252,188,188),(56,116,52),(144,144,168),(196,224,140)}


def reference_cells(blob):
    with Image.open(io.BytesIO(blob)) as im:
        if im.size != (640,480):
            raise ValueError('expected the supplied 640x480 reference automaps')
        px=im.convert('RGB').load()
        cells=set()
        for y in range(32):
            for x in range(32):
                left=10+14*x+2; top=round(9.6+14.4*y+2)
                count=sum(px[i,j] in COLORS for i in range(left,left+10)
                          for j in range(top,top+10))
                if count>=20:
                    cells.add((x,y))
        return cells


def svg_cells(path):
    return {(int(b)%32,int(b)//32) for b in re.findall(r'data-block="(\d+)"', path.read_text(encoding='utf-8'))}


def align(source,target):
    counts=Counter((x-u,y-v) for x,y in source for u,v in target)
    if not counts:
        raise ValueError('empty cell mask')
    ranked=counts.most_common(2)
    if len(ranked)>1 and ranked[0][1]==ranked[1][1]:
        raise ValueError('ambiguous reference alignment')
    return ranked[0][0]


def cells_string(cells):
    return ';'.join(f'{x},{y}' for x,y in sorted(cells,key=lambda p:(p[1],p[0])))


def compare(archive,before,after):
    with zipfile.ZipFile(archive) as z:
        for i,name in enumerate(REFERENCES,1):
            ref=f'image{i:03}.png'
            a=svg_cells(before/f'level{name}.svg'); b=svg_cells(after/f'level{name}.svg')
            r=reference_cells(z.read(ref)); dx,dy=align(a,r)
            target={(x+dx,y+dy) for x,y in r}
            yield dict(reference=ref,map=f'level{name}',state='early-not-exported' if i==6 else 'selected',
                       ref_cells=len(target),before_cells=len(a),after_cells=len(b),
                       before_missing=len(target-a),before_extra=len(a-target),
                       after_missing=len(target-b),after_extra=len(b-target),
                       after_missing_xy=cells_string(target-b),after_extra_xy=cells_string(b-target),
                       shift_x=dx,shift_y=dy)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('references',type=Path);p.add_argument('before_svg_dir',type=Path)
    p.add_argument('after_svg_dir',type=Path);p.add_argument('report',type=Path)
    a=p.parse_args(); rows=list(compare(a.references,a.before_svg_dir,a.after_svg_dir))
    with a.report.open('w',encoding='utf-8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]),delimiter='\t',lineterminator='\n');w.writeheader();w.writerows(rows)
    selected=[r for r in rows if r['state']=='selected']
    print(f'{len(rows)} reference images; {len(selected)} selected map states; '
          f'{sum(not(r["after_missing"] or r["after_extra"]) for r in selected)} exact cell masks')


if __name__=='__main__':
    main()
