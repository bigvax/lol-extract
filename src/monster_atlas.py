#!/usr/bin/env python3
"""Create a contact sheet of exported monster sets (provisional colours)."""
import argparse
import csv
from pathlib import Path
from PIL import Image, ImageDraw
from monster_dedup import signature

def select_frame(folder, mode):
    candidates = []
    for j in range(16):
        path = folder / f'frame-{j}.png'
        if not path.is_file():
            continue
        with Image.open(path) as src:
            im = src.convert('RGBA')
        alpha = im.getchannel('A')
        count = sum(alpha.histogram()[1:])
        bbox = alpha.getbbox()
        area = (bbox[2]-bbox[0])*(bbox[3]-bbox[1]) if bbox else 0
        candidates.append((j, im, count, count/area if area else 0))
    if mode.isdigit():
        return next((c for c in candidates if c[0] == int(mode)), None)
    visible = [c for c in candidates if c[2]]
    if not visible:
        return None
    if mode == 'first':
        return visible[0]
    peak = max(c[2] for c in visible)
    # Within 5% of the largest silhouette, prefer earlier frames.
    return min((c for c in visible if c[2] >= peak*0.95), key=lambda c: (c[0], -c[3]))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('exported', type=Path)
    p.add_argument('output', type=Path)
    p.add_argument('--frame', default='best', choices=['best', 'first'] + [str(i) for i in range(16)])
    p.add_argument('--report', type=Path, help='optional TSV of selected frames')
    p.add_argument('--unique', choices=['species', 'visual', 'none'], default='visual')
    a = p.parse_args()
    report = []
    with (a.exported / 'catalog.tsv').open(encoding='utf-8') as f:
        rows = list(csv.DictReader(f, delimiter='\t'))
    groups = {}
    for row in rows:
        if row.get('image_dir'):
            groups.setdefault(row['image_dir'], []).append(row)
    if not groups:
        p.error('no exported sets')
    original = groups
    groups = {}
    canonical = {}
    for folder, records in original.items():
        identity = tuple(sorted({r['resource'] for r in records}))
        key = (identity, signature(a.exported / folder)[0]) if a.unique == 'visual' else identity if a.unique == 'species' else folder
        target = canonical.setdefault(key, folder)
        groups.setdefault(target, []).extend(records)
    if a.unique == 'none':
        # Catalog may reference a shared directory from multiple levels.
        groups = {f'{folder}::{i}': [r] for folder, records in original.items() for i, r in enumerate(records)}
    cols, w, h = 5, 220, 170
    sheet = Image.new('RGB', (cols*w, ((len(groups)+cols-1)//cols)*h), '#e8e5df')
    draw = ImageDraw.Draw(sheet)
    for i, (folder, records) in enumerate(groups.items()):
        x, y = i%cols*w, i//cols*h
        folder = folder.split("::", 1)[0]
        selected = select_frame(a.exported / folder, a.frame)
        draw.rectangle((x+4,y+4,x+w-5,y+h-5), fill='#f8f7f3', outline='#bbb8b0')
        if selected is not None:
            j, im, count, density = selected
            report.append((folder, j, count, f'{density:.4f}', ';'.join(sorted({r['level'] for r in records}))))
            im.thumbnail((200,112), Image.Resampling.NEAREST)
            sheet.paste(im,(x+(w-im.width)//2,y+8+(112-im.height)//2),im)
            draw.text((x+9,y+9), f'#{j}', fill='black')
        else:
            report.append((folder, '', 0, '0', ';'.join(sorted({r['level'] for r in records}))))
            draw.text((x+9,y+50), 'No visible frame', fill='black')
        draw.text((x+9,y+124), records[0]['resource'], fill='black')
        draw.text((x+9,y+138), folder, fill='black')
        draw.text((x+9,y+152), f"{records[0]['palette']} | refs: {len(records)}", fill='black')
    sheet.save(a.output)
    if a.report:
        with a.report.open('w', encoding='utf-8', newline='') as f:
            writer = csv.writer(f, delimiter='\t')
            writer.writerow(['image_dir', 'frame', 'visible_pixels', 'bbox_fill', 'levels'])
            writer.writerows(report)
    print(f'{len(groups)} sets, {sum(map(len, groups.values()))} references')

if __name__ == '__main__':
    main()
