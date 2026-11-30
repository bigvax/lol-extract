#!/usr/bin/env python3
"""Compare candidate VGA palettes without changing the original export."""
import argparse,csv,io,zipfile
from pathlib import Path
from PIL import Image,ImageDraw
TARGETS=[('LEVEL12','TREZ',15,'trez.png','level-palettes/LEVEL12.PAL'),('LEVEL16','TREZ',15,'trez.png','level-palettes/LEVEL12.PAL'),('LEVEL19','APARITIN',10,'aparitint.png','GENERAL/FXPAL.COL'),('LEVEL19','WRAITH',1,'wraitht.png','GENERAL/ALTPAL1.PAL'),('LEVEL27','TCABAL',1,'tcabalt.png','GENERAL/FXPAL.COL')]
def main():
 p=argparse.ArgumentParser(description=__doc__)
 for n in ('probe','resources','reference','output'): p.add_argument(n,type=Path)
 a=p.parse_args(); a.output.mkdir(parents=True,exist_ok=True)
 sheet=Image.new('RGB',(960, len(TARGETS)*200+30),'#e4d8bc'); d=ImageDraw.Draw(sheet)
 for x,t in enumerate(('Original export','Candidate palette (VGA x4)','Reference sheet')): d.text((x*320+10,8),t,fill='black')
 with zipfile.ZipFile(a.reference) as z, (a.output/'audit.tsv').open('w') as f:
  w=csv.writer(f,delimiter='\t'); w.writerow(['level','monster','frame','palette','visible_before','visible_after'])
  for row,(level,name,frame,ref,pal) in enumerate(TARGETS):
   src=a.probe/level/name; b=(a.resources/pal).read_bytes(); assert len(b)==768 and max(b)<=63
   for i in range(16):
    im=Image.open(src/f'frame-{i}.png').convert('RGBA'); indices=(src/'diagnostic'/f'indices-{i}.bin').read_bytes(); assert len(indices)==im.width*im.height
    out=Image.new('RGBA',im.size); out.putdata([(*[v*4 for v in b[k*3:k*3+3]],px[3]) for k,px in zip(indices,im.getdata())]); dest=a.output/level/name; dest.mkdir(parents=True,exist_ok=True); out.save(dest/f'frame-{i}.webp',lossless=True,method=6)
    assert im.getchannel('A').tobytes()==out.getchannel('A').tobytes()
    w.writerow([level,name,i,pal,sum(v>0 for v in im.getchannel('A').getdata()),sum(v>0 for v in out.getchannel('A').getdata())])
    if i==frame:
     for col,pic in enumerate((im,out,Image.open(io.BytesIO(z.read(ref))).convert('RGBA'))):
      pic.thumbnail((300,170),Image.Resampling.NEAREST); sheet.paste(pic,(col*320+10,row*200+55),pic)
     d.text((10,row*200+33),f'{level} {name} frame {frame}',fill='black')
 sheet.save(a.output/'comparison.png')
if __name__=='__main__': main()
