"""Reference-verified object state overlays, independent of geometry.

Only apply to the exact resource edition and verified pre-overlay wall tuples.
A display shape does not assert a particular runtime wall ID or collision state.
"""
import hashlib
import json
import struct
from pathlib import Path
from map_features import FEATURES, OFFSETS, wall_lookup

PROFILE = Path(__file__).with_name('map-object-profiles.json')


def load_object_profiles():
    return json.loads(PROFILE.read_text(encoding='utf-8'))['maps']


def file_bytes(root, name):
    paths = [p for p in root.rglob(name) if p.is_file()]
    if len(paths) != 1:
        raise ValueError(f'missing or ambiguous {name}')
    return paths[0].read_bytes()


def object_preview(data, root, profiles):
    name = data.get('map_name', f'level{data["level"]:02}')
    spec = profiles.get(name)
    if spec is None:
        return data, None
    try:
        for ext, expected in spec['resources'].items():
            if ext in data['resources']:
                actual = data['resources'][ext]['sha256']
            else:
                actual = hashlib.sha256(file_bytes(root, f'LEVEL{data["level"]}.{ext}')).hexdigest()
            if actual not in expected:
                raise ValueError(f'LEVEL{data["level"]}.{ext} differs from object profile')
        cells = data['cells']; lookup = wall_lookup(data); seen = set()
        for item in spec['faces']:
            b, d = item['source'], item['direction']
            if not 0 <= b < 1024 or d not in range(4) or (b,d) in seen:
                raise ValueError('invalid or duplicate object face')
            seen.add((b,d))
            t = (b + OFFSETS[d]) & 1023
            if (cells[b]['automap_class'] != 'candidate' or t != item['target'] or
                    cells[t]['walls'] != item['before']):
                raise ValueError(f'object face before-state mismatch at {b}:{d}')
            wid = cells[t]['walls'][d^2]; record = lookup.get(wid)
            if (wid != item['wall_id'] or (record and record['automap_shape']) != item['before_shape'] or
                    item['shape'] not in (*FEATURES,31)):
                raise ValueError(f'object WLL mismatch at {b}:{d}')
            evidence = item['evidence']
            # Literal/parameterized script changes have verified alternative WLL
            # states. The reference chooses the symbol, not runtime collision.
            if 'alternative_ids' in evidence:
                if any(i not in lookup or lookup[i]['automap_shape'] != item['shape']
                       for i in evidence['alternative_ids']):
                    raise ValueError('object alternative WLL mismatch')
            if evidence['kind'] == 'door-reference' and (not record or record['special_type'] != 1):
                raise ValueError('object door type mismatch')
            if evidence['kind'] == 'prior-wll-reference':
                if record is not None:
                    raise ValueError('expected locally undefined WLL')
                for prior in evidence['prior_levels']:
                    blob = file_bytes(root, f'LEVEL{prior["level"]}.WLL')
                    if hashlib.sha256(blob).hexdigest() not in prior['sha256']:
                        raise ValueError('prior WLL resource mismatch')
                    records = [r for r in struct.iter_unpack('<6H',blob[2:]) if r[0]==wid]
                    if len(records)!=1 or records[0][4] != item['wall_flags'] or records[0][5]&31 != item['shape']:
                        raise ValueError('prior WLL record mismatch')
        result = dict(data, object_preview={'status':'verified-reference-symbols', 'faces':spec['faces']})
        return result,None
    except (ValueError, OSError, KeyError, struct.error) as exc:
        return data,str(exc)
