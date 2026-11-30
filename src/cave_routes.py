#!/usr/bin/env python3
"""Reference-aligned route previews, not an EMC interpreter or save-state simulator."""
import copy
import hashlib
import json
from pathlib import Path
from map_features import OFFSETS, wall_lookup

PROFILE = Path(__file__).with_name('cave-route-profiles.json')
NAMES = {'emerald': {'ru': 'Изумрудный путь', 'en': 'Emerald Path'},
         'sapphire': {'ru': 'Сапфировый путь', 'en': 'Sapphire Path'}}


def load_profiles():
    return json.loads(PROFILE.read_text(encoding='utf-8'))


def check_profile(data, root, profile):
    """Never apply a reference mask to a different geometry or script edition."""
    for ext, digest in profile['resources'].items():
        if ext in data['resources']:
            actual = data['resources'][ext]['sha256']
        else:
            parent = (root / data['resources']['CMZ']['path']).parent
            paths = [p for p in parent.iterdir() if p.is_file() and p.name.upper() == f'LEVEL{data["level"]}.{ext}']
            if len(paths) != 1:
                return f'missing or ambiguous LEVEL{data["level"]}.{ext}'
            actual = hashlib.sha256(paths[0].read_bytes()).hexdigest()
        if actual != digest:
            return f'LEVEL{data["level"]}.{ext} differs from verified reference'
    return None


def build_route(data, route, profile, reference_archive):
    """Copy raw geometry; apply only documented display masks and wall patches."""
    spec = profile['routes'][route]
    mask = set(spec['cells'])
    if len(mask) != len(spec['cells']) or not mask or not mask <= set(range(1024)):
        raise ValueError('invalid cave route cell mask')
    result = copy.deepcopy(data)
    raw_visible = {c['block'] for c in data['cells'] if c['automap_class'] == 'candidate'}
    patches = {p['block']:p for p in spec['patches']}
    if len(patches) != len(spec['patches']) or not (mask - raw_visible) <= set(patches):
        raise ValueError('missing or duplicate cave route wall patch')
    ids = {w['id'] for w in data['wall_table']['records']}
    for b, patch in patches.items():
        if not 0 <= b < 1024 or result['cells'][b]['walls'] != patch['before'] or len(patch['after']) != 4 or not set(patch['after']) <= ids:
            raise ValueError(f'cave route patch mismatch at block {b}')
        result['cells'][b]['walls'] = list(patch['after'])
    for c in result['cells']:
        c['automap_class'] = 'candidate' if c['block'] in mask else 'excluded'
    result['title'] = {lang: f'{data["title"][lang]} — {name}' for lang,name in NAMES[route].items()}
    result['map_name'] = f'level{data["level"]:02}-{route}'
    result['route'] = {'id':route, 'status':'reference-reconstruction', 'names':NAMES[route],
                       'reference_archive':reference_archive, 'reference':spec['reference'],
                       'reference_sha256':spec['reference_sha256'], 'reference_grid':spec['reference_grid'],
                       'resource_sha256':profile['resources'], 'visible_blocks':sorted(mask),
                       'hidden_original_blocks':sorted(raw_visible-mask), 'added_blocks':sorted(mask-raw_visible),
                       'wall_patches':spec['patches']}
    overlay = spec.get('landmark_overlay')
    if overlay is not None:
        b = overlay['block']; source = overlay['stairs_source']; sd = overlay['stairs_direction']
        target = overlay['button_target']; bd = overlay['button_direction']
        lookup = wall_lookup(result)
        stair_id = overlay['stairs_wall_id']; button_id = overlay['button_wall_id']
        marker = any(m['marker_valid'] and m['text_id'] != 65535 and
                     m['marker_y']*32+m['marker_x'] == b and m['shape'] == overlay['marker_shape']
                     for m in result['legend'])
        if not (b not in mask and source in mask and b in raw_visible and marker and
                (source+OFFSETS[sd])&1023 == b and (b+OFFSETS[bd])&1023 == target and
                result['cells'][b]['walls'][sd^2] == stair_id and
                result['cells'][target]['walls'][bd^2] == button_id and
                lookup[stair_id]['automap_shape'] == 26 and lookup[button_id]['automap_shape'] == 15):
            raise ValueError('cave route landmark overlay mismatch')
        result['route']['landmark_overlay'] = dict(overlay)
    result['summary'].update(candidate_cells=len(mask), unknown_cells=0, excluded_cells=1024-len(mask))
    result['limitations'] = ['route extent aligned to reference automap; not a live save state',
                             'selected INF wall mutations and explicitly identified inferred openings',
                             'unvisited or hidden areas are not proof of permanent inaccessibility',
                             'dynamic doors, traps, monster positions and traversability not simulated']
    return result


def route_previews(data, root, profiles):
    """Return both variants, or the unmodified static map plus a warning reason."""
    profile = profiles['levels'].get(str(data['level']))
    if profile is None:
        return [data], None
    reason = check_profile(data, root, profile)
    if reason:
        return [data], reason
    return [build_route(data,r,profile,profiles['reference_archive']) for r in NAMES], None
