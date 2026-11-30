#!/usr/bin/env python3
"""Unit test native frame numbering, image validation and distinct namespaces."""
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from PIL import Image
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from monster_full_catalog import assemble, read, write, copy_frames

with TemporaryDirectory() as t:
    t = Path(t)
    game = t/'game'; refs = t/'refs'; stage = t/'out'
    base = game/'LEVEL1/GUARD'; reference = refs/'guard'
    for p in (base, base/'variant-1', reference, stage): p.mkdir(parents=True, exist_ok=True)
    im = Image.new('RGBA', (3, 2), (1, 2, 3, 127))
    for p in (base, base/'variant-1', reference):
        im.save(p/'frame-0.png')
    im.save(base/'frame-17.png')
    (base/'frames.tsv').write_text('frame\tprovisional_role\n17\tadditional-layer\n')
    g = dict(resource='GUARD.SHP', archive='CHAPTER1', level='LEVEL1', palette='test', status='provisional', image_dir='LEVEL1/GUARD')
    write(game/'catalog.tsv', list(g), [g])
    r = dict(profile='guard', resource='CHAPTER1/GUARD.SHP', palette='test', status='exact', variant='0', exact_frames='1')
    write(refs/'catalog.tsv', list(r), [r])
    n = dict(resource='GUARD.SHP', profile='', name_en='Keep Guard', name_ru='Guard RU', name_source='fixture')
    write(t/'names.tsv', list(n), [n])
    assemble(game, refs, None, t/'names.tsv', stage)
    rows = read(stage/'catalog.tsv')
    assert len(rows) == 3 and len(read(stage/'resources.tsv')) == 1
    assert rows[0]['frames_17_plus'] == '1' and rows[0]['frames'] == '2'
    assert rows[2]['kind'] == 'reference-empirical' and rows[2]['reference_exact_frames'] == '1'
    assert rows[1]['reference_exact_frames'] == '' and rows[1]['name_scope'] == 'resource-family'
    assert (stage/'game/guard/LEVEL1/base/source-frames.tsv').exists()
    assert (stage/'reference/guard/frame-00.png').read_bytes() == (reference/'frame-0.png').read_bytes()
    im = Image.new('RGBA', (3, 2), (4, 2, 3, 127))
    im.save(reference/'frame-0.webp', lossless=True)
    try:
        copy_frames(reference, t/'bad')
    except ValueError as e:
        assert 'RGB mismatch' in str(e)
    else:
        raise AssertionError('mismatched WebP accepted')
print('Full catalog tests passed')
