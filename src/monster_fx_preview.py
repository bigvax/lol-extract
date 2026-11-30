#!/usr/bin/env python3
"""Experimental RGBA conversion of diagnostic index maps, before variant remapping."""
import argparse
from pathlib import Path
from PIL import Image
import csv

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('diagnostic','palette','fx_palette','fx_indices','output'):
        p.add_argument(name,type=Path)
    a=p.parse_args()
    pal=a.palette.read_bytes(); fx=a.fx_palette.read_bytes(); special=set(a.fx_indices.read_bytes())-{0,255}
    if len(pal)!=768 or len(fx)!=768 or max(pal+fx)>63: p.error('invalid VGA palette')
    a.output.mkdir(parents=True,exist_ok=False)
    with (a.output/'audit.tsv').open('w') as f:
        w=csv.writer(f,delimiter='\t'); w.writerow(['frame','opaque','effect','transparent'])
        for i in range(16):
            raw=Image.open(a.diagnostic/f'raw-{i}.png').convert('RGBA')
            indices=(a.diagnostic/f'indices-{i}.bin').read_bytes()
            if len(indices)!=raw.width*raw.height: raise ValueError('index size mismatch')
            pixels=[]; counts=[0,0,0]
            for c,px in zip(indices,raw.getdata()):
                if not px[3] or c in (0,255): pixels.append((0,0,0,0)); counts[2]+=1
                else:
                    effect=c in special; colors=fx if effect else pal
                    pixels.append(tuple(v*4 for v in colors[3*c:3*c+3])+(80 if effect else 255,)); counts[int(effect)]+=1
            out=Image.new('RGBA',raw.size); out.putdata(pixels)
            out.save(a.output/f'frame-{i}.png'); out.save(a.output/f'frame-{i}.webp',lossless=True,method=6)
            w.writerow([i,*counts])
if __name__=='__main__': main()
