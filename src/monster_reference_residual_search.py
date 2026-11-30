#!/usr/bin/env python3
"""Search native VGA palettes and uniform alpha for approximate atlas profiles.
Fixed frame geometry, variants, and background mode; no pixel patches or copied
reference colors. Fits are empirical, not a claim about runtime game settings.
"""
import argparse
import csv
import hashlib
import json
import re
import subprocess
import tempfile
import zipfile
from pathlib import Path

import numpy as np
from PIL import Image

from monster_reference_export import checked_input, prepare_palette
from monster_background_audit import recolor
from monster_residual_palette_audit import read_frame, tiles


def palette_order(name):
    m = re.fullmatch(r'level-palettes/LEVEL(\d+)\.PAL', name)
    return (0, int(m[1]), name) if m else (1, 0, name)


def native_palettes(root):
    groups = {}
    for path in sorted(root.rglob('*')):
        if path.is_file() and path.suffix.upper() in ('.PAL', '.COL'):
            data = path.read_bytes()
            if len(data) == 768 and max(data) <= 63:
                groups.setdefault(data, []).append(path.relative_to(root).as_posix())
    return {data: sorted(paths, key=palette_order) for data, paths in groups.items()}


def search(root, probe, profiles, reference, report):
    palettes = native_palettes(root)
    with zipfile.ZipFile(reference) as z, report.open('w', newline='') as f:
        writer = csv.writer(f, delimiter='\t', lineterminator='\n')
        writer.writerow(['profile', 'palette', 'brightness_factor', 'alpha', 'common_pixels',
                         'rgba_mismatch', 'rgba_absolute_error', 'mask_missing', 'mask_extra', 'selected'])
        for name, p in profiles.items():
            if p.get('reference_fit', {}).get('exact_frames') == 16:
                continue
            # This search deliberately models only simple profiles with no layers or overrides.
            if any(p.get(k) for k in ('layers', 'variant_ranges', 'rgba_overrides')):
                raise ValueError(f'{name}: unsupported complex approximate profile')
            shp = checked_input(root, p['shp'], p['shp_sha256'])
            pal = checked_input(root, p['palette'], p['palette_sha256'])
            with tempfile.TemporaryDirectory(prefix='lol-residual-search-') as tmp:
                d = Path(tmp)/'frames'
                subprocess.run([str(probe), str(shp), str(pal), str(d)], check=True, stdout=subprocess.DEVNULL)
                d /= 'diagnostic'
                lut = recolor(d, p['variant'])
                if p['background_zero']:
                    lut[lut == 255] = 0
                frames = [read_frame(d, i) for i in range(16)]
                if any(frame is None for frame in frames):
                    raise ValueError(f'{name}: missing base frame')
                with Image.open(z.open(name+'.png')) as im:
                    targets = tiles(np.array(im.convert('RGBA')), frames[0][0].shape)
                if len(targets) != 16:
                    raise ValueError(f'{name}: missing reference cells')
                idxs, rgba, missing, extra = [], [], 0, 0
                for (mask, idx), target in zip(frames, targets):
                    tm = target[:,:,3] > 0
                    common = mask & tm
                    missing += int((tm & ~mask).sum())
                    extra += int((mask & ~tm).sum())
                    idxs.append(lut[idx[common]])
                    rgba.append(target[common])
                idxs = np.concatenate(idxs)
                rgba = np.concatenate(rgba).astype(np.int16)
                # Use frequency counts, not individual pixels, for candidate scoring.
                pairs, counts = np.unique(np.column_stack((idxs, rgba)), axis=0, return_counts=True)
                results = []
                for data, aliases in palettes.items():
                    path = p['palette'] if p['palette'] in aliases else aliases[0]
                    for brightness in (256,224):
                        for alpha in (255,204):
                            candidate = {'brightness_factor':brightness, 'alpha':alpha}
                            table = prepare_palette(root/path, candidate).astype(np.int16)
                            diff = np.abs(table[pairs[:,0]]-pairs[:,1:])
                            bad = int(counts[np.any(diff, axis=1)].sum())
                            err = int((diff.sum(axis=1)*counts).sum())
                            changed = (path,brightness,alpha) != (p['palette'],p['brightness_factor'],p.get('alpha',255))
                            rank = (bad,err,changed,palette_order(path),-brightness,-alpha)
                            results.append((rank,path,brightness,alpha,hashlib.sha256(data).hexdigest()))
                best = min(results)
                for result in sorted(results):
                    rank,path,brightness,alpha,_ = result
                    writer.writerow([name,path,brightness,alpha,len(idxs),rank[0],rank[1],missing,extra,int(result == best)])
                rank,path,brightness,alpha,digest = best
                p.update(palette=path,palette_sha256=digest,brightness_factor=brightness,
                         fit_method='all native VGA palettes, uniform alpha, fixed geometry and recolor')
                if alpha == 255:
                    p.pop('alpha',None)
                else:
                    p['alpha'] = alpha
                p.pop('reference_fit',None)  # Recompute with actual exported files.
                print(f'{name}: {path}, brightness={brightness}, alpha={alpha}, RGBA mismatches={rank[0]}, missing={missing}, extra={extra}', flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for arg in ('extracted','profiles','references','output','report'):
        p.add_argument(arg, type=Path)
    p.add_argument('--probe', type=Path, default=Path(__file__).resolve().parent/'lol-monster-probe')
    a = p.parse_args()
    config = json.loads(a.profiles.read_text())
    search(a.extracted.resolve(),a.probe.resolve(),config['profiles'],a.references,a.report)
    a.output.write_text(json.dumps(config,indent=2)+'\n')


if __name__ == '__main__':
    main()
