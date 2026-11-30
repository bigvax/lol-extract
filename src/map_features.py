#!/usr/bin/env python3
"""Static automap faces, using original DOS legend IDs; no script simulation."""
from collections import Counter, defaultdict

# ScummVM kLoLLegendDataDOS, resolved against LANDS global string tables.
# Legacy glyph names are retained in the feature table; map_render uses native-inspired vectors.
FEATURES = {
    14: (0x4207, 'Ниша', 'Niche', 'N'),
    25: (0x4208, 'Лестница вверх', 'Stairs Up', '↑'),
    26: (0x4209, 'Лестница вниз', 'Stairs Down', '↓'),
    13: (0x420A, 'Дверь', 'Door', 'D'),
    10: (0x420B, 'Плита', 'Plate', 'P'),
    11: (0x420C, 'Яма', 'Pit', '▽'),
    15: (0x420D, 'Кнопка/рычаг', 'Button/lever', 'B'),
    22: (0x420E, 'Секретная стена', 'Secret Wall', 'S'),
    23: (0x420F, 'Вращающаяся площадка', 'Spin Square', '↻'),
    17: (0x4210, 'Телепортер', 'Teleporter', 'T'),
    18: (0x4251, 'Сундук', 'Chest', 'C'),
}
DELTAS = ((0,-1),(1,0),(0,1),(-1,0))
OFFSETS = (-32,1,32,-1)
DIRS = ('north','east','south','west')


def wall_lookup(data):
    return {r['id']:r for r in data.get('wall_table',{}).get('records',[])}


def visible_faces(data, *, extra_sources=(), object_overrides=False):
    """DrawMapPage reads the *opposite face of the target block*.

    The DOS engine linear index wraps at 1024, including row ends. Keep
    these references for audit, never draw a connection across the canvas.
    """
    cells = data['cells']; lookup = wall_lookup(data)
    extra_sources = set(extra_sources)
    overrides = {(o['source'],o['direction']):o for o in data.get('object_preview',{}).get('faces',())} if object_overrides else {}
    for cell in cells:
        if cell['automap_class'] != 'candidate' and cell['block'] not in extra_sources:
            continue
        b = cell['block']
        for direction, (dx,dy) in enumerate(DELTAS):
            target = (b + OFFSETS[direction]) & 1023
            inside = 0 <= cell['x']+dx < 32 and 0 <= cell['y']+dy < 32
            w = cells[target]['walls'][direction ^ 2]
            r = lookup.get(w)
            override = overrides.get((b,direction))
            if r is None:
                if override is None:
                    continue  # unknown source already remains in the raw JSON
                # Only the validated display record is used here. No local
                # WLL record is manufactured, and raw diagnostics stay intact.
                r = dict(automap_shape=override['shape'],automap=override['automap'],
                         wall_flags=override['wall_flags'],special_type=override['special_type'])
            shape = override['shape'] if override is not None else r['automap_shape']
            inner = inside and cells[target]['automap_class']=='candidate'
            blocked = bool(r['wall_flags'] & 1)
            if shape == 31 and not (inner and blocked):
                continue
            yield dict(block=b, direction=DIRS[direction], direction_index=direction,
                       target_block=target, wall_id=w, shape=shape,
                       automap=r['automap'], wall_flags=r['wall_flags'],
                       special_type=r['special_type'], inner=inner,
                       wrapped=not inside, static_blocked=blocked,
                       text_id=FEATURES[shape][0] if shape in FEATURES else None,
                       name_ru=FEATURES[shape][1] if shape in FEATURES else '',
                       name_en=FEATURES[shape][2] if shape in FEATURES else '',
                       **({'object_evidence':override['evidence']['kind']} if override is not None else {}))


def unresolved_rows(levels):
    """List all competing records, not an inferred inheritance order."""
    # Compare all effective records for the selected input levels.
    lookups = {d['level']:wall_lookup(d) for d in levels}
    for d in levels:
        counts = Counter(w for c in d['cells'] for w in c['walls'] if w in c['undefined_wall_ids'])
        for w,count in sorted(counts.items()):
            variants = defaultdict(list)
            for n,lookup in lookups.items():
                if w in lookup:
                    r = lookup[w]
                    variants[tuple(r['raw_words'])].append(n)
            values = '; '.join(','.join(map(str,k))+': L'+',L'.join(map(str,ns)) for k,ns in sorted(variants.items()))
            yield dict(level=d['level'], wall_id=w, face_references=count,
                       cells=sum(w in c['undefined_wall_ids'] for c in d['cells']),
                       distinct_records=len(variants), records_by_level=values,
                       status='unresolved')
