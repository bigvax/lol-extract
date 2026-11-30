#!/usr/bin/env python3
"""Export provisional monster graphics without modifying decoded source frames."""
import argparse
import csv
from pathlib import Path
from PIL import Image, ImageDraw
from monster_atlas import select_frame
from monster_dedup import signature


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('source', type=Path)
    p.add_argument('output', type=Path)
    p.add_argument('--frames', choices=['best', 'all', 'sheet'], default='best')
    p.add_argument('--choices', type=Path, help='TSV: image_dir, frame')
    p.add_argument('--unique', choices=['visual', 'species', 'none'], default='visual')
    a = p.parse_args()
    if a.output.exists():
        p.error('output already exists')
    with (a.source / 'catalog.tsv').open() as f:
        rows = list(csv.DictReader(f, delimiter='\t'))
    identities = {}
    for r in rows:
        if r.get('image_dir'):
            identities.setdefault(r['image_dir'], set()).add(r['resource'])
    groups = sorted(identities)
    choices = {}
    if a.choices:
        with a.choices.open() as f:
            for r in csv.DictReader(f, delimiter='\t'):
                if r['frame'].strip():
                    choices[r['image_dir']] = int(r['frame'])
    jobs = []
    for group in groups:
        base = a.source / group
        for folder in [base] + sorted(base.glob('variant-*')):
            if not folder.is_dir():
                continue
            key = folder.relative_to(a.source).as_posix()
            frames = [(i, select_frame(folder, str(i))) for i in range(16)]
            frames = [(i, c[1]) for i, c in frames if c is not None]
            if not frames:
                continue
            mode = str(choices[key]) if key in choices else 'best'
            selected = select_frame(folder, mode)
            if key in choices and (selected is None or not selected[2]):
                p.error(f'invalid or empty selected frame: {key}: {mode}')
            jobs.append((key, frames, selected))
    unknown = set(choices) - {j[0] for j in jobs}
    if unknown:
        p.error('unknown choice keys: ' + ', '.join(sorted(unknown)))
    canonical = {}
    aliases = []
    retained = []
    for key, frames, selected in jobs:
        group = key.rsplit('/variant-', 1)[0]
        identity = tuple(sorted(identities[group]))
        # Explicit choices must not be silently discarded.
        choice = choices.get(key)
        if a.unique == 'visual':
            fingerprint = (identity, signature(a.source / key)[0], choice)
        elif a.unique == 'species':
            fingerprint = (identity, choice)
        else:
            fingerprint = key
        target = canonical.setdefault(fingerprint, key)
        aliases.append((key, target))
        if target == key:
            retained.append((key, frames, selected))
    a.output.mkdir(parents=True)
    with (a.output / 'monster-aliases.tsv').open('w', newline='') as f:
        writer = csv.writer(f, delimiter='\t')
        writer.writerow(['image_dir', 'canonical_dir'])
        writer.writerows(aliases)
    jobs = retained
    with (a.output / 'monster-frames.tsv').open('w', newline='') as f:
        report = csv.writer(f, delimiter='\t')
        report.writerow(['image_dir', 'frame'])
        for key, frames, selected in jobs:
            dest = a.output / key
            dest.mkdir(parents=True)
            report.writerow([key, selected[0] if selected else ''])
            if a.frames == 'best':
                if selected:
                    selected[1].save(dest / 'best.webp', lossless=True, method=6)
            elif a.frames == 'all':
                for i, im in frames:
                    im.save(dest / f'{i:02}.webp', lossless=True, method=6)
            else:
                w = max(im.width for _, im in frames) + 12
                h = max(im.height for _, im in frames) + 26
                sheet = Image.new('RGBA', (4*w, 4*h))
                draw = ImageDraw.Draw(sheet)
                for i, im in frames:
                    x, y = i%4*w, i//4*h
                    sheet.alpha_composite(im, (x+(w-im.width)//2, y+4))
                    draw.text((x+4,y+h-18), f'{i:02}', fill='black', stroke_width=1, stroke_fill='white')
                sheet.save(dest / 'sheet.webp', lossless=True, method=6)
    print(f'{len(jobs)} sets exported, {len(aliases)-len(jobs)} aliases; provisional colours')

if __name__ == '__main__':
    main()
