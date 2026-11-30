#!/usr/bin/env python3
"""Verify the raw diagnostic indices and the limited-lookup comparison."""
import struct
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from monster_legacy_palette_audit import load_frame
from monster_display_brightness_audit import brightness_factors

root=Path(__file__).resolve().parents[1]
with TemporaryDirectory() as tmp:
    tmp=Path(tmp)
    pal=tmp/'test.pal';pal.write_bytes(bytes(768))
    src=tmp/'test.shp'; table=bytearray(17);table[1]=255;table[16]=100
    stream=bytes([0,1,1,16]);size=10+1+len(table)+len(stream)
    shape=struct.pack('<HBHBHH',7,1,3,1,size,len(stream))+bytes([17])+table+stream
    src.write_bytes(struct.pack('<HII',1,8,8+len(shape))+shape)
    subprocess.run([str(root/'lol-monster-probe'),str(src),str(pal),str(tmp/'out')],check=True,capture_output=True)
    mask,idx,limited=load_frame(tmp/'out'/'diagnostic',0)
    assert mask.tolist()==[[False,True,True]]
    assert idx.tolist()==[[0,255,100]]
    assert limited.tolist()==[[0,255,16]]
    assert (tmp/'out'/'diagnostic'/'encoded-0.bin').read_bytes()==bytes([0,1,16])
assert 224 in brightness_factors() and '1:off' in brightness_factors()[224]
assert 256 in brightness_factors() and len(brightness_factors())==21
print('Raw diagnostic, variable palette and brightness tests passed')
