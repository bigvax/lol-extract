#!/usr/bin/env python3
"""Compare reference grid cells with raw exported frame silhouettes."""
import argparse,csv,zipfile
from pathlib import Path
from PIL import Image,ImageChops

def mask(im):
 return im.convert('RGBA').getchannel('A').point(lambda x:255 if x else 0)
def score(a,b):
 union=ImageChops.lighter(a,b).histogram()[255]
 return ImageChops.darker(a,b).histogram()[255]/union if union else 1.0

def main():
 p=argparse.ArgumentParser(description=__doc__); p.add_argument('exported',type=Path); p.add_argument('references',type=Path); p.add_argument('output',type=Path); a=p.parse_args()
 aliases={'swampcitw':'swampcit','wraitht':'wraith','aparitint':'aparitin','tcabalt':'tcabal','amazonq':'amazon'}
 with (a.exported/'catalog.tsv').open() as f: rows=list(csv.DictReader(f,delimiter='\t'))
 with zipfile.ZipFile(a.references) as z,a.output.open('w') as f:
  w=csv.writer(f,delimiter='\t'); w.writerow(['reference','folder','cell','best_frame','silhouette_iou','same_index_iou'])
  for n in z.namelist():
   if not n.endswith('.png'):continue
   ref=Image.open(z.open(n)).convert('RGBA'); key=aliases.get(Path(n).stem,Path(n).stem)
   for folder in sorted({r['image_dir'] for r in rows if r['resource'].lower()==key+'.shp' and '/' not in r['image_dir'].split('/',1)[-1]}):
    frames={int(x.stem.split('-')[1]):mask(Image.open(x)) for x in (a.exported/folder).glob('frame-*.png')};
    if not frames:continue
    cw,ch=next(iter(frames.values())).size
    if ref.width%cw or ref.height%ch:continue
    cols=ref.width//cw
    for i in range(cols*(ref.height//ch)):
     x=i%cols*cw;y=i//cols*ch; m=mask(ref.crop((x,y,x+cw,y+ch)))
     if not m.getbbox():continue
     scores={j:score(m,b) for j,b in frames.items() if b.size==m.size};
     if not scores:continue
     j=max(scores,key=scores.get);w.writerow([n,folder,i,j,f'{scores[j]:.4f}',f'{scores[i]:.4f}' if i in scores else ''])
if __name__=='__main__':main()
