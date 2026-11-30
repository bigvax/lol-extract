#!/usr/bin/env python3
"""Bound RGB error removable by background-dependent PlotType37 pixels.

Use exact silhouette matches and fixed configurations from the lighting search.
Models normal VGA base monster frames (not level 22 or equipment). Every
special pixel is optimistically allowed an independent background colour.
This is a lower bound, not a reconstructed game scene.
"""
import argparse
import csv
import zipfile
from pathlib import Path
import numpy as np
from PIL import Image


def plot37(cmd, background, fading, background_fading):
    value = background_fading[background] if cmd == 255 else fading[cmd]
    return value if value else background


def plot52(cmd, background, table1, table2):
    slot = int(table1[cmd])
    return cmd if slot & 128 else table2[slot, background]


def level_overlay(pal, color, weight, light):
    result = np.arange(256, dtype=np.uint8)
    if light == 7:
        return result
    factor = (max(0, 100 - light * weight) * 255 // 100) >> 1
    for c in range(1, 128):
        target = pal[c] - ((pal[c] - pal[color]) * factor >> 7)
        distances = ((pal[1:128] - target) ** 2).sum(axis=1)
        distances[c-1] = 32768
        exact = np.flatnonzero(distances == 0)
        result[c] = 1 + (exact[0] if len(exact) else np.flatnonzero(distances == distances.min())[-1])
    return result


def recolor(d, variant):
    lut = np.arange(256, dtype=np.uint8)
    size, data = d / 'matrix-size.txt', d / 'matrix.bin'
    if not size.exists() and not data.exists():
        return lut  # SHP has no frame 16; no color matrix.
    width, height = map(int, size.read_text().split())
    matrix = np.frombuffer(data.read_bytes(), dtype=np.uint8).reshape(height, width)
    if 0 < variant < min(width, 8):
        seen = set()
        for row in matrix[:64]:
            c = int(row[0])
            if c not in seen and row[variant]:
                lut[c] = row[variant]
            seen.add(c)
    return lut


def audit(a):
    lighting = {r['level']: r for r in csv.DictReader((a.resources/'level-palettes/lighting.tsv').open(), delimiter='\t')}
    configs = [r for r in csv.DictReader(a.lighting.open(), delimiter='\t') if r['rank'] == '1']
    with zipfile.ZipFile(a.references) as z, a.output.open('w', newline='') as out:
        w = csv.writer(out, delimiter='\t', lineterminator='\n')
        w.writerow(['reference','level','variant','frames','pixels','index0','index255','background_dependent_pixels','baseline_rgb_mae','optimistic_rgb_mae','ordinary_pixels_rgb_mae','special_error_share_pct','best_uniform_background_index','uniform_background_rgb_mae'])
        for r in configs:
            name, level = r['reference'], r['level']
            if level == 'LEVEL22':
                raise ValueError('level 22 uses a different plot path')
            d = a.probe / ('AMAZON' if name == 'amazonq' else name.upper()) / 'diagnostic'
            variant, light, brightness = (int(r[k]) for k in ('variant','light','brightness'))
            pal = np.frombuffer((a.resources/'level-palettes'/f'{level}.PAL').read_bytes(), dtype=np.uint8).reshape(256,3).astype(np.int32)
            color, weight = (int(lighting[level][k]) for k in ('special_color','weight'))
            fade = level_overlay(pal, color, weight, light)
            bgfade = level_overlay(pal, color, weight, 4)
            display = pal.copy(); display[:128] = display[:128]*(8-brightness)//8
            scale = r['scale']
            rgb = display*4 if scale == 'shift2' else display*255//63 if scale == 'full255' else (display<<2)|(display&3)
            lut = recolor(d, variant)
            # The 256 possible destination indices determine the set of possible output colours.
            possibilities = {c: np.unique([plot37(c,b,fade,bgfade) for b in range(256)]) for c in range(256)}
            ref = np.asarray(Image.open(z.open(name+'.png')).convert('RGBA'))
            best = {}
            for i in range(16):
                im = np.asarray(Image.open(d/f'raw-{i}.png').convert('RGBA'))
                h, width = im.shape[:2]; mask = im[:,:,3]>0
                if not mask.any() or ref.shape[1]%width or ref.shape[0]%h: continue
                idx = np.frombuffer((d/f'indices-{i}.bin').read_bytes(),dtype=np.uint8).reshape(h,width)
                commands = lut[idx[mask]]
                for cell in range(min(16,ref.shape[1]//width*(ref.shape[0]//h))):
                    x=cell%(ref.shape[1]//width)*width; y=cell//(ref.shape[1]//width)*h
                    tile=ref[y:y+h,x:x+width]
                    if not np.array_equal(mask,tile[:,:,3]>0):continue
                    target=tile[mask,:3].astype(np.int32)
                    errors=np.abs(rgb[fade[commands]]-target).sum(axis=1)
                    special=(commands==255)|(fade[commands]==0)
                    total=int(errors.sum()); ordinary=int(errors[~special].sum())
                    optimistic=ordinary
                    for c in np.unique(commands[special]):
                        t=target[commands==c]
                        optimistic+=int(np.abs(t[:,None,:]-rgb[possibilities[int(c)]][None,:,:]).sum(axis=2).min(axis=1).sum())
                    # One shared background index is a stronger, reproducible hypothesis.
                    uniform = np.full(256, ordinary, dtype=np.int64)
                    for c in np.unique(commands[special]):
                        colors, counts = np.unique(target[commands==c], axis=0, return_counts=True)
                        output = rgb[[plot37(int(c),b,fade,bgfade) for b in range(256)]]
                        uniform += (np.abs(colors[:,None,:]-output[None,:,:]).sum(axis=2)*counts[:,None]).sum(axis=0)
                    row=(total,optimistic,len(commands),int((commands==0).sum()),int((commands==255).sum()),int(special.sum()),ordinary,uniform)
                    if cell not in best or total<best[cell][0]:best[cell]=row
            if not best:raise ValueError(f'no exact matches: {name}')
            total,optimistic,n,zero,sentinel,dependent,ordinary,uniform=map(sum,zip(*best.values()))
            bg = int(np.argmin(uniform))
            w.writerow([name,level,variant,len(best),n,zero,sentinel,dependent,f'{total/(3*n):.6f}',f'{optimistic/(3*n):.6f}',f'{ordinary/(3*(n-dependent)):.6f}' if n>dependent else '',f'{100*(total-ordinary)/total:.6f}' if total else '0',bg,f'{uniform[bg]/(3*n):.6f}'])
    print(f'Audited {len(configs)} fixed configurations')


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for key in ('probe','resources','references','lighting','output'):p.add_argument(key,type=Path)
    audit(p.parse_args())


if __name__=='__main__':main()
