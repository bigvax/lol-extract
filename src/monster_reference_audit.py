#!/usr/bin/env python3
"""Compare reference sheets with exported sets side by side, without assuming sheet layout."""
import argparse,csv,zipfile
from pathlib import Path
from PIL import Image,ImageDraw
from monster_atlas import select_frame

def main():
 p=argparse.ArgumentParser(description=__doc__)
 p.add_argument('exported',type=Path); p.add_argument('references',type=Path); p.add_argument('output',type=Path)
 a=p.parse_args(); a.output.mkdir(parents=True,exist_ok=True)
 with (a.exported/'catalog.tsv').open() as f: rows=list(csv.DictReader(f,delimiter='\t'))
 aliases={'swampcitw':'swampcit','wraitht':'wraith','aparitint':'aparitin','tcabalt':'tcabal','amazonq':'amazon'}
 with zipfile.ZipFile(a.references) as z, (a.output/'audit.tsv').open('w') as f:
  w=csv.writer(f,delimiter='\t'); w.writerow(['reference','resource','reference_size','image_dir','frame','status'])
  for n in z.namelist():
   if not n.lower().endswith('.png'): continue
   stem=Path(n).stem.lower(); key=aliases.get(stem,stem)
   ref=Image.open(z.open(n)).convert('RGBA'); size=f'{ref.width}x{ref.height}'
   matches={r['image_dir'] for r in rows if r['resource'].lower()==key+'.shp' and r['image_dir']}
   ref.thumbnail((560,650)); sheet=Image.new('RGB',(900,max(ref.height+40,((len(matches)+2)//3)*145+40)), '#e8e5df'); d=ImageDraw.Draw(sheet)
   sheet.paste(ref,(0,30),ref); d.text((5,5),n,fill='black'); d.text((565,5),'Exported candidates (best frame)',fill='black')
   if not matches: w.writerow([n,key,size,'','','unmatched'])
   for j,folder in enumerate(sorted(matches)):
    c=select_frame(a.exported/folder,'best'); x=565+j%3*110; y=30+j//3*145
    w.writerow([n,key,size,folder,c[0] if c else '', 'candidate' if c else 'no frame'])
    if c:
     im=c[1]; im.thumbnail((105,100)); sheet.paste(im,(x,y),im)
    d.text((x,y+102),folder.split('/')[0],fill='black'); d.text((x,y+115),folder.split('/')[-1][:17],fill='black')
   sheet.save(a.output/(stem+'.png'))
if __name__=='__main__': main()
