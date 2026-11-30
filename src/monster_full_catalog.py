#!/usr/bin/env python3
"""Combine game-derived and empirical reference graphics without conflating them."""
import argparse
import csv
import re
import shutil
import tempfile
from pathlib import Path
from PIL import Image, ImageChops

HERE = Path(__file__).resolve().parent
FIELDS = ('kind', 'resource', 'archive', 'level', 'profile', 'variant',
          'equipment', 'name_en', 'name_ru', 'name_source', 'name_scope',
          'palette', 'status', 'frames', 'frames_0_15', 'frames_17_plus',
          'reference_exact_frames', 'image_dir')


def read(path):
    with path.open(encoding='utf-8', newline='') as f:
        return list(csv.DictReader(f, delimiter='\t'))


def write(path, fields, rows):
    with path.open('w', encoding='utf-8', newline='') as f:
        w = csv.DictWriter(f, fieldnames=fields, delimiter='\t', lineterminator='\n')
        w.writeheader()
        w.writerows(rows)


def component(s):
    if not re.fullmatch(r'[A-Za-z0-9_-]+', s):
        raise ValueError(f'invalid directory component: {s!r}')
    return s


def inside(root, relative):
    p = (root / relative).resolve()
    if not p.is_relative_to(root.resolve()) or not p.is_dir():
        raise ValueError(f'invalid input directory: {p}')
    return p


def identity(resource):
    if not re.fullmatch(r'[A-Z0-9_]+\.SHP', resource):
        raise ValueError(f'invalid resource: {resource!r}')
    return resource[:-4].lower()


def frame_files(folder):
    files = {}
    for path in folder.glob('frame-*.png'):
        match = re.fullmatch(r'frame-(\d+)\.png', path.name)
        if not match:
            raise ValueError(f'invalid frame filename: {path}')
        i = int(match[1])
        if i in files:
            raise ValueError(f'duplicate frame index: {folder}/{i}')
        files[i] = path
    if not files:
        raise ValueError(f'no PNG frames: {folder}')
    return files


def copy_frames(folder, dest, verify=True):
    files = frame_files(folder)
    dest.mkdir(parents=True)
    for i, src in sorted(files.items()):
        # Preserve encoded files as-is when present. Composed equipment has
        # PNG only; encode its WebP losslessly without rescaling.
        out = dest / f'frame-{i:02d}.png'
        shutil.copyfile(src, out)
        webp = src.with_suffix('.webp')
        target = out.with_suffix('.webp')
        if webp.is_file():
            shutil.copyfile(webp, target)
        else:
            with Image.open(src) as im:
                im.convert('RGBA').save(target, lossless=True, method=6, exact=True)
        if verify:
            with Image.open(out) as a, Image.open(target) as b:
                a, b = a.convert('RGBA'), b.convert('RGBA')
                # Hidden RGB is not visible and WebP may normalize it.
                if a.size != b.size or ImageChops.difference(a.getchannel('A'), b.getchannel('A')).getbbox():
                    raise ValueError(f'PNG/WebP alpha mismatch: {out}')
                diff = ImageChops.difference(a.convert('RGB'), b.convert('RGB'))
                mask = a.getchannel('A').point(lambda x: 255 if x else 0)
                if any(ImageChops.multiply(ch, mask).getbbox() for ch in diff.split()):
                    raise ValueError(f'PNG/WebP visible RGB mismatch: {out}')
    return len(files), sum(i < 16 for i in files), sum(i >= 17 for i in files)


def assemble(game, references, equipment, names, stage):
    lookup = {}
    for r in read(names):
        key = r['resource'], r['profile']
        if key in lookup:
            raise ValueError(f'duplicate name: {key}')
        lookup[key] = r
    rows = []
    def add(kind, r, src, dst, profile='', variant='', equip='', exact=''):
        resource = Path(r['resource']).name
        identity(resource)
        name = lookup.get((resource, profile)) or lookup.get((resource, ''), {})
        counts = copy_frames(src, stage/dst)
        rows.append(dict(kind=kind, resource=resource, archive=r.get('archive',''),
                         level=r.get('level',''), profile=profile, variant=variant,
                         equipment=equip, name_en=name.get('name_en',''),
                         name_ru=name.get('name_ru',''), name_source=name.get('name_source',''),
                         name_scope=('reference-profile' if name.get('profile') else 'resource-family' if name else 'unresolved'),
                         palette=r['palette'], status=r['status'], frames=counts[0],
                         frames_0_15=counts[1], frames_17_plus=counts[2],
                         reference_exact_frames=exact, image_dir=dst.as_posix()))
    game_rows = read(game/'catalog.tsv')
    for r in game_rows:
        if not r['image_dir']:
            raise ValueError(f'unresolved game export: {r}')
        src = inside(game, r['image_dir'])
        dest = Path('game') / identity(r['resource']) / component(r['level'])
        add('game-base-and-layers', r, src, dest/'base', variant='0')
        if (src/'frames.tsv').is_file():
            shutil.copyfile(src/'frames.tsv', stage/dest/'base'/'source-frames.tsv')
        for folder in sorted(src.glob('variant-*')):
            if not folder.is_dir():
                continue
            v = re.fullmatch(r'variant-([1-7])', folder.name)
            if not v:
                raise ValueError(f'invalid variant: {folder}')
            add('game-recolor', r, folder, dest/folder.name, variant=v[1])
    if equipment:
        for r in read(equipment/'catalog.tsv'):
            src = inside(equipment, r['image_dir'])
            m = re.fullmatch(r'equipment-([1-9][0-9]*(?:-[1-9][0-9]*)*)(?:-variant-([1-7])|(-unknown-variant))?', src.name)
            if not m:
                raise ValueError(f'invalid equipment folder: {src}')
            dest = Path('game') / identity(r['resource']) / component(r['level']) / src.name
            add('game-equipment-provisional', r, src, dest, variant=m[2] or ('unknown' if m[3] else '0'), equip=m[1])
        audit = equipment/'equipment-audit.tsv'
        if audit.exists():
            shutil.copyfile(audit, stage/'equipment-audit.tsv')
    ref_rows = read(references/'catalog.tsv')
    for r in ref_rows:
        profile = component(r['profile'])
        ref = dict(r, archive=Path(r['resource']).parent.as_posix())
        add('reference-empirical', ref, inside(references, profile), Path('reference')/profile,
            profile=profile, variant=r['variant'], exact=r['exact_frames'])
    (stage/'reference').mkdir(exist_ok=True)
    for n in ('catalog.tsv', 'reference-audit.tsv', 'profiles.json', 'skipped-profiles.tsv'):
        if (references/n).is_file():
            shutil.copyfile(references/n, stage/'reference'/n)
    write(stage/'catalog.tsv', FIELDS, rows)
    shutil.copyfile(names, stage/'names.tsv')
    inventory = []
    for resource in sorted({r['resource'] for r in rows}):
        rr = [r for r in rows if r['resource'] == resource]
        gg = [r for r in rr if r['kind']=='game-base-and-layers']
        refs = [r for r in rr if r['kind']=='reference-empirical']
        n = lookup.get((resource,''), {})
        inventory.append(dict(resource=resource,name_en=n.get('name_en',''),name_ru=n.get('name_ru',''),
                              name_source=n.get('name_source',''),
                              levels=';'.join(sorted({r['level'] for r in gg},key=lambda s:int(s[5:]))),
                              reference_profiles=';'.join(r['profile'] for r in refs),
                              game_sets=sum(r['kind']!='reference-empirical' for r in rr),
                              reference_status='present' if refs else 'absent'))
    write(stage/'resources.tsv', list(inventory[0]), inventory)
    print(f'{len(inventory)} resources; {len(rows)} sets; {sum(r["frames"] for r in rows)} PNG/WebP pairs')


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('game', type=Path, help='lol-monsters output')
    p.add_argument('references', type=Path, help='monster_reference_export.py output')
    p.add_argument('output', type=Path)
    p.add_argument('--equipment', type=Path, help='optional monster_compose.py output without --include-base')
    p.add_argument('--names', type=Path, default=HERE/'monster-names-cluebook.tsv')
    a = p.parse_args()
    output = a.output.resolve()
    if output.exists():
        p.error('output exists')
    output.parent.mkdir(parents=True, exist_ok=True)
    try:
        with tempfile.TemporaryDirectory(prefix='.lol-full-', dir=output.parent) as tmp:
            stage = Path(tmp)/'output'
            stage.mkdir()
            assemble(a.game, a.references, a.equipment, a.names, stage)
            stage.rename(output)
    except (OSError, ValueError, KeyError) as e:
        p.exit(1, f'error: {e}\n')


if __name__ == '__main__':
    main()
