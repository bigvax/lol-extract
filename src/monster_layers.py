#!/usr/bin/env python3
"""Preview explicitly selected monster equipment layers at native size."""
import argparse
from pathlib import Path
from PIL import Image

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('source',type=Path)
    p.add_argument('output',type=Path)
    p.add_argument('--equipment',type=int,nargs='+',required=True,choices=range(1,5))
    a=p.parse_args()
    if a.output.exists(): p.error('output already exists')
    a.output.mkdir(parents=True)
    for i in range(16):
        base=Image.open(a.source/f'frame-{i}.png').convert('RGBA')
        for slot in a.equipment:
            f=a.source/f'frame-{17+16*(slot-1)+i}.png'
            if not f.exists(): continue
            layer=Image.open(f).convert('RGBA')
            canvas=Image.new('RGBA',(max(base.width,layer.width),max(base.height,layer.height)))
            canvas.alpha_composite(base,(0,0))
            canvas.alpha_composite(layer,(0,0))
            base=canvas
        base.save(a.output/f'frame-{i}.png')
        base.save(a.output/f'frame-{i}.webp',lossless=True,method=6)
if __name__=='__main__': main()
