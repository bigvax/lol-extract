"""Verified display-only INF mutations; no general EMC interpreter.

Raw CMZ/WLL/XXX and static diagnostic exports remain unchanged. The profile
is applied only to a matching resource edition and a matching before state.
"""
import copy
import hashlib
import json
from pathlib import Path
from map_features import wall_lookup

PROFILE = Path(__file__).with_name('map-script-profiles.json')


def load_script_profiles():
    return json.loads(PROFILE.read_text(encoding='utf-8'))['levels']


def script_preview(data, root, profiles):
    spec = profiles.get(str(data['level']))
    if spec is None:
        return data, None
    for ext, expected in spec['resources'].items():
        if ext in data['resources']:
            actual = data['resources'][ext]['sha256']
        else:
            parent = (root / data['resources']['CMZ']['path']).parent
            paths = [p for p in parent.iterdir() if p.is_file() and p.name.upper() == f'LEVEL{data["level"]}.{ext}']
            if len(paths) != 1:
                return data, f'missing or ambiguous LEVEL{data["level"]}.{ext}'
            actual = hashlib.sha256(paths[0].read_bytes()).hexdigest()
        if actual not in expected:
            return data, f'LEVEL{data["level"]}.{ext} differs from verified reference'
    result = copy.deepcopy(data)
    lookup = wall_lookup(result)
    cells = result['cells']
    for patch in spec['patches']:
        b=patch['block']; before=patch['before']; after=patch['after']
        if not 0 <= b < 1024 or cells[b]['walls'] != before or len(after) != 4 or not set(after) <= lookup.keys():
            return data, f'wall patch mismatch at block {b}'
        c=cells[b]
        c['walls']=list(after)
        c['undefined_wall_ids']=[]
        c['automap_class']='excluded' if any(lookup[w]['automap_blocking_bits'] for w in after) else 'candidate'
    hidden=set(spec['hidden_blocks'])
    named={m['marker_y']*32+m['marker_x'] for m in data['legend'] if m['marker_valid'] and m['text_id']!=65535}
    if hidden & named:
        return data, 'hidden component intersects named marker'
    for b in hidden:
        if not 0 <= b < 1024 or cells[b]['walls'] != spec['hidden_before'][str(b)]:
            return data, f'hidden block mismatch at {b}'
        cells[b]['automap_class']='excluded'
        cells[b]['undefined_wall_ids']=[]
    # The reference is an explored automap, not a proof of collision or
    # permanent accessibility. Restrict only the display copy. Never turn
    # an unexplained blocked cell into floor merely because it is in a PNG.
    reference = spec.get('reference_display')
    selection = None
    if reference is not None:
        target = set(reference['blocks'])
        if not target or len(target) != len(reference['blocks']) or not target <= set(range(1024)):
            return data, 'invalid reference display mask'
        suppressed = [m for m in result['legend'] if m['marker_valid'] and m['text_id'] != 65535
                      and m['marker_y']*32+m['marker_x'] not in target]
        if sorted(m['number'] for m in suppressed) != reference['hidden_marker_numbers']:
            return data, 'reference landmark mismatch'
        result['legend'] = [m for m in result['legend'] if m not in suppressed]
        markers = {m['marker_y']*32+m['marker_x'] for m in result['legend']
                   if m['marker_valid'] and m['text_id'] != 65535}
        available = {c['block'] for c in cells if c['automap_class'] != 'excluded'
                     or c['undefined_wall_ids']} | markers
        visible = available & target
        missing = target - available
        if missing != set(reference['unresolved_openings']):
            return data, 'reference opening mismatch'
        for c in cells:
            if c['block'] not in visible:
                c['automap_class'] = 'excluded'
                c['undefined_wall_ids'] = []
        selection = dict(reference, visible_blocks=sorted(visible),
                         hidden_available_blocks=sorted(available-target),
                         hidden_markers=suppressed)
    result['undefined_wall_ids']=sorted({w for c in cells for w in c['undefined_wall_ids']})
    result['summary'].update(candidate_cells=sum(c['automap_class']=='candidate' for c in cells),unknown_cells=sum(c['automap_class']=='unknown' for c in cells),excluded_cells=sum(c['automap_class']=='excluded' for c in cells),cells_with_undefined_walls=sum(bool(c['undefined_wall_ids']) for c in cells))
    result['script_preview']={'status':'verified-display-profile','reason':spec['reason'],'wall_patches':spec['patches'],'hidden_blocks':sorted(hidden)}
    if selection is not None:
        result['script_preview']['reference_display'] = selection
    return result,None
