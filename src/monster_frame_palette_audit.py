#!/usr/bin/env python3
"""Compare per-frame local remapping with global index remapping (probe diagnostics)."""
import argparse,csv,struct
from pathlib import Path
import numpy as np

def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('probe',type=Path);p.add_argument('output',type=Path);a=p.parse_args()
 with a.output.open('w') as out:
  w=csv.writer(out,delimiter='\t');w.writerow(['monster','frame','variant','local_entries','differences'])
  for name in ('FLSPIDER','AVIANWRM','AMAZON'):
   d=a.probe/name/'diagnostic';mw,mh=map(int,(d/'matrix-size.txt').read_text().split());m=np.frombuffer((d/'matrix.bin').read_bytes(),dtype=np.uint8).reshape(mh,mw)
   for i in range(16):
    local=np.frombuffer((d/f'local-{i}.bin').read_bytes(),dtype=np.uint8);n=len(local)
    for v in range(1,min(8,mw)):
     expected=local.copy()
     for j,c in enumerate(local):
      hits=np.flatnonzero(m[:64,0]==c)
      if len(hits) and m[hits[0],v]:expected[j]=m[hits[0],v]
     lut=np.arange(256,dtype=np.uint8);seen=set()
     for row in m[:64]:
      c=int(row[0]);
      if c not in seen and row[v]:lut[c]=row[v]
      seen.add(c)
     w.writerow([name,i,v,n,np.count_nonzero(expected!=lut[local])])
if __name__=='__main__':main()
