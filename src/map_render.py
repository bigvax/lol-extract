#!/usr/bin/env python3
"""Presentation of static CMZ/WLL geometry, without altering its coordinates."""
from xml.sax.saxutils import escape
from textwrap import wrap
from map_features import FEATURES, visible_faces

SIZE = 32
DELTAS = ((0,-1),(1,0),(0,1),(-1,0))
CELL = 32
# Detached side-door symbol centered in the adjacent empty cell.
SIDE_DOOR_HALF = 11  # fallback for occupied neighbors: wall-centered rails
SIDE_DOOR_WIDTH = 26
SIDE_DOOR_HEIGHT = 10
SIDE_DOOR_STROKE = 2.8
LAYOUTS = ('cropped', 'grid', 'compact', 'auto')
DEFAULT_LAYOUT = 'cropped'
# A common 4:3 canvas, independent of the map cell and legend scales.
UNIFORM_MIN_SIZE = (1680, 1260)

def uniform_canvas_size(sizes):
    """Smallest 80x60 step at or above the common minimum and all previews."""
    width, height = UNIFORM_MIN_SIZE
    for w, h in sizes:
        width, height = max(width, w), max(height, h)
    step = max((width+79)//80, (height+59)//60)
    return 80*step, 60*step

# Legend uses native SVG pixels, independently of map bounds and layout.
LEGEND_WIDTH = 500
COMPACT_LEGEND_WIDTH = 360
LEGEND_FONT = 18
LEGEND_SMALL_FONT = 15
LEGEND_HEADING_FONT = 22
LEGEND_NUMBER_FONT = 16
LEGEND_SWATCH = 28
LEGEND_ICON_SLOT = 32
LEGEND_GAP = 12
LEGEND_ROW = 40
LEGEND_LINE = 24
LEGEND_SMALL_LINE = 21
LEGEND_WRAP = 36
LEGEND_SMALL_WRAP = 46
# Keep tiny symbols legible in the key, without changing any map symbols.
LEGEND_FEATURE_SCALE = {10: 1.5, 11: 1.5, 15: 1.5}
# Provisional warm palette; independent of the decoded data.
THEME = dict(paper='#fff9e9', ink='#3e3021', muted='#796744',
             field='#f4ead0', panel='#cbbb91', floor='#f0d577',
             grid='#bca257', outline='#72542d', unknown='#ecd1a0',
             warning='#a47740', marker='#60354b', marker_text='#ffffff')
# Verified VGA colors from Russian floppy 1.05 AUTOBUT.SHP / PARCH.CPS.
# Actual resource-derived colors override these defaults in the map CLI.
LANDMARK_COLORS = dict(enumerate(('#00aa00','#5050ff','#e6ca38','#e634ce',
    '#de302c','#55ffff','#ffbebe','#387534','#9191aa','#c6e28d')))


def marker_ink(color):
    """Choose black or white by maximum WCAG luminance contrast."""
    rgb=[int(color[i:i+2],16)/255 for i in (1,3,5)]
    linear=[v/12.92 if v<=.04045 else ((v+.055)/1.055)**2.4 for v in rgb]
    luminance=sum(a*b for a,b in zip(linear,(.2126,.7152,.0722)))
    return '#000000' if (luminance+.05)/.05 >= 1.05/(luminance+.05) else '#ffffff'


# High-contrast vector interpretation of DOS AUTOBUT.SHP silhouettes.
# Colors sampled from RU1.05 AUTOBUT.SHP with PARCH.CPS (DOS VGA).
FEATURE_COLORS = {10:'#444465',11:'#0c0c0c',13:'#793430',14:'#613824',
                  15:'#0c0c0c',17:'#4c0059',18:'#503010',22:'#000000',
                  23:'#000000',25:'#5d2c18',26:'#5d2c18'}
UNKNOWN_FEATURE_COLOR = '#4f5861'
CENTER_SHAPES = frozenset((10,11,13,17,23,25,26))
# Glyph baselines use the center of the visible DejaVu Sans Bold ink,
# rather than the font ascent or the nominal em square.
SECRET_FONT = 28
SECRET_BASELINE = 10.2
TELEPORT_FONT = 32
TELEPORT_BASELINE = 10.0

LABELS = {
 'ru': dict(level='Уровень', subtitle='Статическая геометрия CMZ / WLL',
            legend='Метки игры (XXX)', candidate='Клетка автокарты',
            marked='Подписанная клетка (XXX)', marked_outside='Метка вне клеток автокарты (пунктир)',
            unknown='Неопределённая ссылка WLL', excluded='Метка или диагностика вне клеток автокарты',
            no_text='Без подписи', unresolved='Нет текста', north='С',
            note='Границы фрагментов не означают раздельные подуровни. Скрипты и проходимость не учтены.',
            plain_note='Скриптовые изменения геометрии и проходимость не учтены.', area='Участок карты',
            fragment='Фрагмент', main='Основной фрагмент', original='Исходная сетка',
            cropped='Общая сетка', count='клеток автокарты', diagnostic='Неопределённые ID стен',
            fragment_prefix='Ф', main_map='Основная карта', auxiliary='Дополнительные фрагменты',
            fragment_note='Основной — крупнейший по числу клеток. Назначение остальных пока не установлено.'),
 'en': dict(level='Level', subtitle='Static CMZ / WLL geometry',
            legend='Game markers (XXX)', candidate='Automap candidate',
            marked='Named landmark cell (XXX)', marked_outside='Marker outside automap cells (dashed)',
            unknown='Unresolved WLL reference', excluded='Marker or diagnostic outside automap cells',
            no_text='No label', unresolved='Unresolved text', north='N',
            note='Fragments are not proven sublevels. Scripts and traversability are not modeled.',
            plain_note='Script-driven geometry changes and traversability are not modeled.', area='Map area',
            fragment='Fragment', main='Main fragment', original='Original grid',
            cropped='Cropped grid', count='automap cells', diagnostic='Unresolved wall IDs',
            fragment_prefix='F', main_map='Main map', auxiliary='Additional fragments',
            fragment_note='Main = largest by cell count. The purpose of the others is not yet established.')}


def display_blocks(data):
    """Include every candidate, unknown, WLL diagnostic and visible XXX marker."""
    cells = data['cells']
    markers = {m['marker_y']*SIZE+m['marker_x'] for m in data['legend']
               if m['marker_valid'] and m['text_id'] != 65535}
    return {c['block'] for c in cells if c['automap_class'] != 'excluded'
            or c['undefined_wall_ids']} | markers


def connected_fragments(data, blocks=None):
    """4-neighbor display components, not an engine collision/pathfinding test.

    Do not wrap across edges or change coordinates. Keep diagnostic-only components.
    """
    remaining = display_blocks(data) if blocks is None else set(blocks)
    components = []
    while remaining:
        first = min(remaining)
        remaining.remove(first)
        pending = [first]
        part = {first}
        while pending:
            b = pending.pop()
            x,y = b%SIZE,b//SIZE
            for dx,dy in DELTAS:
                nx,ny=x+dx,y+dy
                nb=ny*SIZE+nx
                if 0<=nx<SIZE and 0<=ny<SIZE and nb in remaining:
                    remaining.remove(nb)
                    part.add(nb)
                    pending.append(nb)
        components.append(sorted(part))
    return sorted(components, key=lambda p:(-sum(data['cells'][b]['automap_class']!='excluded' for b in p),-len(p),p[0]))




# LEVEL2/3 share almost the entire CMZ but have distinct WLL and XXX tables.
# Fingerprints verified in RU1.05 and the supplied English floppy ZIP.  Do
# not use the special filter for an unverified edition or changed resources.
FOREST_RESOURCES = {
    2: ('4c18fa46e13b4697d07cb275215f31a13523a03c55d550dfcc6190c58c001f2a',
        'bddc424f504b74d7095e1f6cc82474f6225b029cb2b46bd79aa1f1a27ef45cec',
        'f614950e96da17f2bc2c0e1016885f64592c3163a526e07e158975a766028885'),
    3: ('a4d88e46f37590fe5a128e678c669285dd40674f0561bb8907035fe4d281bfb8',
        '7a1e726a85132c4dfd9e8a862f19e98ebb1f4a34d2f23ec3c200a297ca682dee',
        '2301e97824733bf96a83ff231ae101c688d1cf879273ccabe9094c92ab53dc34'),
}


def forest_component(data, parts, linked):
    """Select the named forest, not its sibling embedded in the same grid.

    Require the verified resources, exactly two components, all named XXX
    markers and their valid triggers in one component, and no object link
    in the other.  Otherwise retain the conservative generic filter.
    """
    expected = FOREST_RESOURCES.get(data['level'])
    if expected is None or len(parts) != 2:
        return None
    resources = data.get('resources', {})
    if tuple(resources.get(ext, {}).get('sha256') for ext in ('CMZ','WLL','XXX')) != expected:
        return None
    named = [m for m in data['legend'] if m['marker_valid'] and m['text_id'] != 65535]
    if not named:
        return None
    anchors = {m['marker_y']*SIZE+m['marker_x'] for m in named}
    anchors.update(m['trigger_y']*SIZE+m['trigger_x'] for m in named if m.get('trigger_valid'))
    # Some object targets lie just outside the displayed floor.  They matter
    # here only if they actually reference the sibling displayed component.
    for part, other in ((set(parts[0]),set(parts[1])), (set(parts[1]),set(parts[0]))):
        if anchors <= part and not linked.intersection(other):
            return part
    return None


def presentation_blocks(data, faces=None):
    """Conservative presentation filter, not a reachability solver.

    Retain the largest component, all XXX landmarks and components with a
    known (or unrecognized) WLL object, including the cells across a detached
    door/secret. Unresolved geometry and reconstructed routes are never
    discarded except for the verified sibling forest component. A script-only
    link without a visible reference may be missed;
    debug rendering and the source data always retain every component.
    """
    blocks=display_blocks(data)
    if 'route' in data:
        return blocks
    selection = data.get('script_preview', {}).get('reference_display')
    if selection is not None:
        return blocks & set(selection['visible_blocks'])
    parts=connected_fragments(data,blocks)
    if not parts:
        return blocks
    linked={m['marker_y']*SIZE+m['marker_x'] for m in data['legend']
            if m['marker_valid'] and m['text_id']!=65535}
    if faces is None:
        faces=visible_faces(data)
    for face in faces:
        if face['shape']==31:  # plain WLL barrier, not an object reference
            continue
        linked.add(face['block'])
        if face['wrapped']:
            continue
        target=face['target_block']
        linked.add(target)
        # Preserve a room directly beyond a detached door or secret cell.
        if face['shape'] in (13,22):
            dx,dy=DELTAS[face['direction_index']]
            nx,ny=target%SIZE+dx,target//SIZE+dy
            if 0<=nx<SIZE and 0<=ny<SIZE:
                linked.add(ny*SIZE+nx)
    forest = forest_component(data, parts, linked)
    if forest is not None:
        return forest
    cells=data['cells']
    linked.update(c['block'] for c in cells if c['automap_class']=='unknown'
                  or c['undefined_wall_ids'])
    kept=set(parts[0])
    for part in parts[1:]:
        if linked.intersection(part):
            kept.update(part)
    return kept


def fragment_annotations(data, bounds, reserved=()):
    """One label per visual component, in a distinct adjacent empty block.

    Match the most constrained components first; augmenting paths prevent a
    greedy choice from hiding another label. Keep the original map bounds.
    In a pathological layout with no free slot, retain the label and anchor in
    the legend only. These are presentation components, not walkable regions.
    """
    parts=connected_fragments(data)
    if len(parts)<2:
        return []
    used=display_blocks(data) | set(reserved)
    x0,y0,x1,y1=bounds
    options=[]
    for part in parts:
        possible={}
        # Prefer the top of a fragment, then its left/right/bottom edges.
        for rank,(dx,dy) in enumerate(((0,-1),(-1,0),(1,0),(0,1))):
            for b in part:
                nx,ny=b%SIZE+dx,b//SIZE+dy
                slot=ny*SIZE+nx
                if x0<=nx<=x1 and y0<=ny<=y1 and slot not in used:
                    possible.setdefault(slot,(rank,b))
        options.append(possible)
    owners={}
    def assign(i,seen):
        for slot in sorted(options[i],key=lambda b:(options[i][b],b)):
            if slot in seen:
                continue
            seen.add(slot)
            if slot not in owners or assign(owners[slot],seen):
                owners[slot]=i
                return True
        return False
    for i in sorted(range(len(parts)),key=lambda i:(len(options[i]),i)):
        assign(i,set())
    slots={i:b for b,i in owners.items()}
    return [dict(number=i+1, slot=slots.get(i),
                 anchor=options[i][slots[i]][1] if i in slots else part[0],
                 count=sum(data['cells'][b]['automap_class']!='excluded' for b in part))
            for i,part in enumerate(parts)]


def choose_layout(data, layout, blocks=None):
    # Avoid dozens of isolated panels for highly fragmented preliminary maps.
    if layout == 'auto':
        return 'compact' if len(connected_fragments(data,blocks)) <= 8 else 'grid'
    if layout not in LAYOUTS:
        raise ValueError(f'unknown map layout: {layout}')
    return layout


def panels(data, layout, blocks=None):
    layout=choose_layout(data,layout,blocks)
    blocks=display_blocks(data) if blocks is None else set(blocks)
    if layout in ('grid','cropped'):
        blocks=sorted(blocks)
        bounds=(0,0,SIZE-1,SIZE-1)
        if layout=='cropped' and blocks:
            xs=[b%SIZE for b in blocks]; ys=[b//SIZE for b in blocks]
            bounds=(min(xs),min(ys),max(xs),max(ys))
        return [dict(blocks=blocks,bounds=bounds,count=sum(data['cells'][b]['automap_class']!='excluded' for b in blocks))]
    result=[]
    for blocks in connected_fragments(data,blocks):
        xs=[b%SIZE for b in blocks]; ys=[b//SIZE for b in blocks]
        result.append(dict(blocks=blocks,bounds=(min(xs),min(ys),max(xs),max(ys)),
                           count=sum(data['cells'][b]['automap_class']!='excluded' for b in blocks)))
    return result or [dict(blocks=[],bounds=(0,0,0,0),count=0)]


def arrange(data, layout, switches=(), blocks=None):
    """Stable shelf packing. The largest display component is first."""
    parts=panels(data,layout,blocks)
    for p in parts:
        x0,y0,x1,y1=p['bounds']
        # Leave room for outward switches, detached doors and secret cells.
        # Detached cell symbols reach farther than a switch into the margin.
        members=set(p['blocks'])
        pads=[0,0,0,0]
        for q in switches:
            b,d=q['block'],q['direction']
            if b not in members: continue
            on_edge=(b//SIZE==y0,b%SIZE==x1,b//SIZE==y1,b%SIZE==x0)[d]
            if not on_edge: continue
            detached=q.get('shape') in (13,22) and q.get('outward')
            extra=(24 if d in (0,3) else 10) if detached else (8 if d in (0,3) else 0)
            pads[d]=max(pads[d],extra)
        p['pad_top'],p['pad_right'],p['pad_bottom'],p['pad_left']=pads
        p['w']=max(168,(x1-x0+1)*CELL+52+p['pad_left']+p['pad_right'])
        p['h']=(y1-y0+1)*CELL+76+p['pad_top']+p['pad_bottom']
    gap=16
    limit=max(880,max(p['w'] for p in parts))
    if len(parts)==1: limit=parts[0]['w']
    x=y=rowheight=maxright=0
    for p in parts:
        if x and x+p['w']>limit:
            x=0; y+=rowheight+gap; rowheight=0
        p['left'],p['top']=x,y
        maxright=max(maxright,x+p['w'])
        rowheight=max(rowheight,p['h'])
        x+=p['w']+gap
    return parts,maxright,y+rowheight


def feature_symbol(shape,x,y,scale=1,direction=0,edge=False,outward=True,niche_fill=None):
    """Vector symbols inspired by the decoded native frames.

    Direction 0 = north. Local negative y points outside the source cell.
    Switches extend outward into empty space; shared walls use a short tick.
    Doors rotate perpendicular to the approach. Floor shapes remain upright.
    """
    color=FEATURE_COLORS.get(shape,UNKNOWN_FEATURE_COLOR)
    paper=THEME['paper']
    rotation=direction*90 if shape in (13,14,15,18) else 0
    start=f'<g data-feature-symbol="{shape}" transform="translate({x} {y}) rotate({rotation}) scale({scale})">'
    if shape==13:
        if edge and outward:
            # Original automap convention: an open rectangle in the empty
            # neighboring cell, oriented parallel to the approached wall.
            body=f'<rect x="{-SIDE_DOOR_WIDTH/2}" y="{-SIDE_DOOR_HEIGHT/2}" width="{SIDE_DOOR_WIDTH}" height="{SIDE_DOOR_HEIGHT}" fill="none" stroke="{color}" stroke-width="{SIDE_DOOR_STROKE}"/>'
        else:
            # Full-width passage rails; retain a wall-centered fallback if
            # a future edition has an occupied, non-floor target cell.
            half=SIDE_DOOR_HALF if edge else CELL/2
            body=f'<path d="M{-half} -4H{half} M{-half} 4H{half}" fill="none" stroke="{color}" stroke-width="3.2" stroke-linecap="butt"/>'
    elif shape==10:
        # Plate: compact square, closer to the original automap and easier to
        # distinguish from the reduced pit symbol in crowded rooms.
        body=(f'<rect x="-6.2" y="-6.2" width="12.4" height="12.4" rx=".5" fill="{color}" stroke="none"/>'
              f'<rect x="-3.1" y="-3.1" width="6.2" height="6.2" fill="{paper}" fill-opacity=".18"/>')
    elif shape==11:
        # Compact pit: 75% of the 0.7.11 linear dimensions, without a halo.
        # Preserve the native silhouette and leave room for wall switches.
        body=(f'<path d="M-6 -5.25L-3 -2.25 M6 -5.25L3 -2.25 M-6 5.25L-3 2.25 M6 5.25L3 2.25" stroke="{color}" stroke-width="2.025" stroke-linecap="square"/>'
              f'<rect x="-3.9" y="-3.15" width="7.8" height="6.3" fill="{color}"/>')
    elif shape==14:
        # The recess replaces the middle of the existing wall. Cover only
        # that span (including the thin grid and inset WLL barrier), then
        # draw an open outline without a closing line or light halo.
        body=''
        if edge:
            body=f'<rect x="-8" y="-6" width="16" height="10" fill="{niche_fill or THEME["floor"]}" stroke="none"/>'
        body+=f'<path d="M-12 0H-8V-6H8V0H12" fill="none" stroke="{color}" stroke-width="3.8" stroke-linejoin="miter" stroke-linecap="butt"/>'
    elif shape==15:
        # Short black switch tick, entirely outside the corridor. Butt caps
        # stop exactly at the wall; no light outline or halo. If a future map
        # has an occupied neighbor, mark only the wall itself.
        path='M0 -8V0' if outward else 'M-3 0H3'
        width=3.5 if outward else 1.7
        if not edge: path='M0 -4V4'; width=3.5
        body=f'<path d="{path}" fill="none" stroke="{color}" stroke-width="{width}" stroke-linecap="butt"/>'
    elif shape==18:
        # Native two-tone chest next to the wall.
        dy=5 if edge else 0
        body=(f'<rect x="-8.5" y="{dy-4.5}" width="17" height="9" rx=".8" fill="{color}" stroke="none"/>'
              f'<path d="M-3 {dy-4.5}H3V{dy}H-3Z" fill="#e2a134"/>')
    elif shape==17:
        # Native automap currency-sign silhouette, not a diamond.
        body=f'<text x="0" y="{TELEPORT_BASELINE}" font-size="{TELEPORT_FONT}" font-family="DejaVu Sans, sans-serif" font-weight="bold" text-anchor="middle" fill="{color}">&#164;</text>'
    elif shape==22:
        # Full-sized, optically centered secret-passage glyph; no halo.
        body=f'<text x="0" y="{SECRET_BASELINE}" font-size="{SECRET_FONT}" font-family="DejaVu Sans, sans-serif" font-weight="bold" text-anchor="middle" fill="{color}">S</text>'
    elif shape in (25,26):
        # Smooth 22x22 staircase arrows: a triangular head and straight stem.
        # Down is the exact 180-degree counterpart; both retain native color.
        path='M0 -11L11 1H3V11H-3V1H-11Z' if shape==25 else 'M0 11L-11 -1H-3V-11H3V-1H11Z'
        body=f'<path d="{path}" fill="{color}" stroke="none"/>'
    elif shape==23:
        # Spin square: replace the stepped DOS glyph with a clockwise arrow.
        body=(f'<path d="M5.66 5.66A8 8 0 1 1 5.66 -5.66" fill="none" stroke="{color}" stroke-width="2.6" stroke-linecap="round"/>'
              f'<path d="M10 -1L2 -3L8 -9Z" fill="{color}" stroke="none"/>')
    else:
        body=f'<text y="6" font-size="16" font-weight="bold" text-anchor="middle" fill="{color}">?</text>'
    return start+body+'</g>'


def feature_placements(faces,cells,marked):
    """Map references to visual objects without losing any raw face metadata.

    Native floor/door sprites lie on the target block, while niches, switches
    and chests lie on its approached wall. Secrets mark the actual target
    cell, including hidden cells without a displayed floor. Never connect
    across row wraps or add a new floor cell for a detached symbol.
    """
    seen=set(); centers={}; result=[]
    for face in faces:
        b=face['block']; d=face['direction_index']; sh=face['shape']; target=face['target_block']
        if sh==31: continue
        if sh==22:
            # A secret wall can be approached from several sides. Draw one
            # full-sized S at the center of the actual secret cell, just as
            # in the native automap. Retain every raw face for diagnostics.
            # An excluded target is anchored to a visible source panel, so
            # compact layouts do not create a fictitious floor component.
            secret=b if face['wrapped'] else target
            key=(sh,secret,0)
            if key in seen: continue
            seen.add(key)
            displayed=(face['wrapped'] or face['inner'] or secret in marked or
                       (cells is not None and (cells[secret]['automap_class']!='excluded' or
                                               cells[secret]['undefined_wall_ids'])))
            if displayed:
                item=dict(face=face,block=secret,shape=sh,direction=d,dx=0,dy=0,scale=1,edge=False)
            else:
                dx,dy=DELTAS[d]
                item=dict(face=face,block=b,shape=sh,direction=d,dx=dx*CELL,dy=dy*CELL,
                          scale=1,edge=True,outward=True)
            result.append(item)
            continue
        center=sh in CENTER_SHAPES and face['inner'] and not face['wrapped']
        if center:
            key=(sh,target,d%2 if sh==13 else 0)
            if key in seen: continue
            seen.add(key)
            item=dict(face=face,block=target,shape=sh,direction=d,dx=0,dy=0,scale=1,edge=False)
            centers.setdefault(target,[]).append(item); result.append(item)
        else:
            # Place the directional symbol on the approached edge. For a
            # unknown symbol, inset it so it stays legible.
            # Side doors in free space are placed at the neighboring cell center.
            dx,dy=DELTAS[d]; inset=6 if sh==0 else 0
            item=dict(face=face,block=b,shape=sh,direction=d,
                      dx=dx*(CELL/2-inset),dy=dy*(CELL/2-inset),
                      scale=.75 if sh==0 else 1,edge=True)
            if sh in (13,15):
                # Do not extend into a displayed neighbor (including unknown
                # cells, XXX landmarks and diagnostics). A wrapped reference
                # is geometrically outside, not a neighbor across the map.
                occupied=not face['wrapped'] and (face['inner'] or target in marked or
                    (cells is not None and (cells[target]['automap_class']!='excluded'
                                           or cells[target]['undefined_wall_ids'])))
                item['outward']=not occupied
                if sh==13 and not occupied:
                    item.update(dx=dx*CELL,dy=dy*CELL)
            result.append(item)
    # Co-located original objects retain both symbols; markers stay readable.
    for b,items in centers.items():
        if len(items)>1:
            for i,item in enumerate(items):
                item['dx']=(i-(len(items)-1)/2)*14
                item['scale']=.53 if b in marked else .56
        if b in marked:
            for item in items:
                item['dy']=-7
                item['scale']=min(item['scale'],.58)
        # Doors must span the full corridor even when sharing a cell. Move
        # them only along the approach axis, never along the rails. Two
        # perpendicular doors retain both axes at the original cell center.
        doors=[item for item in items if item['shape']==13]
        for door in doors:
            door.update(dx=0,dy=0,scale=1)
            if len(doors)==1 and (len(items)>1 or b in marked):
                if door['direction']%2:
                    door['dx']=-10 if b in marked else 10
                    for other in items:
                        if other is not door:
                            other['dx']=10 if b in marked else -9
                else:
                    door['dy']=-10
                    for other in items:
                        if other is not door:
                            other['dy']=3 if b in marked else 9
    # A compact pit now fits in its natural center beside an outward or
    # short shared-wall switch; no switch-specific displacement is needed.
    return result


def wall_edge_path(x,y,d,door=False):
    """Cell edge, optionally split around the central side-door opening."""
    edges=((x,y,x+CELL,y),(x+CELL,y,x+CELL,y+CELL),
           (x,y+CELL,x+CELL,y+CELL),(x,y,x,y+CELL))
    ax,ay,bx,by=edges[d]
    if not door:
        return f'M{ax},{ay}L{bx},{by}'
    ux,uy=(bx-ax)/CELL,(by-ay)/CELL
    gap=CELL/2-SIDE_DOOR_HALF
    return (f'M{ax},{ay}L{ax+ux*gap},{ay+uy*gap} '
            f'M{bx-ux*gap},{by-uy*gap}L{bx},{by}')


def marker_swatch(x,y,number,outside=False,block=None,color=None):
    """Fixed-size numbered landmark cell for the legend."""
    t=THEME
    color=color or t['marker']
    ink=marker_ink(color)
    size=LEGEND_SWATCH
    dashed=(f'<rect x="{x+1.6}" y="{y+1.6}" width="{size-3.2}" height="{size-3.2}" fill="none" stroke="{ink}" stroke-width="1" stroke-dasharray="3 2"/>' if outside else '')
    attr = f' data-legend-number="{number}" data-legend-block="{block}"' if block is not None else ''
    return (f'<rect{attr} x="{x}" y="{y}" width="{size}" height="{size}" fill="{color}" stroke="{t["grid"]}" stroke-width="0.6"/>'
            f'{dashed}<text x="{x+size/2}" y="{y+size/2+LEGEND_NUMBER_FONT*.34}" font-size="{LEGEND_NUMBER_FONT}" font-weight="bold" text-anchor="middle" fill="{ink}">{number}</text>')


def render_legend(data,lang,sx,oy,annotations,groups,marker_colors,types,barriers,outside,marked_outside,unresolved,detached_doors=False, *, debug=False, visible_blocks=None, legend_width=LEGEND_WIDTH):
    """One fixed-size style for both languages and every map layout.

    Advance the cursor by the actual wrapped rows, then return the real height.
    No scaling to fit the available map height and no estimated legend height.
    """
    t=THEME; labels=LABELS[lang]; cells=data['cells']
    wrap_width = LEGEND_WRAP if legend_width == LEGEND_WIDTH else 28
    small_wrap = LEGEND_SMALL_WRAP if legend_width == LEGEND_WIDTH else 36
    lines=[f'<g data-legend="1" data-legend-width="{legend_width}" data-legend-row="{LEGEND_ROW}">']
    y=oy
    tx=sx+LEGEND_ICON_SLOT+LEGEND_GAP
    cx=sx+LEGEND_ICON_SLOT/2
    def text(x,baseline,value,size=LEGEND_FONT,bold=False,muted=False,anchor=None):
        weight=' font-weight="bold"' if bold else ''
        fill=f' fill="{t["muted"]}"' if muted else ''
        align=f' text-anchor="{anchor}"' if anchor else ''
        lines.append(f'<text x="{x}" y="{baseline}" font-size="{size}"{weight}{fill}{align}>{escape(value)}</text>')
    def heading(value):
        nonlocal y
        text(sx,y+LEGEND_HEADING_FONT,value,LEGEND_HEADING_FONT,True)
        y+=LEGEND_HEADING_FONT+18
    def rule():
        nonlocal y
        lines.append(f'<path d="M{sx},{y+5}h{legend_width}" stroke="{t["panel"]}"/>')
        y+=19
    def row(value,draw=None,bold=False):
        nonlocal y
        rows=wrap(value,width=wrap_width) or ['']
        if draw: draw(y+LEGEND_ICON_SLOT/2)
        for j,line in enumerate(rows):
            text(tx,y+LEGEND_ICON_SLOT/2+LEGEND_FONT*.34+j*LEGEND_LINE,line,bold=bold)
        y+=max(LEGEND_ROW,LEGEND_ICON_SLOT+(len(rows)-1)*LEGEND_LINE+8)
    def small_rows(value,x=sx):
        nonlocal y
        for line in wrap(value,width=small_wrap) or ['']:
            text(x,y+LEGEND_SMALL_FONT,line,LEGEND_SMALL_FONT,muted=True)
            y+=LEGEND_SMALL_LINE
    def swatch(cy,number='#',is_outside=False,block=None,color=None):
        lines.append(marker_swatch(cx-LEGEND_SWATCH/2,cy-LEGEND_SWATCH/2,number,is_outside,block,color))
    def cell(cy,fill,stroke,diagnostic=False,dashed=False):
        x=cx-LEGEND_SWATCH/2; top=cy-LEGEND_SWATCH/2
        dash=' stroke-dasharray="3 2"' if dashed else ''
        lines.append(f'<rect x="{x}" y="{top}" width="{LEGEND_SWATCH}" height="{LEGEND_SWATCH}" fill="{fill}" stroke="{stroke}"{dash}/>')
        if diagnostic:
            lines.append(f'<path d="M{x+3},{top+3}h9v9z" fill="{t["warning"]}"/>')
    if annotations:
        prefix=labels['fragment_prefix']
        def badge(cy,n):
            fill=t['outline'] if n==1 else t['paper']
            ink=t['paper'] if n==1 else t['outline']
            lines.append(f'<rect x="{cx-LEGEND_ICON_SLOT/2}" y="{cy-LEGEND_SWATCH/2}" width="{LEGEND_ICON_SLOT}" height="{LEGEND_SWATCH}" rx="3" fill="{fill}" stroke="{t["outline"]}"/>')
            lines.append(f'<text x="{cx}" y="{cy+LEGEND_NUMBER_FONT*.34}" font-size="{LEGEND_NUMBER_FONT}" font-weight="bold" text-anchor="middle" fill="{ink}">{prefix}{n}</text>')
        row(labels['main_map'],lambda cy:badge(cy,1),True)
        suffix=f' ({prefix}2–{prefix}{len(annotations)})' if len(annotations)>2 else ''
        row(labels['auxiliary']+suffix,lambda cy:badge(cy,2),True)
        small_rows(labels['fragment_note'])
        for a in annotations:
            if a['slot'] is None:
                b=a['anchor']
                small_rows(f'{prefix}{a["number"]}: ({b%SIZE}, {b//SIZE})')
        rule()
    markers=[m for m in data['legend'] if debug or (m['marker_valid'] and m['text_id']!=65535)]
    if debug or markers:
        heading(labels['legend'] if debug else ('Именованные места' if lang=='ru' else 'Landmarks'))
    for m in markers:
        value=m['text'][lang]
        if value is None: value=labels['no_text' if m['text_id']==65535 else 'unresolved']
        valid=m['marker_valid'] and m['text_id']!=65535
        b=m['marker_y']*SIZE+m['marker_x']
        cy=y+LEGEND_ICON_SLOT/2
        if valid:
            swatch(cy,m['number'],debug and cells[b]['automap_class']=='excluded',b,marker_colors[b])
        else:
            text(cx,cy+LEGEND_NUMBER_FONT*.34,f'{m["number"]:02}',LEGEND_NUMBER_FONT,muted=True,anchor='middle')
        rows=wrap(value,width=wrap_width) or ['']
        for j,line in enumerate(rows):
            text(tx,cy+LEGEND_FONT*.34+j*LEGEND_LINE,line,bold=(j==0))
        y+=max(LEGEND_ICON_SLOT,len(rows)*LEGEND_LINE+6)
        if debug:
            text(tx,y+LEGEND_SMALL_FONT,f'({m["marker_x"]}, {m["marker_y"]}) · ID {m["text_id"]:#06x}',LEGEND_SMALL_FONT,muted=True)
            y+=LEGEND_SMALL_LINE+12
        else:
            y+=8
    if debug or markers:
        rule()
    if debug:
        row(labels['candidate'],lambda cy:cell(cy,t['floor'],t['outline']))
    if debug and groups:
        row(labels['marked'],lambda cy:swatch(cy,color=next(iter(marker_colors.values()))))
    if debug and marked_outside:
        row(labels['marked_outside'],lambda cy:swatch(cy,is_outside=True,color=next(marker_colors[b] for b in groups if cells[b]['automap_class']=='excluded')))
    if debug and unresolved:
        row(labels['unknown'],lambda cy:cell(cy,t['unknown'],t['warning'],diagnostic=True))
    elif not debug and any(c['automap_class']=='unknown' and (visible_blocks is None or c['block'] in visible_blocks) for c in cells):
        row('Неуточнённый участок' if lang=='ru' else 'Unconfirmed area',lambda cy:cell(cy,t['unknown'],t['warning']))
    if debug and outside:
        row(labels['excluded'],lambda cy:cell(cy,'none',t['grid'],dashed=True))
    if types or barriers:
        heading(('Объекты и границы WLL' if lang=='ru' else 'WLL features and boundaries') if debug else ('Условные обозначения' if lang=='ru' else 'Map symbols'))
        for shape in types:
            f=FEATURES.get(shape)
            name=f[1 if lang=='ru' else 2] if f else ((f'Неизвестный значок {shape}' if lang=='ru' else f'Unknown shape {shape}') if debug else ('Неизвестный объект' if lang=='ru' else 'Unknown object'))
            row(name,lambda cy:lines.append(feature_symbol(shape,cx,cy,LEGEND_FEATURE_SCALE.get(shape,1))))
            if shape==13 and detached_doors:
                row('Боковая дверь' if lang=='ru' else 'Side door',lambda cy:lines.append(feature_symbol(13,cx,cy,edge=True)))
        if barriers and debug:
            name='Преграда по флагу WLL (статика)' if lang=='ru' else 'Barrier by WLL flag (static)'
            row(name,lambda cy:lines.append(f'<path d="M{sx},{cy}h{LEGEND_ICON_SLOT}" stroke="{t["outline"]}" stroke-width="2.2"/>'))
    lines.append('</g>')
    return lines,y-oy


def svg_preview(data,lang,layout=DEFAULT_LAYOUT,landmark_colors=None,*,fragments=False,debug=False,coords=None,canvas_size=None,measure=False):
    """Render a preview, or measure its natural width/height in a first pass."""
    debug=debug or fragments  # backward-compatible Python keyword
    if coords is None:
        coords=debug  # axes are opt-in, except in diagnostic mode
    if landmark_colors is None: landmark_colors=LANDMARK_COLORS
    labels=LABELS[lang]; t=THEME; cells=data['cells']
    title=data['title'][lang] or f"{labels['level']} {data['level']}"
    subtitle=labels['subtitle']
    note=labels['note']
    if 'route' in data:
        subtitle={'ru':'Реконструкция маршрута CMZ / WLL / INF', 'en':'Route reconstruction: CMZ / WLL / INF'}[lang]
        note={'ru':'Сверено с картой прохождения. Не симуляция состояния игры.', 'en':'Aligned to walkthrough automap; not a simulated game state.'}[lang]
    faces=list(visible_faces(data,object_overrides=not debug))
    overlay = data.get('route', {}).get('landmark_overlay') if not debug else None
    if overlay is not None:
        # The original landmark overlays the stair sprite. Keep the resource
        # face and its debug rendering intact; restore only the visible switch
        # on the landmark's edge, without adding a floor to the route mask.
        b = overlay['block']
        faces = [f for f in faces if not (
            f['block'] == overlay['stairs_source'] and f['direction_index'] == overlay['stairs_direction']
            and f['target_block'] == b and f['wall_id'] == overlay['stairs_wall_id'] and f['shape'] == 26)]
        faces.extend(f for f in visible_faces(data, extra_sources=(b,)) if
                     f['block'] == b and f['target_block'] == overlay['button_target']
                     and f['direction_index'] == overlay['button_direction']
                     and f['wall_id'] == overlay['button_wall_id'] and f['shape'] == 15)
    # Object-state overlays must never change the geometry selection.
    blocks=display_blocks(data) if debug else presentation_blocks(data,None if "object_preview" in data else faces)
    # Keep auto layout selection consistent with the original catalog.
    layout=choose_layout(data,layout)
    faces=[f for f in faces if f['block'] in blocks]
    faces_by_block={}
    for face in faces:
        faces_by_block.setdefault(face['block'],[]).append(face)
    types=sorted({f['shape'] for f in faces if f['shape']!=31})
    barriers=debug and any(f['inner'] and f['static_blocked'] and f['shape']!=13 for f in faces)
    groups={}
    marker_colors={}
    for m in data['legend']:
        if m['marker_valid'] and m['text_id']!=65535:
            b=m['marker_y']*SIZE+m['marker_x']
            groups.setdefault(b,[]).append(m['number'])
            # A single cell has one fill. If multiple records coincide, the first wins.
            marker_colors.setdefault(b,landmark_colors.get(m.get('shape'),t['marker']))
    placements=feature_placements(faces,cells,groups)
    switches=[q for q in placements if q['shape']==15 and q.get('outward')]
    side_doors=[q for q in placements if q['shape']==13 and q['edge']]
    # Detached door rectangles do not modify walls or floors. Only a fallback
    # on an occupied neighbor needs the old wall and grid opening.
    wall_doors=[q for q in side_doors if not q.get('outward')]
    door_edges={(q['block'],q['direction']) for q in wall_doors}
    grid_gaps=set(door_edges)
    grid_gaps.update((q['face']['target_block'],q['direction']^2)
                     for q in wall_doors if not q['face']['wrapped'])
    outward=switches+[q for q in side_doors if q.get('outward')]+[q for q in placements if q['shape']==22 and q.get('outward')]
    parts,mapw,maph=arrange(data,layout,outward,blocks)
    # No fragment badge in the empty block occupied by a detached object.
    # Wrapped references never reserve an unrelated block across the map.
    switch_slots={q['face']['target_block'] for q in outward if not q['face']['wrapped']}
    centers_with_markers={q['block'] for q in placements if not q['edge'] and q['block'] in groups}
    marked_outside=any(cells[b]['automap_class']=='excluded' for b in groups)
    unresolved=bool(data['undefined_wall_ids'])
    outside=any(cells[b]['automap_class']=='excluded' for b in display_blocks(data))
    annotations=fragment_annotations(data,parts[0]['bounds'],switch_slots) if debug and layout=='cropped' else []
    ox,oy=24,82
    # The small fixed canvas uses a narrower legend without rescaling glyphs.
    # Its upper-aligned map already omits the old panel header and background.
    compact_uniform = canvas_size is not None and canvas_size[0] < UNIFORM_MIN_SIZE[0]
    legend_width = COMPACT_LEGEND_WIDTH if compact_uniform else LEGEND_WIDTH
    native_width=ox+mapw+24+legend_width+24
    width=canvas_size[0] if canvas_size is not None else native_width
    sx=width-legend_width-24
    legend,legendh=render_legend(data,lang,sx,oy,annotations,groups,marker_colors,types,barriers,outside,marked_outside,unresolved,any(q.get('outward') for q in side_doors),debug=debug,visible_blocks=blocks,legend_width=legend_width)
    footer=52 if debug else 0
    native_height=oy+max(maph,legendh)+20+footer
    if compact_uniform and not debug:
        # In this mode the grid begins at oy, not oy+58. Keep the lower
        # panel clearance (18 px plus outward-object padding), without
        # reserving the removed header or an additional 20 px footer margin.
        native_height=oy+max(maph-58,legendh+20)
    if measure:
        return native_width,native_height
    height=canvas_size[1] if canvas_size is not None else native_height
    if width<native_width or height<native_height:
        raise ValueError('uniform canvas is smaller than the native preview')
    bottom=height-footer
    # On a common canvas the map and legend share the paper background.
    # Center the actual padded grid envelope, not the old asymmetric panels,
    # in the entire interval [0, sx). Keep space for axes and compass labels.
    # Align the grid top with the legend; debug panels instead start with
    # their diagnostic headings at that same line. Native sizing remains a
    # conservative bound even without the panels.
    uniform=canvas_size is not None
    if uniform:
        left=min(p['left']+36 for p in parts)
        right=max(p['left']+36+p['pad_left']+(p['bounds'][2]-p['bounds'][0]+1)*CELL+p['pad_right'] for p in parts)
        ox=(sx-left-right)//2
        ox=max(8,min(ox,sx-mapw-8))
        if not debug:
            oy-=58
    lines=[f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" xml:lang="{lang}">',
           f'<title>{escape(title)}</title>',f'<rect width="100%" height="100%" fill="{t["paper"]}"/>',
           f'<g font-family="DejaVu Sans, sans-serif" fill="{t["ink"]}">',
           f'<text x="24" y="34" font-size="24" font-weight="bold">{escape(title)}</text>']
    if debug:
        lines.append(f'<text x="24" y="58" font-size="13" fill="{t["muted"]}">{escape(labels["level"])} {data["level"]:02} · {escape(subtitle)}</text>')
    for i,p in enumerate(parts,1):
        bx,by=ox+p['left'],oy+p['top']
        x0,y0,x1,y1=p['bounds']; px,py=bx+36+p['pad_left'],by+58+p['pad_top']
        spanx,spany=(x1-x0+1)*CELL,(y1-y0+1)*CELL
        label=labels['original'] if layout=='grid' else labels['cropped'] if layout=='cropped' else f"{labels['fragment']} {i}" if debug else labels['area']
        if debug and layout=='compact' and i==1: label+=' ★'
        lines.append(f'<g data-fragment="{i}" data-bounds="{x0},{y0},{x1},{y1}">')
        if not uniform:
            lines.append(f'<rect x="{bx}" y="{by}" width="{p["w"]}" height="{p["h"]}" rx="6" fill="{t["field"]}" stroke="{t["panel"]}"/>')
        if debug:
            lines.extend([f'<text x="{bx+10}" y="{by+18}" font-size="13" font-weight="bold">{escape(label)}</text>',
                          f'<text x="{bx+10}" y="{by+34}" font-size="10" fill="{t["muted"]}">X {x0}–{x1} / Y {y0}–{y1} · {p["count"]}</text>'])
        compass_y=by+(46 if uniform and not debug else 18)
        lines.append(f'<text x="{bx+p["w"]-8}" y="{compass_y}" font-size="12" text-anchor="end">{labels["north"]} ↑</text>')
        if coords:
            for x in range(x0,x1+1):
                lines.append(f'<text x="{px+(x-x0+.5)*CELL}" y="{py-(p['pad_top']+10 if p['pad_top'] else 6)}" font-size="10" text-anchor="middle">{x}</text>')
            for y in range(y0,y1+1):
                lines.append(f'<text x="{px-(p['pad_left']+10 if p['pad_left'] else 7)}" y="{py+(y-y0+.5)*CELL+3}" font-size="10" text-anchor="end">{y}</text>')
        for b in p['blocks']:
            c=cells[b]; x=px+(c['x']-x0)*CELL; y=py+(c['y']-y0)*CELL
            cls=c['automap_class']; fill=t['floor'] if cls=='candidate' else t['unknown'] if cls=='unknown' else 'none'
            if b in groups: fill=marker_colors[b]
            dash=' stroke-dasharray="2 2"' if debug and cls=='excluded' else ''
            gaps={d for d in range(4) if (b,d) in grid_gaps}
            grid_stroke='none' if gaps else t['grid']
            if not debug and cls=='excluded' and b not in groups:
                grid_stroke='none'  # diagnostic-only cell: keep metadata, hide outline
            tooltip=f'<title>({c["x"]}, {c["y"]}) · WLL {c["walls"]}</title>' if debug else ''
            lines.append(f'<rect data-block="{b}" data-class="{cls}" x="{x}" y="{y}" width="{CELL}" height="{CELL}" fill="{fill}" stroke="{grid_stroke}" stroke-width="0.6"{dash}>{tooltip}</rect>')
            if gaps:
                # Split the thin grid stroke as well as the outer wall: there
                # must be no third line between the two door rails.
                path=' '.join(wall_edge_path(x,y,d,d in gaps) for d in range(4))
                lines.append(f'<path data-door-grid-gap="{b}" d="{path}" fill="none" stroke="{t["grid"]}" stroke-width="0.6"{dash}/>')
            if debug and b in groups and cls=='excluded':
                lines.append(f'<rect data-marker-outside="{b}" x="{x+1.6}" y="{y+1.6}" width="{CELL-3.2}" height="{CELL-3.2}" fill="none" stroke="{marker_ink(marker_colors[b])}" stroke-width="1.1" stroke-dasharray="3 2"/>')
            if debug and c['undefined_wall_ids']:
                lines.append(f'<path data-undefined-block="{b}" d="M{x+2},{y+2}h6v6z" fill="{t["warning"]}"><title>{escape(labels["diagnostic"])}: {c["undefined_wall_ids"]}</title></path>')
        for b in p['blocks']:
            c=cells[b]
            if c['automap_class']!='candidate': continue
            x,y=c['x'],c['y']; ax,ay=px+(x-x0)*CELL,py+(y-y0)*CELL
            edges=((ax,ay,ax+CELL,ay),(ax+CELL,ay,ax+CELL,ay+CELL),(ax,ay+CELL,ax+CELL,ay+CELL),(ax,ay,ax,ay+CELL))
            for d,((dx,dy),(x1p,y1p,x2p,y2p)) in enumerate(zip(DELTAS,edges)):
                nx,ny=x+dx,y+dy
                if not (0<=nx<SIZE and 0<=ny<SIZE) or cells[ny*SIZE+nx]['automap_class']=='excluded':
                    if (b,d) in door_edges:
                        path=wall_edge_path(ax,ay,d,True)
                        lines.append(f'<path data-door-wall-gap="{b}:{d}" d="{path}" stroke="{t["outline"]}" stroke-width="1.7"/>')
                    else:
                        lines.append(f'<path d="M{x1p},{y1p}L{x2p},{y2p}" stroke="{t["outline"]}" stroke-width="1.7"/>')
        for b in p['blocks']:
            for f in faces_by_block.get(b,()):
                direction=f['direction_index']; dx,dy=DELTAS[direction]
                cx=px+(b%SIZE-x0+.5)*CELL; cy=py+(b//SIZE-y0+.5)*CELL
                ex,ey=cx+dx*CELL/2,cy+dy*CELL/2
                shape=f['shape']; feature=FEATURES.get(shape)
                name=feature[1 if lang=='ru' else 2] if feature else (f'WLL / {shape}' if shape!=31 else ('Преграда WLL' if lang=='ru' else 'WLL barrier'))
                details=f'{name} · WLL {f["wall_id"]} · {f["direction"]} · {b} → {f["target_block"]} · flags {f["wall_flags"]:#04x}'
                tooltip=f'<title>{escape(details)}</title>' if debug else ''
                lines.append(f'<g data-wall-face="{b}:{direction}" data-wall-shape="{shape}" data-wall-id="{f["wall_id"]}" data-target-block="{f["target_block"]}" data-static-blocked="{int(f["static_blocked"])}">{tooltip}')
                # Door blocking flags describe the door itself. Its two rails
                # already represent that barrier; do not outline its cell.
                # The original automap does not draw these extra blocking-flag lines.
                # Retain all face metadata and show static barriers only in debug.
                if debug and f['inner'] and f['static_blocked'] and shape!=13:
                    ax,ay=ex-dx*1.4,ey-dy*1.4
                    lines.append(f'<path d="M{ax-dy*(CELL/2-2)},{ay+dx*(CELL/2-2)}L{ax+dy*(CELL/2-2)},{ay-dx*(CELL/2-2)}" stroke="{t["outline"]}" stroke-width="2.2" stroke-linecap="round"/>')
                lines.append('</g>')
        # Render objects after all floors and wall strokes; a repeated face
        # remains in the SVG above, but a shared floor object is drawn once.
        panel_blocks=set(p['blocks'])
        for item in placements:
            b=item['block']
            if b not in panel_blocks: continue
            face=item['face']; shape=item['shape']
            x=px+(b%SIZE-x0+.5)*CELL+item['dx']
            y=py+(b//SIZE-y0+.5)*CELL+item['dy']
            name=FEATURES.get(shape)
            desc=name[1 if lang=='ru' else 2] if name else f'WLL / {shape}'
            tooltip=f'<title>{escape(desc)} · WLL {face["wall_id"]}</title>' if debug else (f'<title>{escape(desc)}</title>' if name else '')
            lines.append(f'<g data-feature-block="{b}" data-feature-direction="{item["direction"]}" data-feature-shape="{shape}" data-feature-edge="{int(item["edge"])}" data-source-block="{face["block"]}" data-target-block="{face["target_block"]}">{tooltip}')
            niche_fill=marker_colors.get(b,t['floor'] if cells[b]['automap_class']=='candidate' else t['unknown'] if cells[b]['automap_class']=='unknown' else t['paper' if uniform else 'field']) if shape==14 else None
            lines.append(feature_symbol(shape,x,y,item['scale'],item['direction'],item['edge'],item.get('outward',True),niche_fill))
            lines.append('</g>')
        for b in p['blocks']:
            if b not in groups: continue
            x=px+(b%SIZE-x0+.5)*CELL; y=py+(b//SIZE-y0+.5)*CELL
            text='/'.join(map(str,groups[b]))
            font_size=min(15,25/max(1,len(text))/.7)
            if b in centers_with_markers:
                y+=7
                font_size=min(font_size,13)
            lines.append(f'<text data-marker-block="{b}" x="{x}" y="{y+font_size*.34}" fill="{marker_ink(marker_colors[b])}" font-size="{font_size}" text-anchor="middle" font-weight="bold">{text}</text>')
        for a in annotations:
            if a['slot'] is None:
                continue
            b=a['slot']; anchor=a['anchor']; n=a['number']
            x=px+(b%SIZE-x0+.5)*CELL; y=py+(b//SIZE-y0+.5)*CELL
            ax=px+(anchor%SIZE-x0+.5)*CELL; ay=py+(anchor//SIZE-y0+.5)*CELL
            # The short leader ends at the edge of the adjacent map cell.
            # Do not cover its center, XXX marker, or WLL corner diagnostic.
            dx=(ax-x)/CELL; dy=(ay-y)/CELL
            key=f"{labels['fragment_prefix']}{n}"
            desc=f"{key}: {labels['main_map'] if n==1 else labels['auxiliary']} · ({anchor%SIZE}, {anchor//SIZE}) · {a['count']} {labels['count']}"
            fill=t['outline'] if n==1 else t['paper']
            ink=t['paper'] if n==1 else t['outline']
            lines += [f'<g data-map-component="{n}" data-label-block="{b}" data-anchor-block="{anchor}"><title>{escape(desc)}</title>',
                      f'<path d="M{x},{y}L{x+dx*(CELL/2-1)},{y+dy*(CELL/2-1)}" stroke="{t["outline"]}" stroke-width="1.3"/>',
                      f'<rect x="{x-11.5}" y="{y-8}" width="23" height="16" rx="3" fill="{fill}" stroke="{t["outline"]}" stroke-width="1"/>',
                      f'<text x="{x}" y="{y+3.5}" text-anchor="middle" font-weight="bold" font-size="10" fill="{ink}">{key}</text></g>']
        lines.append('</g>')
    lines.extend(legend)
    if debug:
        for j,row in enumerate(wrap(note,width=max(55,int((width-48)/7)))):
            lines.append(f'<text x="24" y="{bottom+13+j*15}" fill="{t["muted"]}" font-size="12">{escape(row)}</text>')
    lines.append('</g></svg>')
    return '\n'.join(lines)+'\n'
