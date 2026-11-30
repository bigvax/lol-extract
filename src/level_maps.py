#!/usr/bin/env python3
"""Decode DOS LoL CMZ/WLL/XXX maps and export bilingual geometry and map previews.

The static preview is NOT a simulation of script-driven wall changes or fog of war.
See docs/MAPS_0.7.0.md and docs/MAPS_0.7.1.md.
"""
import argparse
import csv
import hashlib
import json
import struct
import sys
import tempfile
from pathlib import Path
from map_render import svg_preview, uniform_canvas_size, connected_fragments, choose_layout, LAYOUTS, DEFAULT_LAYOUT, LANDMARK_COLORS, marker_ink
from map_features import visible_faces, unresolved_rows
from cave_routes import load_profiles, route_previews
from map_script_profiles import load_script_profiles, script_preview
from map_object_profiles import load_object_profiles, object_preview

SIZE = 32
DIRECTIONS = ('north', 'east', 'south', 'west')
DELTAS = ((0, -1), (1, 0), (0, 1), (-1, 0))
HERE = Path(__file__).resolve().parent


def lcw(data, expected):
    """Bounded Format 80 decoder; stop at the declared output size."""
    if not 0 <= expected <= 65536:
        raise ValueError('invalid LCW output size')
    pos = 0
    out = bytearray()

    def take(n):
        nonlocal pos
        if pos + n > len(data):
            raise ValueError('truncated LCW command')
        result = data[pos:pos+n]
        pos += n
        return result

    def byte():
        return take(1)[0]

    def word():
        return int.from_bytes(take(2), 'little')

    def check(n):
        if n > expected - len(out):
            raise ValueError('LCW output overflow')

    while len(out) < expected:
        c = byte()
        if c == 0x80:
            break
        if c < 0x80:
            n = (c >> 4) + 3
            offset = len(out) - (((c & 15) << 8) | byte())
        elif c < 0xC0:
            n = c & 63
            check(n)
            out.extend(take(n))
            continue
        elif c == 0xFE:
            n = word()
            value = byte()
            check(n)
            out.extend(bytes((value,)) * n)
            continue
        else:
            n = word() if c == 0xFF else (c & 63) + 3
            offset = word()
        check(n)
        if not 0 <= offset < len(out):
            raise ValueError('invalid LCW reference')
        for i in range(n):
            out.append(out[offset+i])
    if len(out) != expected:
        raise ValueError(f'LCW decoded {len(out)} bytes, expected {expected}')
    return bytes(out)


def landmark_palette(shp, cps):
    """Read solid DOS automap legend sprites using their actual palette indices.

    The engine loads PARCH.CPS and AUTOBUT.SHP and chooses frame 11+4*shape.
    Validate opacity RLE and local palette mapping rather than guessing a color
    from a sprite header. Return the index and RGB for each supported shape.
    """
    def header(blob):
        if len(blob)<10:
            raise ValueError('short bitmap container')
        packed,compression,size,palette_size=struct.unpack_from('<HHIH',blob)
        if packed!=len(blob)-2 or palette_size>len(blob)-10 or size>65536:
            raise ValueError('invalid bitmap container')
        return compression,size,palette_size
    _,_,pal_size=header(cps)
    if pal_size!=768 or max(cps[10:778])>63:
        raise ValueError('missing 256-color VGA palette in PARCH.CPS')
    pal=cps[10:778]
    compression,size,pal_size=header(shp)
    payload=shp[10+pal_size:]
    if compression==4:
        raw=lcw(payload,size)
    elif compression==0 and len(payload)==size:
        raw=payload
    else:
        raise ValueError('unsupported AUTOBUT.SHP compression')
    if len(raw)<2:
        raise ValueError('short shape table')
    count=struct.unpack_from('<H',raw)[0]
    if count<=47 or 2+4*count>len(raw):
        raise ValueError('invalid automap shape table')
    colors={}
    for shape in LANDMARK_COLORS:
        frame=11+4*shape
        pos=2+struct.unpack_from('<I',raw,2+4*frame)[0]
        if pos<2+4*count or pos+10>len(raw):
            raise ValueError(f'invalid shape offset {frame}')
        flags,h,w,_,packed,decoded=struct.unpack_from('<HBHBHH',raw,pos)
        end=pos+packed
        if not w or not h or packed<10 or end>len(raw):
            raise ValueError(f'invalid shape header {frame}')
        q=pos+10
        mapping=None
        if flags&1:
            n=16
            if flags&4:
                if q>=end: raise ValueError('truncated local palette size')
                n=raw[q]; q+=1
            if q+n>end: raise ValueError('truncated local palette')
            mapping=raw[q:q+n]; q+=n
        pixels=raw[q:end] if flags&2 else lcw(raw[q:end],decoded)
        if len(pixels)!=decoded: raise ValueError('shape decoded size mismatch')
        indices=set(); k=0; area=0
        while k<len(pixels):
            c=pixels[k]; k+=1
            if c==0:
                if k>=len(pixels): raise ValueError('truncated transparent run')
                area+=pixels[k]; k+=1
            else:
                area+=1
                if mapping is not None:
                    if c>=len(mapping): raise ValueError('local palette index out of range')
                    c=mapping[c]
                indices.add(c)
            if area>w*h: raise ValueError('shape pixel overflow')
        if area!=w*h or len(indices)!=1:
            raise ValueError(f'legend shape {frame} is not a solid color')
        index=indices.pop()
        rgb='#'+''.join(f'{v*255//63:02x}' for v in pal[3*index:3*index+3])
        colors[shape]=(index,rgb)
    return colors


def load_landmark_palette(root):
    """Fallback is explicit in TSV/stderr; never label fallback as native."""
    try:
        paths=[one_path(root,n) for n in ('AUTOBUT.SHP','PARCH.CPS')]
        blobs=[p.read_bytes() for p in paths]
        values=landmark_palette(*blobs)
        hashes=[hashlib.sha256(b).hexdigest() for b in blobs]
        return {k:v[1] for k,v in values.items()}, [dict(shape=k,frame=11+4*k,palette_index=v[0],color=v[1],number_color=marker_ink(v[1]),source='native',autobut_sha256=hashes[0],parch_sha256=hashes[1]) for k,v in values.items()]
    except (OSError,ValueError,struct.error) as e:
        print(f'warning: original landmark palette unavailable ({e}); using verified RU1.05 reference palette',file=sys.stderr)
        return LANDMARK_COLORS.copy(), [dict(shape=k,frame=11+4*k,palette_index='',color=v,number_color=marker_ink(v),source='ru105-reference-fallback',autobut_sha256='',parch_sha256='') for k,v in LANDMARK_COLORS.items()]


def decode_cmz(b):
    if len(b) < 10:
        raise ValueError('short CMZ header')
    packed, compression, raw_size, palette_size = struct.unpack_from('<HHIH', b)
    if packed != len(b)-2 or palette_size > len(b)-10:
        raise ValueError('invalid CMZ container lengths')
    if raw_size > 65536:
        raise ValueError('oversized CMZ')
    payload = b[10+palette_size:]
    if compression == 4:
        raw = lcw(payload, raw_size)
    elif compression == 0:
        if len(payload) != raw_size:
            raise ValueError('uncompressed CMZ length mismatch')
        raw = payload
    else:
        raise ValueError(f'unsupported CMZ compression {compression}')
    if len(raw) < 6:
        raise ValueError('short CMZ geometry')
    width, height, stride = struct.unpack_from('<HHH', raw)
    if (width, height) != (SIZE, SIZE) or stride < 4:
        raise ValueError(f'unsupported grid {width}x{height}, stride {stride}')
    if len(raw) != 6 + width*height*stride:
        raise ValueError('CMZ grid length mismatch')
    cells = [list(raw[6+i*stride:6+(i+1)*stride]) for i in range(width*height)]
    return {'width': width, 'height': height, 'stride': stride,
            'compression': compression, 'decoded_size': len(raw),
            'palette_size': palette_size, 'decoded_sha256': hashlib.sha256(raw).hexdigest()}, cells


def decode_wll(b):
    if len(b) < 2 or (len(b)-2) % 12:
        raise ValueError('invalid WLL length')
    records = []
    effective = {}
    for wall, vmp, decoration, special, flags, automap in struct.iter_unpack('<6H', b[2:]):
        if wall >= 80:
            raise ValueError(f'wall index {wall} outside DOS wall table')
        record = {'id': wall, 'vmp': vmp & 255,
                  'decoration_raw': decoration, 'decoration_signed': decoration if decoration < 32768 else decoration-65536,
                  'special_type': special & 255, 'wall_flags': flags & 255,
                  'automap': automap & 255, 'automap_shape': automap & 31,
                  'automap_blocking_bits': automap & 192,
                  'raw_words': [wall, vmp, decoration, special, flags, automap]}
        records.append(record)
        effective[wall] = record  # engine applies records in order, later wins
    return {'decoration_set': int.from_bytes(b[:2], 'little'), 'records': records}, effective


def read_table(path):
    result = {}
    with path.open(encoding='utf-8-sig') as f:
        for line in f:
            key, sep, value = line.rstrip('\r\n').partition('\t')
            if sep and key.isdecimal():
                result[int(key)] = value
    if not result:
        raise ValueError(f'no text entries in {path}')
    return result


def resolve_text(text_id, tables, local, source_lang):
    if text_id == 0xFFFF:
        return {'ru': None, 'en': None}, {'ru': 'no-text', 'en': 'no-text'}
    n = text_id & 0x3FFF
    if text_id & 0x4000:
        return ({lang: table.get(n) for lang, table in tables.items()},
                {lang: ('native-global' if lang == source_lang else 'bundled-global') if n in table else 'unresolved' for lang, table in tables.items()})
    return ({lang: local.get(n) if lang == source_lang else None for lang in tables},
            {lang: 'native-level' if lang == source_lang and n in local else 'unresolved' for lang in tables})


def decode_xxx(b, tables, local, source_lang):
    if len(b) % 12 or len(b) > 32*12:
        raise ValueError('invalid DOS XXX record count')
    entries = []
    for x, y, shape, tx, ty, tid in struct.iter_unpack('<6H', b):
        text, origin = resolve_text(tid, tables, local, source_lang)
        entries.append({'number': len(entries)+1,
                        'marker_x': x, 'marker_y': y, 'shape': shape,
                        'trigger_x': tx, 'trigger_y': ty, 'text_id': tid,
                        'text_index': None if tid == 65535 else tid & 0x3FFF,
                        'text': text, 'text_origin': origin,
                        'marker_valid': x < SIZE and y < SIZE and shape != 65535,
                        'trigger_valid': tx < SIZE and ty < SIZE,
                        'raw_words': [x, y, shape, tx, ty, tid]})
    return entries


def cell_class(walls, lookup):
    # This is the automap eligibility condition, NOT a movement/collision test.
    if any(v in lookup and lookup[v]['automap_blocking_bits'] for v in walls):
        return 'excluded'
    if any(v not in lookup for v in walls):
        return 'unknown'
    return 'candidate'


def one_path(root, name):
    matches = sorted(p for p in root.rglob('*') if p.is_file() and p.name.upper() == name.upper())
    if len(matches) != 1:
        raise ValueError(f'expected exactly one {name}, found {len(matches)}')
    return matches[0]


def level_data(root, n, tables, source_lang):
    paths = {ext: one_path(root, f'LEVEL{n}.{ext}') for ext in ('CMZ', 'WLL', 'XXX')}
    blobs = {ext: p.read_bytes() for ext, p in paths.items()}
    header, raw_cells = decode_cmz(blobs['CMZ'])
    wall_table, lookup = decode_wll(blobs['WLL'])
    loc_paths = [p for p in paths['CMZ'].parent.iterdir() if p.name.upper() in {f'LEVEL{n}.ENG.TSV', f'LEVEL{n:02}.ENG.TSV'}]
    local = read_table(loc_paths[0]) if len(loc_paths) == 1 else {}
    cells = []
    unresolved = set()
    for i, raw in enumerate(raw_cells):
        walls = raw[:4]
        missing = sorted(set(walls)-lookup.keys())
        unresolved.update(missing)
        cells.append({'block': i, 'x': i%SIZE, 'y': i//SIZE, 'walls': walls,
                      'extra': raw[4:], 'automap_class': cell_class(walls, lookup),
                      'undefined_wall_ids': missing})
    markers = decode_xxx(blobs['XXX'], tables, local, source_lang)
    title_id = 0x4210+n
    title, title_origin = resolve_text(title_id, tables, local, source_lang)
    if title[source_lang] is None:
        raise ValueError(f'level {n}: missing native title ID {title_id:#06x}')
    return {'schema_version': 1, 'level': n, 'source_language': source_lang,
            'title_id': title_id, 'title': title, 'title_origin': title_origin,
            'grid': header, 'directions': DIRECTIONS,
            'resources': {ext: {'path': paths[ext].relative_to(root).as_posix(),
                                'sha256': hashlib.sha256(blobs[ext]).hexdigest()} for ext in paths},
            'wall_table': wall_table, 'undefined_wall_ids': sorted(unresolved),
            'cells': cells, 'legend': markers,
            'summary': {'candidate_cells': sum(c['automap_class']=='candidate' for c in cells),
                        'unknown_cells': sum(c['automap_class']=='unknown' for c in cells),
                        'excluded_cells': sum(c['automap_class']=='excluded' for c in cells),
                        'cells_with_undefined_walls': sum(bool(c['undefined_wall_ids']) for c in cells),
                        'legend_records': len(markers), 'named_legend_records': sum(m['text_id']!=65535 for m in markers)},
            'limitations': ['static CMZ/WLL only', 'no script-driven wall mutations',
                            'automap candidate is not confirmed reachable',
                            'undefined wall IDs are unresolved, not inherited from another level',
                            'extra cell bytes preserved without interpretation']}



def write_preview(output, data, lang, layout, raster=False, landmark_colors=None, *, debug=False, fragments=False, coords=None, canvas_size=None):
    name = data.get("map_name", f'level{data["level"]:02}')
    svg = svg_preview(data, lang, layout, landmark_colors, debug=debug or fragments, coords=coords, canvas_size=canvas_size)
    (output/lang/'svg'/f'{name}.svg').write_text(svg, encoding='utf-8')
    if raster:
        import cairosvg
        from PIL import Image
        from io import BytesIO
        with Image.open(BytesIO(cairosvg.svg2png(bytestring=svg.encode('utf-8')))) as im:
            image = im.convert('RGB')  # the SVG has an opaque paper background
            image.save(output/lang/'png'/f'{name}.png', optimize=True)
            image.save(output/lang/'webp'/f'{name}.webp', lossless=True, method=4)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('extracted', type=Path, help='root of extracted original resources')
    parser.add_argument('output', type=Path, help='new map output directory')
    parser.add_argument('--source-lang', choices=('ru','en'), default='ru', help='language used to decode LANDS.ENG.tsv (default: ru)')
    parser.add_argument('--lang', choices=('ru','en','both'), default='both', help='SVG preview languages (default: both)')
    parser.add_argument('--level', type=int, choices=range(1,30), action='append', help='export selected level(s); default: all 29')
    parser.add_argument('--layout', choices=LAYOUTS, default=DEFAULT_LAYOUT, help='cropped original grid (default), full 32x32 grid, compact fragments, or automatic selection')
    parser.add_argument('--uniform-size', action='store_true', help='same 4:3 canvas for all selected previews (at least 1680x1260, no scaling)')
    parser.add_argument('--uniform-canvas', metavar='WIDTHxHEIGHT', help='fixed common canvas for all selected previews; implies uniform mode and must be large enough for every preview')
    parser.add_argument('--debug', '--fragments', dest='debug', action='store_true', help='show all map fragments, dashed outlines and technical diagnostics; --fragments is an alias')
    parser.add_argument('--coords', dest='coords', action='store_true', help='show coordinate axes (hidden by default, implied by --debug)')
    parser.add_argument('--no-coords', dest='coords', action='store_false', help='explicitly hide coordinate axes, including with --debug')
    parser.set_defaults(coords=None)
    parser.add_argument('--raster', dest='raster', action='store_true', help='export PNG and lossless WebP (default; requires CairoSVG and Pillow)')
    parser.add_argument('--svg-only', dest='raster', action='store_false', help='export SVG without PNG/WebP')
    parser.set_defaults(raster=True)
    args = parser.parse_args(argv)
    staging = None
    try:
        uniform_canvas = None
        if args.uniform_canvas:
            try:
                w_text, h_text = args.uniform_canvas.lower().split('x', 1)
                uniform_canvas = (int(w_text), int(h_text))
            except ValueError as e:
                raise ValueError('uniform canvas must use WIDTHxHEIGHT, for example 1500x1125') from e
            if uniform_canvas[0] <= 0 or uniform_canvas[1] <= 0:
                raise ValueError('uniform canvas dimensions must be positive')
            if uniform_canvas[0] * 3 != uniform_canvas[1] * 4:
                raise ValueError('uniform canvas must keep a 4:3 aspect ratio')
        if args.output.exists() or args.output.is_symlink():
            raise ValueError(f'{args.output} already exists; move it aside or use a new directory')
        if args.raster:
            try:
                import cairosvg
                from PIL import Image
                if not Image.registered_extensions().get('.webp'):
                    raise ImportError('Pillow WebP support')
            except (ImportError, OSError) as e:
                raise ValueError('PNG/WebP export requires python3-cairosvg and python3-pil with WebP support; install them or use --svg-only') from e
        native = one_path(args.extracted,'LANDS.ENG.tsv')
        tables = {lang: read_table(native if lang==args.source_lang else HERE/f'lands-{lang}.tsv') for lang in ('ru','en')}
        native_title = tables[args.source_lang].get(529,'')
        if bool(any('\u0400'<=c<='\u04ff' for c in native_title)) != (args.source_lang=='ru'):
            raise ValueError('LANDS.ENG.tsv does not match --source-lang; check lol-extract text mode')
        data = [level_data(args.extracted,n,tables,args.source_lang) for n in sorted(set(args.level or range(1,30)))]
        colors, palette_rows = load_landmark_palette(args.extracted)
        unknown_shapes=sorted({m['shape'] for d in data for m in d['legend'] if m['marker_valid'] and m['text_id']!=65535 and m['shape'] not in colors})
        if unknown_shapes:
            print(f'warning: unrecognized XXX shape(s) {unknown_shapes}; using neutral fallback',file=sys.stderr)
        langs = ('ru','en') if args.lang=='both' else (args.lang,)
        destination = args.output
        if uniform_canvas is not None:
            # Keep the real destination untouched on a failed size check.
            destination.parent.mkdir(parents=True, exist_ok=True)
            staging = tempfile.TemporaryDirectory(prefix=f'.{destination.name}-', dir=destination.parent)
            args.output = Path(staging.name)/'maps'
        args.output.mkdir(parents=True, exist_ok=False)
        (args.output/'data').mkdir()
        for lang in langs:
            for fmt in (('svg','png','webp') if args.raster else ('svg',)):
                (args.output/lang/fmt).mkdir(parents=True)
        rows = []
        route_rows = []
        map_count = 0
        uniform_jobs = []
        profiles = load_profiles()
        script_profiles = load_script_profiles()
        script_rows = []
        object_profiles = load_object_profiles()
        for d in data:
            name = f'level{d["level"]:02}'
            (args.output/'data'/f'{name}.json').write_text(json.dumps(d,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
            previews, reason = route_previews(d,args.extracted,profiles)
            if reason:
                print(f'warning: cave route profile not applied: {reason}; exporting static map',file=sys.stderr)
            for preview in previews:
                if not args.debug and 'route' not in preview:
                    preview, script_reason = script_preview(preview,args.extracted,script_profiles)
                    if script_reason:
                        print(f'warning: script map profile not applied: {script_reason}',file=sys.stderr)
                    if 'script_preview' in preview:
                        info=preview['script_preview']
                        sd=args.output/'data'/'script-previews'
                        sd.mkdir(exist_ok=True)
                        (sd/f'{name}.json').write_text(json.dumps(preview,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
                        selection=info.get('reference_display', {})
                        script_rows.append(dict(level=d['level'],wall_patches=len(info['wall_patches']),hidden_cells=len(info['hidden_blocks'])+len(selection.get('hidden_available_blocks', [])),status=info['status'],reference=selection.get('image',''),unresolved_openings=len(selection.get('unresolved_openings', [])),reason=info['reason']))
                if 'route' in preview:
                    rd = args.output/'data'/'routes'
                    rd.mkdir(exist_ok=True)
                    (rd/f'{preview["map_name"]}.json').write_text(json.dumps(preview,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
                    info = preview['route']
                    route_rows.append(dict(level=d['level'],route=info['id'],map_name=preview['map_name'],
                                           visible_cells=len(info['visible_blocks']),added_cells=len(info['added_blocks']),
                                           hidden_static_cells=len(info['hidden_original_blocks']),wall_patches=len(info['wall_patches']),
                                           reference=info['reference'],status=info['status']))
                if not args.debug:
                    preview, object_reason = object_preview(preview,args.extracted,object_profiles)
                    if object_reason:
                        print(f'warning: object map profile not applied: {object_reason}',file=sys.stderr)
                    if 'object_preview' in preview:
                        od=args.output/'data'/'object-previews'
                        od.mkdir(exist_ok=True)
                        (od/f'{preview.get("map_name",name)}.json').write_text(json.dumps(preview['object_preview'],ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
                for lang in langs:
                    if args.uniform_size or uniform_canvas is not None:
                        uniform_jobs.append((preview,lang))
                    else:
                        write_preview(args.output,preview,lang,args.layout,args.raster,colors,debug=args.debug,coords=args.coords)
                map_count += 1
            rows.append({'level':d['level'], 'title_ru':d['title']['ru'], 'title_en':d['title']['en'],
                         'stride':d['grid']['stride'], **d['summary'],
                         'undefined_wall_ids':','.join(map(str,d['undefined_wall_ids'])),
                         'display_fragments':len(connected_fragments(d)), 'layout':choose_layout(d,args.layout)})
        if args.uniform_size or uniform_canvas is not None:
            # Measure all selected maps and both output languages before
            # rendering any image, including layout/debug-specific legends.
            if uniform_canvas is None:
                canvas_size=uniform_canvas_size(svg_preview(preview,lang,args.layout,colors,
                    debug=args.debug,coords=args.coords,measure=True) for preview,lang in uniform_jobs)
                print(f'Uniform map canvas: {canvas_size[0]}x{canvas_size[1]} (4:3, no scaling)')
            else:
                canvas_size = uniform_canvas
                for preview,lang in uniform_jobs:
                    required = svg_preview(preview,lang,args.layout,colors,
                        debug=args.debug,coords=args.coords,canvas_size=canvas_size,measure=True)
                    if any(have < need for have,need in zip(canvas_size,required)):
                        name=preview.get('map_name',f'level{preview["level"]:02}')
                        raise ValueError(f'{name} ({lang}): {canvas_size[0]}x{canvas_size[1]} is too small; needs at least {required[0]}x{required[1]} without scaling. Use --uniform-size or a larger --uniform-canvas')
                print(f'Uniform map canvas: {canvas_size[0]}x{canvas_size[1]} (fixed 4:3, no scaling)')
            for preview,lang in uniform_jobs:
                write_preview(args.output,preview,lang,args.layout,args.raster,colors,
                    debug=args.debug,coords=args.coords,canvas_size=canvas_size)
        with (args.output/'catalog.tsv').open('w',encoding='utf-8',newline='') as f:
            w=csv.DictWriter(f,fieldnames=list(rows[0]),delimiter='\t',lineterminator='\n'); w.writeheader(); w.writerows(rows)
        with (args.output/'landmark-colors.tsv').open('w',encoding='utf-8',newline='') as f:
            w=csv.DictWriter(f,fieldnames=list(palette_rows[0]),delimiter='\t',lineterminator='\n'); w.writeheader(); w.writerows(palette_rows)
        feature_fields=['level','block','direction','direction_index','target_block','wall_id','shape','automap','wall_flags','special_type','inner','wrapped','static_blocked','text_id','name_ru','name_en']
        unresolved_fields=['level','wall_id','face_references','cells','distinct_records','records_by_level','status']
        for filename, fields, records in (
            ('wall-features.tsv',feature_fields,({'level':d['level'],**f} for d in data for f in visible_faces(d))),
            ('wll-unresolved.tsv',unresolved_fields,unresolved_rows(data)),
        ):
            with (args.output/filename).open('w',encoding='utf-8',newline='') as f:
                w=csv.DictWriter(f,fieldnames=fields,delimiter='\t',lineterminator='\n'); w.writeheader(); w.writerows(records)
        if route_rows:
            with (args.output/'routes.tsv').open('w',encoding='utf-8',newline='') as f:
                w=csv.DictWriter(f,fieldnames=list(route_rows[0]),delimiter='\t',lineterminator='\n'); w.writeheader(); w.writerows(route_rows)
        if script_rows:
            with (args.output/'script-previews.tsv').open('w',encoding='utf-8',newline='') as f:
                w=csv.DictWriter(f,fieldnames=list(script_rows[0]),delimiter='\t',lineterminator='\n'); w.writeheader(); w.writerows(script_rows)
        print(f'{len(data)} levels; {sum(len(d["cells"]) for d in data)} cells; {sum(len(d["legend"]) for d in data)} legend records; {map_count*len(langs)} SVG previews')
        if args.raster:
            print(f'{map_count*len(langs)} PNG + {map_count*len(langs)} lossless WebP previews')
        for d in data:
            if args.debug and d['undefined_wall_ids']:
                print(f'warning: LEVEL{d["level"]}: undefined WLL IDs {d["undefined_wall_ids"]}',file=sys.stderr)
        if staging is not None:
            if destination.exists() or destination.is_symlink():
                raise ValueError(f'{destination} already exists; move it aside or use a new directory')
            args.output.rename(destination)
        return 0
    except (OSError,ValueError,struct.error) as e:
        print(f'error: {e}',file=sys.stderr)
        return 1
    finally:
        if staging is not None:
            staging.cleanup()


if __name__ == '__main__':
    sys.exit(main())
