#!/usr/bin/env python3
"""Fit fixed empirical atlas profiles using catalog palettes, 8 recolors,
neutral or literal background, brightness 256/224, and same-index layers.
Rank silhouette errors first, then absolute RGBA error. Never copy pixels.
"""
import argparse,csv,hashlib,json,subprocess,tempfile,zipfile
from pathlib import Path
import numpy as np
from PIL import Image
from monster_background_compare import ALIASES
from monster_background_audit import recolor
from monster_residual_palette_audit import read_frame,tiles
from monster_reference_export import prepare_palette

def digest(p): return hashlib.sha256(p.read_bytes()).hexdigest()

def search(root,probe,shp,palettes,ref):
    best=None
    with tempfile.TemporaryDirectory(prefix='lol-profile-search-') as tmp:
        d=Path(tmp)/'frames'
        subprocess.run([str(probe),str(root/shp),str(root/palettes[0]),str(d)],check=True,stdout=subprocess.DEVNULL)
        d/= 'diagnostic'
        base=[read_frame(d,i) for i in range(16)]
        if any(x is None for x in base): raise ValueError('missing base frame')
        shape=base[0][0].shape
        targets=tiles(ref,shape)
        if len(targets)!=16: raise ValueError('expected 16 cells')
        geometry=[]
        for i,((bm,bi),target) in enumerate(zip(base,targets)):
            tm=target[:,:,3]>0
            choices=[]
            for slot in range(4):
                lm,li=np.zeros(shape,bool),np.zeros(shape,np.uint8)
                if slot:
                    frame=read_frame(d,17+16*(slot-1)+i)
                    if frame is None or frame[0].shape!=shape or not frame[0].any(): continue
                    lm,li=frame
                m=bm|lm; common=m&tm
                mask_error=int((tm&~m).sum()+(m&~tm).sum())
                choices.append((slot,mask_error,bi[common],lm[common],li[common],target[common].astype(np.int16)))
            low=min(c[1] for c in choices)
            geometry.append([c for c in choices if c[1]==low])
        luts={}
        for v in range(8): luts.setdefault(recolor(d,v).tobytes(),v)
        groups={}
        for pal in palettes: groups.setdefault(digest(root/pal),pal)
        for pal in groups.values():
            for brightness in (256,224):
                rgba=prepare_palette(root/pal,{'brightness_factor':brightness}).astype(np.int16)
                for lutbytes,v in luts.items():
                    for bg in (False,True):
                        lut=np.frombuffer(lutbytes,np.uint8).copy()
                        if bg: lut[lut==255]=0
                        layers={}; total_mask=total_err=total_bad=exact=0
                        for i,choices in enumerate(geometry):
                            scores=[]
                            for slot,mask,bi,lm,li,t in choices:
                                mapped=lut[bi].copy();mapped[lm]=li[lm]
                                diff=np.abs(rgba[mapped]-t)
                                scores.append((mask,int(diff.sum()),int(np.any(diff,axis=1).sum()),slot))
                            mask,err,bad,slot=min(scores)
                            total_mask+=mask;total_err+=err;total_bad+=bad;exact+=int(mask+bad==0)
                            if slot: layers[str(i)]={'frame':17+16*(slot-1)+i,'dx':0,'dy':0}
                        rank=(total_mask,total_err,total_bad,len(layers),v,int(bg),-brightness,pal)
                        if best is None or rank<best[0]:
                            profile={'shp':shp,'palette':pal,'shp_sha256':digest(root/shp),'palette_sha256':digest(root/pal),'brightness_factor':brightness,'background_zero':bg,'variant':v,'layers':layers}
                            best=rank,profile,exact
    return best

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('extracted','catalog','references','base_profiles','output'): p.add_argument(k,type=Path)
    p.add_argument('--probe',type=Path,default=Path(__file__).resolve().parent/'lol-monster-probe')
    a=p.parse_args();root=a.extracted.resolve();config=json.loads(a.base_profiles.read_text());profiles=config['profiles']
    with a.catalog.open() as f: rows=list(csv.DictReader(f,delimiter='\t'))
    with zipfile.ZipFile(a.references) as z:
        for filename in sorted(z.namelist()):
            if not filename.lower().endswith('.png'): continue
            name=Path(filename).stem
            if name in profiles: continue
            resource=ALIASES.get(name,name).upper()+'.SHP'; candidates={}
            for r in rows:
                if r['resource']==resource:
                    shp=r['archive']+'/'+resource;pal=r['palette'].split(';')[0]
                    if (root/shp).is_file() and (root/pal).is_file(): candidates.setdefault(shp,[]).append(pal)
            with Image.open(z.open(filename)) as im: ref=np.array(im.convert('RGBA'))
            best=None
            for shp,pals in candidates.items():
                try: result=search(root,a.probe.resolve(),shp,pals,ref)
                except ValueError as e:
                    print(f'{name}: skipped {shp}: {e}',flush=True);continue
                if result and (best is None or result[0]<best[0]): best=result
            if best is None: print(f'{name}: no candidate',flush=True);continue
            rank,profile,exact=best
            profile['fit_method']='catalog palette, fixed variant/brightness/background, same-index unshifted layer'
            profiles[name]=profile
            print(f'{name}: exact={exact}/16 mask_error={rank[0]} rgba_error={rank[1]} {profile["palette"]} v={profile["variant"]} bg={int(profile["background_zero"])} layers={len(profile["layers"])}',flush=True)
    config['scope']='Empirical first 16 cells of reference atlases; not runtime rendering. Includes approximate profiles. Verified floppy resource hashes only.'
    a.output.write_text(json.dumps(config,indent=2)+'\n')

if __name__=='__main__': main()
