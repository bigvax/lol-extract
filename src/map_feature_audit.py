#!/usr/bin/env python3
"""Compare SVG feature metadata with native sprites in the supplied maps.zip.

A full opaque-pixel match is evidence, not a proof: tiny switch patterns can
coincide with other shapes or walkthrough digits. For exported objects, also
check native automap shading (up to two palette overlays). Candidate discovery
remains exact to avoid expanding false positives. An alternate native door
frame (21) may confirm an existing door (13), but is never a new candidate.
Walkthrough numerals and
overlaps can conceal pixels. Black secret-wall/spin sprites are not independently
identifiable by this color matcher. No image-driven wall mutation is performed.
"""
import argparse
import collections
import csv
import io
import struct
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

import numpy as np
from PIL import Image

from level_maps import lcw
from map_features import FEATURES, OFFSETS
from map_reference_audit import reference_cells

# Original DOS drawMapShape offsets (including the -2 adjustment).
X = (-3, 4, -3, -10)
Y = (-9, -3, 3, -3)
CHECK = tuple(s for s in FEATURES if s not in (22, 23))
ALTERNATE_DOOR = 21


def load_templates(extracted, shapes=CHECK):
    shp = (extracted / 'GENERAL/AUTOBUT.SHP').read_bytes()
    pal = (extracted / 'GENERAL/PARCH.CPS').read_bytes()[10:778]
    packed, compression, size, ps = struct.unpack_from('<HHIH', shp)
    if packed != len(shp)-2 or len(pal) != 768 or max(pal)>63:
        raise ValueError('invalid AUTOBUT/PARCH resources')
    if compression == 4:
        raw = lcw(shp[10+ps:], size)
    elif compression == 0 and len(shp)-10-ps == size:
        raw = shp[10+ps:]
    else:
        raise ValueError('unsupported AUTOBUT compression')
    count = struct.unpack_from('<H', raw)[0]
    out = {}
    for shape in shapes:
        for direction in range(4):
            f = 11 + 4*shape + direction
            if f >= count or 2+4*count > len(raw):
                raise ValueError('invalid frame table')
            pos = 2 + struct.unpack_from('<I', raw, 2+4*f)[0]
            flags,h,w,_,packed,decoded = struct.unpack_from('<HBHBHH', raw, pos)
            q = pos+10; end = pos+packed; mapping = None
            if not w or not h or end>len(raw) or q>end:
                raise ValueError('invalid frame header')
            if flags & 1:
                n = 16
                if flags & 4:
                    n = raw[q]; q += 1
                mapping = raw[q:q+n]; q += n
            a = raw[q:end] if flags & 2 else lcw(raw[q:end], decoded)
            if len(a) != decoded:
                raise ValueError('invalid frame data')
            pixels = []; k = 0
            while k < len(a):
                v = a[k]; k += 1
                if v == 0:
                    pixels.extend([None]*a[k]); k += 1
                else:
                    i = mapping[v] if mapping is not None else v
                    pixels.append(tuple(v*4 for v in pal[3*i:3*i+3]))
                if len(pixels)>w*h:
                    raise ValueError('frame overflow')
            if len(pixels)!=w*h:
                raise ValueError('incomplete frame')
            out[shape,direction] = [(i%w+X[direction], i//w+Y[direction], col)
                                    for i,col in enumerate(pixels) if col is not None]
    return out


def object_key(shape, block, direction):
    # Floor objects at target; a door additionally has an axis. Wall objects
    # retain the approach block/direction. Native linear wrap is preserved.
    if shape in (10,11,13,17,22,23,25,26):
        return shape, (block+OFFSETS[direction])&1023, direction%2 if shape==13 else -1
    return shape, block, direction


def svg_objects(path):
    out = {}
    for e in ET.parse(path).getroot().iter():
        a = e.attrib
        if 'data-feature-shape' not in a:
            continue
        shape = int(a['data-feature-shape'])
        if shape not in FEATURES:
            continue
        b,d = int(a['data-source-block']),int(a['data-feature-direction'])
        out.setdefault(object_key(shape,b,d),[]).append((b,d))
    return out


def shade_colors(palette, passes=2):
    """Native 52/64 gray overlay with last-index nearest-color tie breaking.

    RGB equivalence sets are conservative: the exact draw order and number of
    overlays are not reconstructed here. Never use them to invent new objects.
    """
    if len(palette) != 768 or max(palette)>63 or passes < 0:
        raise ValueError('invalid VGA palette or overlay count')
    pal = np.frombuffer(bytes(palette),dtype=np.uint8).reshape(256,3).astype(int)
    distances = ((pal[:,None,:]*52//64 - pal[None,:,:])**2).sum(axis=2)
    overlay = 255-np.argmin(distances[:,::-1],axis=1)
    rgb = [tuple(int(v)*4 for v in c) for c in pal]
    result = collections.defaultdict(set)
    for i,color in enumerate(rgb):
        result[color].add(color)
        for _ in range(passes):
            i = overlay[i]
            result[color].add(rgb[i])
    return dict(result)


def matches(im,b,d,shape,shift,templates,allowed=None):
    xx = 5+7*(b%32-shift[0]); yy = 4+6*(b//32-shift[1])
    hit=black=0; t=templates[shape,d]
    for dx,dy,col in t:
        u,v=xx+dx,yy+dy
        if not (0<=u<320 and 0<=v<200):
            return 0,0,len(t)
        a=tuple(im[v,u])
        equal = a==col if allowed is None else a in allowed.get(col,{col})
        hit += equal
        # Walkthrough text can be pure black or the native dark ink color.
        # Black is never an independent confirmation of a hidden pixel.
        black += not equal and a in ((0,0,0), (12,12,12))
    return hit,black,len(t)


def audit(archive,geometry,svg_dir,templates,allowed=None):
    with geometry.open(encoding='utf-8') as f:
        rows=list(csv.DictReader(f,delimiter='\t'))
    with zipfile.ZipFile(archive) as z:
        for row in rows:
            if row['state']!='selected':
                continue
            ref,name=row['reference'],row['map']
            shift=int(row['shift_x']),int(row['shift_y'])
            blob=z.read(ref)
            with Image.open(io.BytesIO(blob)) as image:
                a=np.array(image.convert('RGB'))
            im=a[np.floor((np.arange(200)+.5)*2.4).astype(int),:][:,np.arange(320)*2+1]
            blocks={(y+shift[1])*32+x+shift[0] for x,y in reference_cells(blob)}
            gen=svg_objects(svg_dir/(name+'.svg')); candidates={}
            for b in blocks:
                for d in range(4):
                    for shape in CHECK:
                        h,_,n=matches(im,b,d,shape,shift,templates)
                        if n and h==n:
                            candidates.setdefault(object_key(shape,b,d),[]).append((b,d))
            for k in sorted(set(gen)|set(candidates)):
                shape,b,d=k; score=''; faces=gen.get(k,candidates.get(k))
                if k in gen and k in candidates:
                    status='native-template-match'
                elif k not in gen:
                    status='reference-candidate-not-exported'
                elif shape not in CHECK:
                    status='black-shape-not-independent'
                else:
                    score=max((matches(im,b0,d0,shape,shift,templates,allowed) for b0,d0 in faces),
                              key=lambda s:(s[0]/max(1,s[2]),s[1]))
                    if allowed is not None and score[2] and score[0]==score[2]:
                        status='native-shaded-template-match'
                    else:
                        # A native alternate state of an existing door can be
                        # recognized without treating it as a new floor object.
                        alternate = None
                        if shape == 13 and allowed is not None:
                            for b0,d0 in faces:
                                if (ALTERNATE_DOOR,d0) not in templates:
                                    continue
                                candidate = matches(im,b0,d0,ALTERNATE_DOOR,shift,templates)
                                if candidate[2] and candidate[0] == candidate[2]:
                                    alternate = candidate
                                    break
                        if alternate is not None:
                            score = alternate
                            status='native-alternate-door-template-match'
                        elif score[0] and score[0]+score[1]==score[2]:
                            status='possibly-occluded'
                        else:
                            status='export-not-confirmed'
                yield dict(reference=ref,map=name,shape=shape,feature=FEATURES[shape][2],
                           block=b,x=b%32,y=b//32,direction=d,status=status,
                           matched_black_total=score,source_faces=faces)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('archive','geometry','svg_dir','extracted','report'):
        p.add_argument(name,type=Path)
    p.add_argument('--exact-only',action='store_true',help='disable overlay and alternate door matching for exported objects')
    a=p.parse_args()
    allowed=None if a.exact_only else shade_colors((a.extracted/'GENERAL/PARCH.CPS').read_bytes()[10:778])
    shapes=CHECK if a.exact_only else CHECK+(ALTERNATE_DOOR,)
    rows=list(audit(a.archive,a.geometry,a.svg_dir,load_templates(a.extracted,shapes),allowed))
    with a.report.open('w',encoding='utf-8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]),delimiter='\t',lineterminator='\n')
        w.writeheader(); w.writerows(rows)
    print(dict(collections.Counter(r['status'] for r in rows)))


if __name__=='__main__':
    main()
