#!/usr/bin/env python3
"""Rank original VGA palettes by exact RGB coverage against reference sheets."""
import argparse,csv,io,zipfile
from pathlib import Path
from collections import Counter
from PIL import Image

def main():
 p=argparse.ArgumentParser(description=__doc__); p.add_argument('probe',type=Path); p.add_argument('resources',type=Path); p.add_argument('reference'); p.add_argument('output'); a=p.parse_args()
 palettes=[]
 for f in sorted(a.resources.rglob('*')):
  if f.suffix.lower() not in ('.pal','.col'): continue
  b=f.read_bytes()
  if len(b)==768 and max(b)<=63: palettes.append((str(f.relative_to(a.resources)),b))
 targets=[('LEVEL12','TREZ',15,'trez.png'),('LEVEL16','TREZ',15,'trez.png'),('LEVEL19','APARITIN',10,'aparitint.png'),('LEVEL19','WRAITH',1,'wraitht.png'),('LEVEL27','TCABAL',1,'tcabalt.png')]
 with zipfile.ZipFile(a.reference) as z,open(a.output,'w',newline='') as out:
  w=csv.writer(out,delimiter='\t'); w.writerow(['level','monster','frame','palette','exact_percent','rgb_scale'])
  for level,name,frame,ref in targets:
   im=Image.open(io.BytesIO(z.read(ref))).convert('RGBA'); colors={p[:3] for p in im.get_flattened_data() if p[3] and p[:3]!=(0,0,0)}
   counts=Counter((a.probe/level/name/'diagnostic'/f'indices-{frame}.bin').read_bytes()); counts.pop(0,None); counts.pop(255,None); total=sum(counts.values()); rows=[]
   for path,b in palettes:
    for scale in ('shift2','full255'):
     score=sum(n for i,n in counts.items() if tuple(v*4 if scale=='shift2' else v*255//63 for v in b[i*3:i*3+3]) in colors)
     rows.append((100*score/total,path,scale))
   for score,path,scale in sorted(rows,key=lambda r:(-r[0],r[1],r[2])): w.writerow([level,name,frame,path,f'{score:.2f}',scale])
if __name__=='__main__': main()
