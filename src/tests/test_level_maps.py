#!/usr/bin/env python3
import json
import struct
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import level_maps as m
import map_render as r
import map_features as f
from PIL import Image


def literal_lcw(data):
    return b''.join(bytes([0x80|len(data[i:i+63])])+data[i:i+63] for i in range(0,len(data),63))+b'\x80'


def cmz(data, compression=4):
    payload=literal_lcw(data) if compression==4 else data
    return struct.pack('<HHIH',8+len(payload),compression,len(data),0)+payload


class MapTest(unittest.TestCase):
    def test_script_preview_hash_and_raw_preservation(self):
        from map_script_profiles import script_preview
        cells=[dict(block=b,x=b%32,y=b//32,automap_class='excluded',walls=[1]*4,undefined_wall_ids=[]) for b in range(1024)]
        cells[33].update(automap_class='candidate',walls=[0]*4)
        cells[500].update(automap_class='unknown',walls=[42,0,42,0],undefined_wall_ids=[42])
        raw=dict(level=4,cells=cells,legend=[],undefined_wall_ids=[42],summary={},resources={'CMZ':{'sha256':'fixture','path':'LEVEL4.CMZ'}},wall_table={'records':[{'id':0,'automap_blocking_bits':0},{'id':1,'automap_blocking_bits':192}]})
        profiles={'4':dict(resources={'CMZ':['fixture']},patches=[dict(block=34,before=[1]*4,after=[0]*4)],hidden_blocks=[500],hidden_before={'500':[42,0,42,0]},reason='fixture')}
        original=json.dumps(raw)
        preview,reason=script_preview(raw,Path('.'),profiles)
        self.assertIsNone(reason)
        self.assertEqual(preview['cells'][34]['automap_class'],'candidate')
        self.assertEqual(preview['cells'][500]['automap_class'],'excluded')
        self.assertEqual(preview['undefined_wall_ids'],[])
        self.assertEqual(json.dumps(raw),original)
        profiles['4']['resources']['CMZ']=['wrong']
        fallback,reason=script_preview(raw,Path('.'),profiles)
        self.assertIs(fallback,raw)
        self.assertIn('differs',reason)

    def test_reference_display_preserves_source_and_fails_closed(self):
        from map_script_profiles import script_preview
        cells=[dict(block=b,x=b%32,y=b//32,automap_class='excluded',walls=[1]*4,undefined_wall_ids=[]) for b in range(1024)]
        for b in (33,34,400,500):
            cells[b].update(automap_class='candidate',walls=[0]*4)
        marker=dict(marker_x=20,marker_y=15,marker_valid=True,text_id=9,number=1)
        raw=dict(level=12,cells=cells,legend=[marker],undefined_wall_ids=[],summary={},resources={'CMZ':{'sha256':'fixture','path':'LEVEL12.CMZ'}},wall_table={'records':[{'id':0,'automap_blocking_bits':0},{'id':1,'automap_blocking_bits':192}]})
        ref=dict(blocks=[33,35,400,401],unresolved_openings=[401],hidden_marker_numbers=[1])
        profiles={'12':dict(resources={'CMZ':['fixture']},patches=[dict(block=35,before=[1]*4,after=[0]*4)],hidden_blocks=[],hidden_before={},reason='fixture',reference_display=ref)}
        original=json.dumps(raw)
        preview,reason=script_preview(raw,Path('.'),profiles)
        self.assertIsNone(reason)
        self.assertEqual(r.presentation_blocks(preview),{33,35,400})
        self.assertEqual(preview['cells'][401]['automap_class'],'excluded')
        self.assertEqual(preview['cells'][500]['walls'],[0]*4)
        self.assertEqual(preview['legend'],[])
        self.assertEqual(preview['script_preview']['reference_display']['hidden_markers'],[marker])
        self.assertEqual(json.dumps(raw),original)
        for key,value in [('blocks',[33,35,400,401,1024]),('unresolved_openings',[]),('hidden_marker_numbers',[])]:
            old=ref[key];ref[key]=value
            fallback,reason=script_preview(raw,Path('.'),profiles)
            self.assertIs(fallback,raw);self.assertIsNotNone(reason)
            ref[key]=old
        self.assertEqual(json.dumps(raw),original)

    def test_cave_one_profile_matches_script_operations(self):
        from map_script_profiles import load_script_profiles, script_preview
        spec=load_script_profiles()['6']
        self.assertEqual(set(spec['resources']),{'CMZ','WLL','XXX','INF','INI'})
        self.assertEqual(len(spec['resources']['INF']),2)
        self.assertEqual(spec['hidden_blocks'],[])
        expected={170:2,203:1,172:0,162:0,195:0,264:0,459:0,422:0,487:0,486:1}
        self.assertEqual({p['block']:p['after'][0] for p in spec['patches']},expected)
        for p in spec['patches']:
            op=p['operation']; b, direction, *args=op['arguments']
            self.assertEqual(b,p['block']); self.assertEqual(direction,-1)
            if op['opcode']==0:
                self.assertEqual(len(args),1)
                after=args[0]
            else:
                self.assertEqual(op['opcode'],52)
                a,c=args
                after=c if p['before'][0]==a else a
            self.assertEqual(p['after'],[after]*4)
        # All edits are display-only; a wrong before state must roll back
        # every earlier mutation, even with otherwise matching fingerprints.
        cells=[dict(block=b,x=b%32,y=b//32,automap_class='excluded',walls=[1]*4,undefined_wall_ids=[]) for b in range(1024)]
        for p in spec['patches']:
            cells[p['block']]['walls']=list(p['before'])
        ids={w for p in spec['patches'] for w in p['before']+p['after']}
        raw=dict(level=6,cells=cells,legend=[],undefined_wall_ids=[],summary={},resources={ext:{'sha256':hashes[0]} for ext,hashes in spec['resources'].items()},wall_table={'records':[dict(id=w,automap_blocking_bits=192 if w in (1,2,63) else 0) for w in ids]})
        original=json.dumps(raw)
        preview,reason=script_preview(raw,Path('.'),{'6':spec})
        self.assertIsNone(reason)
        for b,w in expected.items():
            self.assertEqual(preview['cells'][b]['walls'],[w]*4)
            self.assertEqual(preview['cells'][b]['automap_class'],'candidate' if w==0 else 'excluded')
        self.assertEqual(json.dumps(raw),original)
        raw['cells'][486]['walls']=[1]*4
        original=json.dumps(raw)
        fallback,reason=script_preview(raw,Path('.'),{'6':spec})
        self.assertIs(fallback,raw)
        self.assertIn('wall patch mismatch',reason)
        self.assertEqual(json.dumps(raw),original)

    def test_lcw_modes(self):
        # literal, relative overlap, absolute, long absolute, long fill
        self.assertEqual(m.lcw(b'\x81A\x00\x01\xc0\x00\x00\xff\x04\x00\x00\x00\xfe\x02\x00B\x80',13),b'A'*11+b'BB')
        for data,n in [(b'\x80',1),(b'\x82A',2),(b'\x00\x01',3),(b'\xfe\x04\x00A',3)]:
            with self.assertRaises(ValueError):m.lcw(data,n)

    def test_geometry_and_stride(self):
        for s in (4,9):
            row=bytes(range(s)); raw=struct.pack('<HHH',32,32,s)+row*1024
            for compression in (0,4):
                h,c=m.decode_cmz(cmz(raw,compression));self.assertEqual(h['stride'],s);self.assertEqual(len(c),1024);self.assertEqual(c[-1],list(row))
        with self.assertRaises(ValueError):m.decode_cmz(cmz(raw[:-1]))

    def test_wall_override_and_unknown(self):
        w=struct.pack('<H',2)+struct.pack('<6H',0,0,0,0,128,63)+struct.pack('<6H',1,1,0,0,7,255)+struct.pack('<6H',1,2,65534,5,7,13)
        t,l=m.decode_wll(w);self.assertEqual(len(t['records']),3);self.assertEqual(l[1]['decoration_signed'],-2)
        self.assertEqual(m.cell_class([0,1,0,0],l),'candidate');self.assertEqual(m.cell_class([0,2,0,0],l),'unknown')
        with self.assertRaises(ValueError):m.decode_wll(w+b'\0')

    def test_legend_native_ids(self):
        tables={'ru':{464:'ФОНТАН'},'en':{464:'FOUNTAIN'}}
        raw=struct.pack('<6H',13,13,1,13,14,0x41d0)+struct.pack('<6H',0,1,6,0,1,65535)
        a=m.decode_xxx(raw,tables,{},'ru');self.assertEqual(a[0]['text']['ru'],'ФОНТАН');self.assertEqual(a[0]['trigger_y'],14);self.assertIsNone(a[1]['text']['ru'])

    def test_layout_keeps_diagnostics_and_coordinates(self):
        cells=[dict(block=b,x=b%32,y=b//32,automap_class='excluded',walls=[0]*4,undefined_wall_ids=[]) for b in range(1024)]
        for b in (0,1,31,32,500): cells[b]['automap_class']='candidate'
        cells[501]['automap_class']='unknown'
        cells[501]['undefined_wall_ids']=[57]
        cells[700]['undefined_wall_ids']=[42]
        marker=dict(marker_x=20,marker_y=20,marker_valid=True,text_id=1,number=1,text={'ru':'Метка','en':'Marker'})
        data=dict(cells=cells,legend=[marker],level=1,title={'ru':'Тест','en':'Test'},undefined_wall_ids=[42,57])
        expected={0,1,31,32,500,501,660,700}
        self.assertEqual(r.display_blocks(data),expected)
        parts=r.connected_fragments(data)
        self.assertEqual(parts[0],[0,1,32])  # no wrap from x=31 to x=0
        self.assertEqual(set().union(*map(set,parts)),expected)
        self.assertEqual(sum(map(len,parts)),len(expected))
        for layout in r.LAYOUTS:
            tree=ET.fromstring(r.svg_preview(data,'ru',layout,debug=True))
            self.assertEqual({int(el.attrib['data-block']) for el in tree.iter() if 'data-block' in el.attrib},expected)
            self.assertEqual({int(el.attrib['data-undefined-block']) for el in tree.iter() if 'data-undefined-block' in el.attrib},{501,700})
            self.assertEqual({int(el.attrib['data-marker-block']) for el in tree.iter() if 'data-marker-block' in el.attrib},{660})
        for b in range(0,320,3): cells[b]['automap_class']='candidate'
        self.assertEqual(r.choose_layout(data,'auto'),'grid')
        self.assertEqual(r.choose_layout(data,'compact'),'compact')

    def test_debug_presentation_alias(self):
        cells=[dict(block=b,x=b%32,y=b//32,automap_class='excluded',walls=[0]*4,undefined_wall_ids=[]) for b in range(1024)]
        cells[33]['automap_class']='candidate'
        cells[35]['automap_class']='unknown'
        cells[35]['undefined_wall_ids']=[42]
        marker=dict(marker_x=1,marker_y=1,marker_valid=True,text_id=0x41d0,number=1,shape=4,text={'ru':'ФОНТАН','en':'FOUNTAIN'})
        data=dict(cells=cells,legend=[marker],level=1,title={'ru':'Тест','en':'Test'},undefined_wall_ids=[42])
        for lang in ('ru','en'):
            for layout in r.LAYOUTS:
                clean=r.svg_preview(data,lang,layout)
                debug=r.svg_preview(data,lang,layout,debug=True)
                self.assertEqual(debug,r.svg_preview(data,lang,layout,fragments=True))
                for value in (r.LABELS[lang]['subtitle'],r.LABELS[lang]['legend'],r.LABELS[lang]['diagnostic'],r.LABELS[lang]['note'],'ID 0x41d0','X 1','data-undefined-block'):
                    self.assertNotIn(value,clean)
                for value in (r.LABELS[lang]['subtitle'],r.LABELS[lang]['legend'],'ID 0x41d0','data-undefined-block'):
                    self.assertIn(value,debug)
                self.assertIn(marker['text'][lang],clean)
                self.assertIn('data-marker-block="33"',clean)
                self.assertIn(r.LABELS[lang]['north']+' ↑',clean)

    def test_coordinate_axes_independent_of_debug(self):
        import re
        cells=[dict(block=b,x=b%32,y=b//32,automap_class='excluded',walls=[0]*4,undefined_wall_ids=[]) for b in range(1024)]
        for b in (33,34,65,700): cells[b]['automap_class']='candidate'
        data=dict(cells=cells,legend=[],level=1,title={'ru':'Test','en':'Test'},undefined_wall_ids=[])
        axes=re.compile(r'^<text [^>]*font-size="10" text-anchor="(?:middle|end)">\d+</text>\n?',re.M)
        for lang in ('ru','en'):
            for layout in r.LAYOUTS:
                for debug in (False,True):
                    shown=r.svg_preview(data,lang,layout,debug=debug,coords=True)
                    hidden=r.svg_preview(data,lang,layout,debug=debug,coords=False)
                    self.assertTrue(axes.search(shown))
                    self.assertFalse(axes.search(hidden))
                    self.assertEqual(axes.sub('',shown),hidden)
                    self.assertEqual(r.svg_preview(data,lang,layout,debug=debug),shown if debug else hidden)
                    self.assertEqual(r.svg_preview(data,lang,layout,fragments=debug),shown if debug else hidden)
                    self.assertEqual(r.svg_preview(data,lang,layout,fragments=debug,coords=False),hidden)

    def test_cropped_default_and_bounds(self):
        cells=[dict(block=b,x=b%32,y=b//32,automap_class='excluded',walls=[0]*4,undefined_wall_ids=[]) for b in range(1024)]
        for x,y in ((5,6),(5,7),(18,15),(19,15)):
            cells[y*32+x]['automap_class']='candidate'
        cells[4*32+9]['undefined_wall_ids']=[80]
        marker=dict(marker_x=21,marker_y=22,marker_valid=True,text_id=1,number=1,text={'ru':'Метка','en':'Marker'})
        data=dict(cells=cells,legend=[marker],level=1,title={'ru':'Тест','en':'Test'},undefined_wall_ids=[80])
        self.assertEqual(r.panels(data,'cropped')[0]['bounds'],(5,4,21,22))
        self.assertEqual(len(r.panels(data,'cropped')),1)
        self.assertEqual(r.panels(data,'grid')[0]['bounds'],(0,0,31,31))
        self.assertEqual(r.svg_preview(data,'ru'),r.svg_preview(data,'ru','cropped'))
        for mode in ('grid','cropped'):
            root=ET.fromstring(r.svg_preview(data,'ru',mode,debug=True))
            rects={int(e.attrib['data-block']):e.attrib for e in root.iter() if 'data-block' in e.attrib}
            self.assertEqual(set(rects),r.display_blocks(data))
            self.assertEqual(len(rects),6)
            a,b=rects[6*32+5],rects[15*32+19]
            self.assertEqual(float(b['x'])-float(a['x']),14*r.CELL)
            self.assertEqual(float(b['y'])-float(a['y']),9*r.CELL)
        for c in cells:
            c['automap_class']='excluded'; c['undefined_wall_ids']=[]
        data['legend']=[]; data['undefined_wall_ids']=[]
        self.assertEqual(r.panels(data,'cropped')[0]['bounds'],(0,0,31,31))
        self.assertEqual(r.panels(data,'cropped')[0]['blocks'],[])

    def test_fragment_annotations(self):
        cells=[dict(block=b,x=b%32,y=b//32,automap_class='excluded',walls=[0]*4,undefined_wall_ids=[]) for b in range(1024)]
        for b in (33,34,65,101,102,230): cells[b]['automap_class']='candidate'
        data=dict(cells=cells,legend=[],level=1,title={'ru':'Тест','en':'Test'},undefined_wall_ids=[])
        bounds=r.panels(data,'cropped')[0]['bounds']
        labels=r.fragment_annotations(data,bounds)
        self.assertEqual([a['count'] for a in labels],[3,2,1])
        self.assertEqual(len({a['slot'] for a in labels}),3)
        for a,part in zip(labels,r.connected_fragments(data)):
            self.assertIn(a['anchor'],part)
            self.assertNotIn(a['slot'],r.display_blocks(data))
            self.assertEqual(abs(a['slot']%32-a['anchor']%32)+abs(a['slot']//32-a['anchor']//32),1)
        for lang in ('ru','en'):
            for mode in r.LAYOUTS:
                svg=r.svg_preview(data,lang,mode,fragments=True)
                root=ET.fromstring(svg)
                marks=[e for e in root.iter() if 'data-map-component' in e.attrib]
                self.assertEqual(len(marks),3 if mode=='cropped' else 0)
                self.assertEqual({int(e.attrib['data-block']) for e in root.iter() if 'data-block' in e.attrib},r.display_blocks(data))
                if mode=='cropped': self.assertIn(r.LABELS[lang]['main_map'],svg)
                clean=r.svg_preview(data,lang,mode)
                clean_root=ET.fromstring(clean)
                self.assertNotIn('data-map-component',clean)
                self.assertNotIn(r.LABELS[lang]['main_map'],clean)
                self.assertNotIn(r.LABELS[lang]['fragment_note'],clean)
                self.assertNotIn(r.LABELS[lang]['fragment']+' 1',clean)
                self.assertNotIn('★',clean)
                self.assertEqual({int(e.attrib['data-block']) for e in clean_root.iter() if 'data-block' in e.attrib},{33,34,65})
        # A degenerate cropped row with two islands and only one free block.
        for c in cells: c['automap_class']='excluded'
        for b in (33,35): cells[b]['automap_class']='candidate'
        labels=r.fragment_annotations(data,r.panels(data,'cropped')[0]['bounds'])
        self.assertEqual(len(labels),2)
        self.assertEqual(sum(a['slot'] is None for a in labels),1)
        self.assertIn('Ф2: (3, 1)',r.svg_preview(data,'ru',fragments=True))
        self.assertNotIn('Ф2: (3, 1)',r.svg_preview(data,'ru'))
        cells[35]['automap_class']='excluded'
        self.assertEqual(r.fragment_annotations(data,r.panels(data,'cropped')[0]['bounds']),[])
        self.assertNotIn('data-map-component',r.svg_preview(data,'ru'))

    def test_unreferenced_fragments_debug_only(self):
        cells=[dict(block=b,x=b%32,y=b//32,automap_class='excluded',walls=[0]*4,undefined_wall_ids=[]) for b in range(1024)]
        # Main corridor; a room across a door, another across a secret;
        # a remote switch, two teleport/stair components, an outside XXX
        # marker, unresolved geometry and one unrelated remote component.
        main={33,34,35,66,67}
        across_door={37,38}
        across_secret={131,132}
        remote={300,301,500,501,700,701}
        orphan={900,901}
        for b in main|across_door|across_secret|remote|orphan:
            cells[b]['automap_class']='candidate'
        cells[36]['walls'][3]=13
        cells[99]['walls'][0]=22  # south from block 67
        cells[268]['walls'][2]=15 # north from block 300
        cells[501]['walls'][3]=17
        cells[701]['walls'][3]=26
        cells[800]['automap_class']='unknown'
        cells[800]['undefined_wall_ids']=[79]
        records=[dict(id=w,automap_shape=w,automap=w,wall_flags=0,special_type=0,raw_words=[w,0,0,0,0,w]) for w in (13,15,17,22,26)]
        records.append(dict(id=0,automap_shape=31,automap=31,wall_flags=0,special_type=0,raw_words=[0,0,0,0,0,31]))
        marker=dict(marker_x=1,marker_y=18,marker_valid=True,text_id=1,number=1,shape=4,text={'ru':'Метка','en':'Marker'})
        data=dict(cells=cells,legend=[marker],level=1,title={'ru':'Тест','en':'Test'},undefined_wall_ids=[79],wall_table={'records':records})
        original=json.dumps(data)
        expected=main|across_door|across_secret|remote|{800,577}
        self.assertEqual(r.presentation_blocks(data),expected)
        for lang in ('ru','en'):
            for mode in r.LAYOUTS:
                for coords in (True,False):
                    clean=ET.fromstring(r.svg_preview(data,lang,mode,coords=coords))
                    debug=ET.fromstring(r.svg_preview(data,lang,mode,debug=True,coords=coords))
                    blocks=lambda root:{int(e.attrib['data-block']) for e in root.iter() if 'data-block' in e.attrib}
                    self.assertEqual(blocks(clean),expected)
                    self.assertEqual(blocks(debug),expected|orphan)
                    features=lambda root:{(e.attrib['data-feature-shape'],e.attrib['data-source-block'],e.attrib['data-target-block']) for e in root.iter() if 'data-feature-shape' in e.attrib}
                    self.assertEqual(features(clean),features(debug))
                    self.assertTrue(any('data-marker-block' in e.attrib for e in clean.iter()))
        self.assertEqual(json.dumps(data),original)
        self.assertEqual(r.presentation_blocks(dict(data,route='emerald')),expected|orphan)

    def test_shared_forest_grid_selection(self):
        # Northern part is smaller; southern part carries unknown walls.
        # The choice must follow the local XXX anchors, not component size.
        cells=[dict(block=b,x=b%32,y=b//32,automap_class='excluded',walls=[0]*4,undefined_wall_ids=[]) for b in range(1024)]
        north={33,34,35}
        south={500,501,502,503,504}
        for b in north|south: cells[b]['automap_class']='candidate'
        cells[503].update(automap_class='unknown',undefined_wall_ids=[79])
        def make(level,marker,trigger):
            resources={ext:{'sha256':h} for ext,h in zip(('CMZ','WLL','XXX'),r.FOREST_RESOURCES[level])}
            return dict(level=level,cells=cells,resources=resources,undefined_wall_ids=[79],title={'ru':'Test','en':'Test'},legend=[dict(marker_x=marker%32,marker_y=marker//32,trigger_x=trigger%32,trigger_y=trigger//32,trigger_valid=True,marker_valid=True,text_id=1,number=1,shape=4,text={'ru':'Test','en':'Test'})])
        for level,marker,trigger,expected in ((2,33,34,north),(3,500,501,south)):
            data=make(level,marker,trigger)
            self.assertEqual(r.presentation_blocks(data),expected)
            original=json.dumps(data)
            for lang in ('ru','en'):
                for layout in r.LAYOUTS:
                    clean=r.svg_preview(data,lang,layout)
                    debug=r.svg_preview(data,lang,layout,debug=True)
                    blocks=lambda svg:{int(e.attrib['data-block']) for e in ET.fromstring(svg).iter() if 'data-block' in e.attrib}
                    self.assertEqual(blocks(clean),expected)
                    self.assertEqual(blocks(debug),north|south)
                    self.assertEqual(debug,r.svg_preview(data,lang,layout,fragments=True))
                    self.assertEqual('Unconfirmed area' in clean or 'Неуточнённый участок' in clean,level==3)
            self.assertEqual(json.dumps(data),original)
        data=make(2,33,34)
        data['resources']['CMZ']['sha256']='modified'
        self.assertEqual(r.presentation_blocks(data),north|south)
        data=make(2,33,500) # cross-component trigger: fail closed
        self.assertEqual(r.presentation_blocks(data),north|south)
        data=make(2,33,34)
        self.assertEqual(r.presentation_blocks(data,[dict(shape=15,block=500,target_block=501,wrapped=False)]),north|south)

    def test_static_wall_faces(self):
        cells=[dict(block=b,x=b%32,y=b//32,automap_class='excluded',walls=[0]*4,undefined_wall_ids=[]) for b in range(1024)]
        for b in (33,34,31): cells[b]['automap_class']='candidate'
        # Read the opposite face of the target, not the source face.
        cells[34]['walls'][3]=13
        cells[33]['walls'][1]=22
        cells[1]['walls'][2]=15
        cells[32]['walls'][3]=13  # index wrap across a row boundary
        cells[65]['walls'][0]=79  # undefined, must not invent a shape
        records=[dict(id=w,automap_shape=sh,automap=sh,wall_flags=fl,special_type=0,raw_words=[w,0,0,0,fl,sh]) for w,sh,fl in [(0,31,0),(13,13,1),(22,22,0),(15,15,1)]]
        data=dict(cells=cells,legend=[],level=1,title={'ru':'Тест','en':'Test'},undefined_wall_ids=[79],wall_table={'records':[dict(records[1],automap_shape=31,wall_flags=0),*records]})
        faces={(a['block'],a['direction_index']):a for a in f.visible_faces(data)}
        self.assertEqual(faces[33,1]['shape'],13)
        self.assertTrue(faces[33,1]['static_blocked'])
        self.assertTrue(faces[33,1]['inner'])
        self.assertEqual(faces[34,3]['shape'],22)
        self.assertFalse(faces[34,3]['static_blocked'])
        self.assertEqual(faces[33,0]['text_id'],0x420d)
        self.assertTrue(faces[31,1]['wrapped'])
        self.assertFalse(faces[31,1]['inner'])
        self.assertNotIn((33,2),faces)
        for lang in ('ru','en'):
            for layout in r.LAYOUTS:
                root=ET.fromstring(r.svg_preview(data,lang,layout))
                rendered={tuple(map(int,e.attrib['data-wall-face'].split(':'))):int(e.attrib['data-wall-shape']) for e in root.iter() if 'data-wall-face' in e.attrib}
                self.assertEqual(rendered,{k:v['shape'] for k,v in faces.items()})
        # Duplicate WLL ID uses the final record; another level's record
        # can never silently fill an undefined reference in this level.
        cells[65]['undefined_wall_ids']=[79]
        other=dict(level=2,wall_table={'records':[dict(records[0],id=79,raw_words=[79,0,0,0,0,31])]},cells=[])
        audit=list(f.unresolved_rows([data,other]))
        self.assertEqual(len(audit),1)
        self.assertEqual(audit[0]['distinct_records'],1)
        self.assertEqual(audit[0]['status'],'unresolved')

    def test_niche_open_recess(self):
        for direction in range(4):
            root=ET.fromstring(r.feature_symbol(14,20,20,direction=direction,edge=True,niche_fill='#123456'))
            self.assertEqual(len(root),2)
            self.assertEqual(root[0].get('fill'),'#123456')
            self.assertEqual(root[0].get('stroke'),'none')
            self.assertEqual(root[1].get('d'),'M-12 0H-8V-6H8V0H12')
            self.assertEqual(root[1].get('fill'),'none')
            self.assertEqual(root[1].get('stroke'),r.FEATURE_COLORS[14])
            self.assertEqual(root[1].get('stroke-width'),'3.8')
            self.assertIn(f'rotate({direction*90})',root.get('transform'))
        legend=ET.fromstring(r.feature_symbol(14,20,20))
        self.assertEqual(len(legend),1)
        self.assertEqual(legend[0].get('d'),'M-12 0H-8V-6H8V0H12')
        self.assertEqual(legend[0].get('stroke-width'),'3.8')

    def test_legend_fixed_dimensions(self):
        cells=[dict(block=b,x=b%32,y=b//32,automap_class='excluded',walls=[0]*4,undefined_wall_ids=[]) for b in range(1024)]
        cells[33]['automap_class']='candidate'
        marker=dict(marker_x=1,marker_y=1,marker_valid=True,text_id=1,number=1,shape=5,text={'ru':'Очень длинная подпись, которая должна переноситься на несколько строк '*4,'en':'Long landmark name that should wrap across several lines '*4})
        data=dict(cells=cells,legend=[marker],level=1,title={'ru':'Тест','en':'Test'},undefined_wall_ids=[])
        for lang in ('ru','en'):
            for layout in r.LAYOUTS:
                root=ET.fromstring(r.svg_preview(data,lang,layout))
                legend=next(e for e in root.iter() if e.get('data-legend')=='1')
                self.assertEqual(int(legend.get('data-legend-width')),r.LEGEND_WIDTH)
                self.assertEqual(int(legend.get('data-legend-row')),r.LEGEND_ROW)
                swatch=next(e for e in legend.iter() if e.get('data-legend-number')=='1')
                self.assertEqual(float(swatch.get('width')),r.LEGEND_SWATCH)
                self.assertEqual(float(swatch.get('height')),r.LEGEND_SWATCH)
                texts=[e for e in legend.iter() if e.tag.endswith('}text')]
                self.assertTrue(all(float(e.get('font-size')) in (r.LEGEND_FONT,r.LEGEND_SMALL_FONT,r.LEGEND_HEADING_FONT,r.LEGEND_NUMBER_FONT) for e in texts))
                self.assertTrue(all(float(e.get('y'))+5<float(root.get('height')) for e in texts))

    def test_uniform_canvas(self):
        self.assertEqual(r.uniform_canvas_size([(1624,1202),(816,850)]),(1680,1260))
        self.assertEqual(r.uniform_canvas_size([(2200,2000)]),(2720,2040))
        cells=[dict(block=b,x=b%32,y=b//32,automap_class='excluded',walls=[0]*4,undefined_wall_ids=[]) for b in range(1024)]
        for b in (33,34,65,500): cells[b]['automap_class']='candidate'
        data=dict(cells=cells,legend=[],level=1,title={'ru':'Тест','en':'Test'},undefined_wall_ids=[])
        for layout in r.LAYOUTS:
            for lang in ('ru','en'):
                for debug in (False,True):
                    native=ET.fromstring(r.svg_preview(data,lang,layout,debug=debug))
                    measured=r.svg_preview(data,lang,layout,debug=debug,measure=True)
                    self.assertEqual(measured,(int(native.get('width')),int(native.get('height'))))
                    size=r.uniform_canvas_size([measured])
                    tree=ET.fromstring(r.svg_preview(data,lang,layout,debug=debug,canvas_size=size))
                    self.assertEqual((int(tree.get('width')),int(tree.get('height'))),size)
                    self.assertEqual(tree.get('viewBox'),f'0 0 {size[0]} {size[1]}')
                    cells_of=lambda root:{e.get('data-block'):e for e in root.iter() if e.get('data-block') is not None}
                    a,b=cells_of(native),cells_of(tree)
                    self.assertEqual(set(a),set(b))
                    shifts={(float(b[k].get('x'))-float(a[k].get('x')),float(b[k].get('y'))-float(a[k].get('y'))) for k in a}
                    self.assertEqual(len(shifts),1)
                    for k in a:
                        self.assertEqual(b[k].get('width'),str(r.CELL))
                        self.assertEqual(b[k].get('height'),str(r.CELL))
                        self.assertEqual(b[k].get('fill'),a[k].get('fill'))
                    legend=next(e for e in tree.iter() if e.get('data-legend')=='1')
                    texts=[e for e in legend.iter() if e.tag.endswith('}text')]
                    native_legend=next(e for e in native.iter() if e.get('data-legend')=='1')
                    native_texts=[e for e in native_legend.iter() if e.tag.endswith('}text')]
                    self.assertEqual(len(texts),len(native_texts))
                    for a,b in zip(native_texts,texts):
                        self.assertEqual(float(b.get('x'))-float(a.get('x')),size[0]-measured[0])
                        self.assertEqual(b.get('y'),a.get('y'))
                        self.assertLess(float(b.get('y'))+5,size[1])
        with self.assertRaises(ValueError):
            r.svg_preview(data,'en',canvas_size=(1,1))

    def test_uniform_canvas_shared_background_and_top_alignment(self):
        cells=[dict(block=b,x=b%32,y=b//32,automap_class='excluded',walls=[0]*4,undefined_wall_ids=[]) for b in range(1024)]
        for b in (33,34,65): cells[b]['automap_class']='candidate'
        marker=dict(marker_x=1,marker_y=1,marker_valid=True,text_id=1,number=1,shape=5,text={'ru':'ЛЕС','en':'Forest'})
        data=dict(cells=cells,legend=[marker],level=1,title={'ru':'Тест','en':'Test'},undefined_wall_ids=[])
        for size in ((1680,1260),(2000,1500)):
            for lang in ('ru','en'):
                for coords in (False,True):
                    root=ET.fromstring(r.svg_preview(data,lang,coords=coords,canvas_size=size))
                    rects=[e for e in root.iter() if e.tag.endswith('}rect')]
                    self.assertEqual(sum(e.get('width')=='100%' and e.get('height')=='100%' and e.get('fill')==r.THEME['paper'] for e in rects),1)
                    self.assertFalse(any(e.get('fill')==r.THEME['field'] and e.get('rx')=='6' for e in rects))
                    floors=[e for e in rects if e.get('data-block') is not None]
                    self.assertEqual(len(floors),3)
                    legend=next(e for e in root.iter() if e.get('data-legend')=='1')
                    heading=next(e for e in legend.iter() if e.tag.endswith('}text'))
                    x0=min(float(e.get('x')) for e in floors)
                    x1=max(float(e.get('x'))+r.CELL for e in floors)
                    y0=min(float(e.get('y')) for e in floors)
                    self.assertEqual(y0,float(heading.get('y'))-r.LEGEND_HEADING_FONT)
                    self.assertLessEqual(abs((x0+x1)/2-float(heading.get('x'))/2),0.5)
                    self.assertEqual({e.get('width') for e in floors},{str(r.CELL)})
        native=ET.fromstring(r.svg_preview(data,'en'))
        self.assertTrue(any(e.get('fill')==r.THEME['field'] and e.get('rx')=='6' for e in native.iter()))

    def test_door_flags_do_not_outline_cells(self):
        cells=[dict(block=b,x=b%32,y=b//32,automap_class='excluded',walls=[0]*4,undefined_wall_ids=[]) for b in range(1024)]
        for b in (33,34,35,36): cells[b]['automap_class']='candidate'
        cells[34]['walls'][3]=13
        cells[34]['walls'][1]=13
        cells[36]['walls'][3]=31
        records=[dict(id=w,automap_shape=sh,automap=sh,wall_flags=fl,special_type=0,raw_words=[w,0,0,0,fl,sh]) for w,sh,fl in [(0,31,0),(13,13,1),(31,31,1)]]
        data=dict(cells=cells,legend=[],level=1,title={'ru':'Тест','en':'Test'},undefined_wall_ids=[],wall_table={'records':records})
        for lang in ('ru','en'):
            for layout in r.LAYOUTS:
                svg=r.svg_preview(data,lang,layout)
                root=ET.fromstring(svg)
                groups=[e for e in root.iter() if 'data-wall-face' in e.attrib]
                doors=[e for e in groups if e.attrib['data-wall-shape']=='13']
                barriers=[e for e in groups if e.attrib['data-wall-shape']=='31']
                self.assertEqual(len(doors),2)
                self.assertEqual(len(barriers),1)
                self.assertTrue(all(e.attrib['data-static-blocked']=='1' and not any(c.tag.endswith('}path') for c in e) for e in doors))
                self.assertEqual(barriers[0].get('data-static-blocked'),'1')
                self.assertFalse(any(c.tag.endswith('}path') for c in barriers[0]))
                self.assertEqual(len([e for e in root.iter() if e.attrib.get('data-feature-shape')=='13']),1)
                self.assertNotIn('Barrier' if lang=='en' else 'Преграда',svg)
                for kwargs in ({'debug':True}, {'fragments':True}):
                    diag=r.svg_preview(data,lang,layout,**kwargs)
                    self.assertIn('Barrier by WLL flag' if lang=='en' else 'Преграда по флагу WLL',diag)
                    dg=[e for e in ET.fromstring(diag).iter() if e.get('data-wall-shape')=='31']
                    self.assertEqual(len(dg),1)
                    self.assertTrue(any(c.tag.endswith('}path') for c in dg[0]))
                    self.assertFalse(any(c.tag.endswith('}path') for e in ET.fromstring(diag).iter() if e.get('data-wall-shape')=='13' for c in e))
                uniform=r.svg_preview(data,lang,layout,canvas_size=(1680,1260))
                self.assertNotIn('Barrier' if lang=='en' else 'Преграда',uniform)
        cells[36]['walls'][3]=0
        self.assertNotIn('Barrier by WLL flag',r.svg_preview(data,'en',debug=True))

    def test_native_feature_placements(self):
        def face(b,d,shape,target,inner=True,wrapped=False):
            return dict(block=b,direction_index=d,shape=shape,target_block=target,inner=inner,wrapped=wrapped)
        faces=[face(33,1,11,34),face(35,3,11,34),face(2,2,13,34),face(66,0,13,34),
               face(33,0,15,1,False),face(33,3,14,32,False),face(31,1,13,32,False,True),face(33,2,31,65)]
        positions=r.feature_placements(faces,None,{34})
        self.assertEqual(len(positions),5)
        centered=[p for p in positions if not p['edge']]
        self.assertEqual({(p['block'],p['shape']) for p in centered},{(34,11),(34,13)})
        door=next(p for p in centered if p['shape']==13)
        self.assertEqual((door['dx'],door['dy'],door['scale']),(0,-10,1))
        self.assertLessEqual(next(p for p in centered if p['shape']==11)['scale'],.58)
        wall=[p for p in positions if p['shape']==15][0]
        self.assertEqual((wall['block'],wall['dx'],wall['dy']),(33,0,-16))
        wrap=[p for p in positions if p['face']['wrapped']][0]
        self.assertEqual(wrap['block'],31)
        self.assertTrue(wrap['edge'])
        shared=r.feature_placements([face(33,1,11,34),face(34,0,22,2,False)],None,set())
        self.assertEqual((shared[1]['dx'],shared[1]['dy'],shared[1]['scale']),(0,-r.CELL,1))
        for shape in f.FEATURES:
            for direction in range(4):
                svg=r.feature_symbol(shape,20,20,direction=direction,edge=True)
                root=ET.fromstring(svg)
                self.assertEqual(root.attrib['data-feature-symbol'],str(shape))
                self.assertNotIn('<circle',svg)
                self.assertIn(r.FEATURE_COLORS[shape],svg)
                if shape in (13,14,15,18): self.assertIn(f'rotate({direction*90})',svg)

    def test_centered_secret_passage_and_native_teleporter(self):
        def face(b,d,target,inner=False,wrapped=False):
            return dict(block=b,direction_index=d,shape=22,target_block=target,inner=inner,wrapped=wrapped)
        target=34
        faces=[face(2,2,target),face(33,1,target),face(35,3,target),face(66,0,target)]
        for inner in (False,True):
            for item in faces: item['inner']=inner
            placements=r.feature_placements(faces,None,set())
            self.assertEqual(len(placements),1)
            obj=placements[0]
            self.assertEqual(obj['scale'],1)
            self.assertEqual(obj['edge'],not inner)
            self.assertEqual((obj['block']%32*r.CELL+obj['dx'],obj['block']//32*r.CELL+obj['dy']),
                             (target%32*r.CELL,target//32*r.CELL))
        for d,(dx,dy) in enumerate(r.DELTAS):
            b=33; target=b+dx+dy*32
            item,=r.feature_placements([face(b,d,target)],None,set())
            self.assertEqual((item['dx'],item['dy']),(dx*r.CELL,dy*r.CELL))
            self.assertTrue(item['outward'])
        wrapped,=r.feature_placements([face(31,1,32,wrapped=True)],None,set())
        self.assertEqual((wrapped['block'],wrapped['dx'],wrapped['dy']),(31,0,0))
        secret=ET.fromstring(r.feature_symbol(22,20,20))
        teleporter=ET.fromstring(r.feature_symbol(17,20,20))
        self.assertEqual(secret[0].text,'S')
        self.assertEqual(teleporter[0].text,'\u00a4')
        self.assertEqual(secret[0].get('font-size'),'28')
        self.assertEqual(teleporter[0].get('font-size'),'32')
        for symbol in (secret,teleporter):
            self.assertEqual(symbol[0].get('x'),'0')
            self.assertEqual(symbol[0].get('text-anchor'),'middle')
            self.assertEqual(symbol.get('transform'),'translate(20 20) rotate(0) scale(1)')
            self.assertIsNone(symbol[0].get('stroke'))

    def test_open_full_width_door(self):
        for direction in range(4):
            root=ET.fromstring(r.feature_symbol(13,20,20,direction=direction))
            self.assertEqual(len(root),1)
            path=root[0]
            self.assertEqual(path.tag,'path')
            self.assertEqual(path.get('d'),'M-16.0 -4H16.0 M-16.0 4H16.0')
            self.assertEqual(path.get('fill'),'none')
            self.assertEqual(path.get('stroke-linecap'),'butt')
            self.assertIn(f'rotate({direction*90}) scale(1)',root.get('transform'))
        def face(b,d,shape,target):
            return dict(block=b,direction_index=d,shape=shape,target_block=target,inner=True,wrapped=False)
        positions=r.feature_placements([face(2,2,13,34),face(33,1,13,34)],None,set())
        self.assertEqual(len(positions),2)
        self.assertTrue(all((p['dx'],p['dy'],p['scale'])==(0,0,1) for p in positions))
        positions=r.feature_placements([face(33,1,13,34),face(2,2,25,34)],None,set())
        door,stairs=positions
        self.assertEqual((door['dx'],door['dy'],door['scale']),(10,0,1))
        self.assertLess(stairs['dx'],0)

    def test_side_door_in_empty_neighbor(self):
        b=16*32+16
        for direction,(dx,dy) in enumerate(r.DELTAS):
            cells=[dict(block=i,x=i%32,y=i//32,automap_class='excluded',walls=[0]*4,undefined_wall_ids=[]) for i in range(1024)]
            cells[b]['automap_class']='candidate'
            target=b+dx+32*dy
            cells[target]['walls'][direction^2]=13
            records=[dict(id=w,automap_shape=sh,automap=sh,wall_flags=fl,special_type=0,raw_words=[w,0,0,0,fl,sh]) for w,sh,fl in [(0,31,0),(13,13,1)]]
            data=dict(cells=cells,legend=[],level=1,title={'ru':'Test','en':'Test'},undefined_wall_ids=[],wall_table={'records':records})
            item,=r.feature_placements(list(f.visible_faces(data)),cells,set())
            self.assertTrue(item['edge'] and item['outward'])
            self.assertEqual((item['block'],item['dx'],item['dy'],item['scale']),(b,dx*32,dy*32,1))
            fallback,=r.feature_placements(list(f.visible_faces(data)),cells,{target})
            self.assertFalse(fallback['outward'])
            self.assertEqual((fallback['dx'],fallback['dy']),(dx*16,dy*16))
            self.assertEqual(ET.fromstring(r.feature_symbol(13,0,0,edge=True,outward=False))[0].get('d'),'M-11 -4H11 M-11 4H11')
            for mode in r.LAYOUTS:
                root=ET.fromstring(r.svg_preview(data,'en',mode))
                cell=next(e for e in root.iter() if e.get('data-block')==str(b))
                x,y=int(cell.get('x')),int(cell.get('y'))
                self.assertEqual(cell.get('stroke'),r.THEME['grid'])
                self.assertFalse(any(e.get('data-door-wall-gap') or e.get('data-door-grid-gap') for e in root.iter()))
                self.assertEqual({int(e.get('data-block')) for e in root.iter() if e.get('data-block')},{b})
                obj=next(e for e in root.iter() if e.get('data-feature-shape')=='13')
                self.assertEqual(obj.get('data-feature-edge'),'1')
                symbol=next(e for e in obj.iter() if e.get('data-feature-symbol')=='13')
                self.assertEqual(symbol.get('transform'),f'translate({float(x+16+dx*32)} {float(y+16+dy*32)}) rotate({direction*90}) scale(1)')
                self.assertEqual(symbol[0].tag.split('}')[-1],'rect')
                self.assertEqual(symbol[0].get('width'),'26')
                self.assertEqual(symbol[0].get('height'),'10')
                self.assertEqual(symbol[0].get('fill'),'none')
                self.assertTrue(any(e.text=='Side door' for e in root.iter()))
                panel=next(e for e in root.iter() if e.get('data-fragment')=='1')[0]
                cx,cy=x+16+dx*32,y+16+dy*32
                hx,hy=(r.SIDE_DOOR_WIDTH/2,r.SIDE_DOOR_HEIGHT/2) if direction%2==0 else (r.SIDE_DOOR_HEIGHT/2,r.SIDE_DOOR_WIDTH/2)
                self.assertGreater(cx-hx-r.SIDE_DOOR_STROKE/2,float(panel.get('x')))
                self.assertGreater(cy-hy-r.SIDE_DOOR_STROKE/2,float(panel.get('y')))
                self.assertLess(cx+hx+r.SIDE_DOOR_STROKE/2,float(panel.get('x'))+float(panel.get('width')))
                self.assertLess(cy+hy+r.SIDE_DOOR_STROKE/2,float(panel.get('y'))+float(panel.get('height')))

    def test_compact_plate_and_pit(self):
        plate=ET.fromstring(r.feature_symbol(10,20,20))
        square=plate[0]
        self.assertEqual(square.tag,'rect')
        self.assertEqual(square.get('width'),square.get('height'))
        self.assertEqual(float(square.get('width')),12.4)
        self.assertEqual(float(square.get('x')), -float(square.get('width'))/2)
        self.assertEqual(square.get('x'),square.get('y'))
        pit=ET.fromstring(r.feature_symbol(11,20,20))
        self.assertEqual(pit[0].get('d'), 'M-6 -5.25L-3 -2.25 M6 -5.25L3 -2.25 M-6 5.25L-3 2.25 M6 5.25L3 2.25')
        self.assertEqual(len(pit),2)
        self.assertEqual(pit[0].get('stroke'),r.FEATURE_COLORS[11])
        self.assertEqual(pit[1].get('width'),'7.8')
        self.assertEqual(pit[1].get('height'),'6.3')

    def test_modern_stair_and_spin_symbols(self):
        up=ET.fromstring(r.feature_symbol(25,0,0))
        down=ET.fromstring(r.feature_symbol(26,0,0))
        self.assertEqual(up[0].get('d'),'M0 -11L11 1H3V11H-3V1H-11Z')
        self.assertEqual(down[0].get('d'),'M0 11L-11 -1H-3V-11H3V-1H11Z')
        for shape,symbol in ((25,up),(26,down)):
            self.assertEqual(symbol[0].get('fill'),r.FEATURE_COLORS[shape])
            self.assertEqual(symbol[0].get('stroke'),'none')
            self.assertEqual(len(symbol),1)
        spin=ET.fromstring(r.feature_symbol(23,0,0))
        self.assertEqual(len(spin),2)
        self.assertIn('A8 8',spin[0].get('d'))
        self.assertEqual(spin[0].get('stroke'),r.FEATURE_COLORS[23])
        self.assertEqual(spin[1].get('fill'),r.FEATURE_COLORS[23])
        # The exact same drawing is used by the map and legend.
        cells=[dict(block=b,x=b%32,y=b//32,automap_class='candidate',walls=[0]*4,undefined_wall_ids=[]) for b in range(1024)]
        data=dict(cells=cells,legend=[])
        for lang in ('ru','en'):
            lines,_=r.render_legend(data,lang,0,0,[],{},{},[23,25,26],False,False,False,False)
            legend=ET.fromstring(''.join(lines))
            for shape in (23,25,26):
                expected=ET.fromstring(r.feature_symbol(shape,0,0))
                actual=next(e for e in legend.iter() if e.get('data-feature-symbol')==str(shape))
                self.assertEqual([e.attrib for e in actual],[e.attrib for e in expected])

    def test_all_feature_symbols_have_no_light_outline(self):
        for shape in (*f.FEATURES,0):
            for edge in (False,True):
                for outward in (False,True):
                    for direction in range(4):
                        with self.subTest(shape=shape,edge=edge,outward=outward,direction=direction):
                            symbol=ET.fromstring(r.feature_symbol(shape,20,20,direction=direction,edge=edge,outward=outward))
                            for e in symbol.iter():
                                self.assertNotIn(e.get('stroke'), (r.THEME['paper'],'#ffffff','white'))
                                self.assertIsNone(e.get('paint-order'))
                            if shape==22:
                                self.assertEqual(len(symbol),1)

    def test_pit_clearance_from_wall_switch(self):
        # Pit remains centered. Outward switches end at the wall; the
        # shared-wall fallback is confined to the wall stroke.
        stroke_extent=2.025/2*2**.5
        extents=(6+stroke_extent,5.25+stroke_extent)
        b=34
        pit=dict(block=33,direction_index=1,shape=11,target_block=b,inner=True,wrapped=False)
        for d,(dx,dy) in enumerate(r.DELTAS):
            switch=dict(block=b,direction_index=d,shape=15,target_block=b+dx+32*dy,inner=False,wrapped=False)
            for inner in (False,True):
                switch['inner']=inner
                pp=r.feature_placements([pit,switch],None,set())
                self.assertEqual((pp[0]['dx'],pp[0]['dy']),(0,0))
                self.assertEqual((pp[1]['dx'],pp[1]['dy']),(16*dx,16*dy))
                self.assertEqual(pp[1]['outward'],not inner)
                root=ET.fromstring(r.feature_symbol(15,20,20,direction=d,edge=True,outward=not inner))
                self.assertEqual(len(root),1)  # no halo
                self.assertEqual(root[0].get('d'),'M-3 0H3' if inner else 'M0 -8V0')
                self.assertEqual(root[0].get('stroke-linecap'),'butt')
                self.assertEqual(root[0].get('stroke'),r.FEATURE_COLORS[15])
                self.assertEqual(float(root[0].get('stroke-width')),1.7 if inner else 3.5)
                self.assertIn(f'rotate({d*90})',root.get('transform'))
                axis=0 if dx else 1
                self.assertGreater(16-(.85 if inner else 0)-extents[axis],1)
            switch['inner']=False
            # A named cell beyond the wall must not be obscured either.
            pp=r.feature_placements([pit,switch],None,{switch['target_block']})
            self.assertFalse(pp[1]['outward'])
        alone=r.feature_placements([pit],None,set())[0]
        self.assertEqual((alone['dx'],alone['dy']),(0,0))

    def test_switch_legend_is_short_and_has_no_halo(self):
        root=ET.fromstring(r.feature_symbol(15,20,20,scale=.92))
        self.assertEqual(len(root),1)
        self.assertEqual(root[0].get('d'),'M0 -4V4')
        self.assertEqual(root[0].get('stroke'),r.FEATURE_COLORS[15])
        self.assertEqual(root[0].get('stroke-linecap'),'butt')

    def test_outward_switch_margins_and_fragment_slots(self):
        cells=[dict(block=b,x=b%32,y=b//32,automap_class='excluded',walls=[0]*4,undefined_wall_ids=[]) for b in range(1024)]
        for b in (33,35): cells[b]['automap_class']='candidate'
        data=dict(cells=cells,legend=[],level=1,title={'ru':'Тест','en':'Test'},undefined_wall_ids=[])
        switches=[dict(block=33,direction=0),dict(block=33,direction=3)]
        p,w,h=r.arrange(data,'cropped',switches)
        self.assertEqual((p[0]['pad_top'],p[0]['pad_left']),(8,8))
        p,w,h=r.arrange(data,'cropped',[])
        self.assertEqual((p[0]['pad_top'],p[0]['pad_left']),(0,0))
        labels=r.fragment_annotations(data,(1,1,3,1),{34})
        self.assertEqual(len(labels),2)
        self.assertTrue(all(a['slot'] is None for a in labels))

    def test_native_landmark_palette(self):
        palette=bytearray(768)
        for k in range(10): palette[3*(40+k):3*(40+k)+3]=bytes((k+1,63-k,20))
        cps=struct.pack('<HHIH',8+len(palette),0,0,len(palette))+palette
        count=48
        table=bytearray(struct.pack('<H',count)+bytes(4*count))
        for k in range(10):
            frame=11+4*k
            struct.pack_into('<I',table,2+4*frame,len(table)-2)
            # 2x2 monochrome local-palette sprite with transparent first pixel.
            pixels=bytes((0,1,1,1,1))
            local=bytes((0,40+k))+bytes(14)
            table+=struct.pack('<HBHBHH',3,2,2,2,10+len(local)+len(pixels),len(pixels))+local+pixels
        expected={k:(40+k,'#'+''.join(f'{v*255//63:02x}' for v in (k+1,63-k,20))) for k in range(10)}
        for comp in (0,4):
            shp=cmz(table,comp)
            self.assertEqual(m.landmark_palette(shp,cps),expected)
            with self.assertRaises(ValueError): m.landmark_palette(shp[:-1],cps)
            with self.assertRaises(ValueError): m.landmark_palette(shp,cps[:-1])
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            (root/'AUTOBUT.SHP').write_bytes(cmz(table))
            (root/'PARCH.CPS').write_bytes(cps)
            colors,rows=m.load_landmark_palette(root)
            self.assertEqual(colors,{k:v[1] for k,v in expected.items()})
            self.assertTrue(all(row['source']=='native' and len(row['autobut_sha256'])==64 for row in rows))
            (root/'PARCH.CPS').unlink()
            colors,rows=m.load_landmark_palette(root)
            self.assertEqual(colors,r.LANDMARK_COLORS)
            self.assertTrue(all(row['source']=='ru105-reference-fallback' for row in rows))

    def test_landmark_cells_and_feature_colors(self):
        cells=[dict(block=b,x=b%32,y=b//32,automap_class='excluded',walls=[0]*4,undefined_wall_ids=[]) for b in range(1024)]
        cells[33]['automap_class']='candidate'
        cells[34]['automap_class']='candidate'
        def mark(b,n,tid=1,valid=True,shape=0):
            return dict(marker_x=b%32,marker_y=b//32,marker_valid=valid,text_id=tid,number=n,shape=shape,text={'ru':'Метка','en':'Marker'})
        data=dict(cells=cells,legend=[mark(33,1,shape=7),mark(65,2,shape=5),mark(33,3,shape=4),mark(34,4,65535),mark(999,5,1,False)],level=1,title={'ru':'Тест','en':'Test'},undefined_wall_ids=[])
        original=json.dumps(data)
        for lang in ('ru','en'):
            for layout in r.LAYOUTS:
                root=ET.fromstring(r.svg_preview(data,lang,layout))
                rects={int(e.attrib['data-block']):e.attrib for e in root.iter() if 'data-block' in e.attrib}
                self.assertEqual(set(rects),{33,34,65})
                self.assertEqual(rects[33]['fill'],r.LANDMARK_COLORS[7])
                self.assertEqual(rects[65]['fill'],r.LANDMARK_COLORS[5])
                self.assertEqual(rects[65]['data-class'],'excluded')
                self.assertEqual(rects[34]['fill'],r.THEME['floor'])
                self.assertFalse(any('stroke-dasharray' in e.attrib for e in root.iter()))
                self.assertFalse(any('data-marker-outside' in e.attrib for e in root.iter()))
                debug=ET.fromstring(r.svg_preview(data,lang,layout,debug=True))
                self.assertEqual({int(e.attrib['data-marker-outside']) for e in debug.iter() if 'data-marker-outside' in e.attrib},{65})
                self.assertTrue(any('stroke-dasharray' in e.attrib for e in debug.iter()))
                self.assertNotIn('пунктир' if lang=='ru' else 'dashed',r.svg_preview(data,lang,layout))
                self.assertIn('пунктир' if lang=='ru' else 'dashed',r.svg_preview(data,lang,layout,debug=True))
                numbers={int(e.attrib['data-marker-block']):e for e in root.iter() if 'data-marker-block' in e.attrib}
                self.assertEqual({k:e.text for k,e in numbers.items()},{33:'1/3',65:'2'})
                self.assertTrue(all(e.attrib['fill']==r.marker_ink(rects[b]['fill']) for b,e in numbers.items()))
                self.assertEqual(numbers[33].attrib['fill'],'#ffffff')
                self.assertEqual(numbers[65].attrib['fill'],'#000000')
                legend={int(e.attrib['data-legend-number']):e.attrib for e in root.iter() if 'data-legend-number' in e.attrib}
                self.assertEqual(set(legend),{1,2,3})
                self.assertTrue(all(e['fill']==rects[int(e['data-legend-block'])]['fill'] for e in legend.values()))
        self.assertEqual(json.dumps(data),original)
        self.assertEqual(set(r.FEATURE_COLORS),set(f.FEATURES))
        self.assertEqual(r.FEATURE_COLORS[13],'#793430')
        self.assertEqual(r.FEATURE_COLORS[11],'#0c0c0c')
        def luminance(color):
            rgb=[int(color[i:i+2],16)/255 for i in (1,3,5)]
            linear=[v/12.92 if v<=.04045 else ((v+.055)/1.055)**2.4 for v in rgb]
            return sum(a*b for a,b in zip(linear,(.2126,.7152,.0722)))
        for color in set(r.FEATURE_COLORS.values()) | {r.THEME['marker'],r.UNKNOWN_FEATURE_COLOR}:
            self.assertGreaterEqual((luminance(r.THEME['marker_text'])+.05)/(luminance(color)+.05),4.5)
        for color in r.LANDMARK_COLORS.values():
            lo,hi=sorted((luminance(color),luminance(r.marker_ink(color))))
            self.assertGreaterEqual((hi+.05)/(lo+.05),4.5)
        for shape in f.FEATURES:
            self.assertIn(r.FEATURE_COLORS[shape],r.feature_symbol(shape,0,0))

    def test_raster(self):
        try:
            import cairosvg
        except ImportError:
            self.skipTest('optional CairoSVG unavailable')
        from PIL import ImageChops
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)/'extracted'; root.mkdir(); out=Path(td)/'maps'
            (root/'LANDS.ENG.tsv').write_text('529\tГлэдстоун\n464\tФОНТАН\n',encoding='utf-8')
            raw=struct.pack('<HHH',32,32,4)+b'\0'*4096
            (root/'LEVEL1.CMZ').write_bytes(cmz(raw));(root/'LEVEL1.WLL').write_bytes(struct.pack('<H6H',0,0,0,0,0,0,63))
            (root/'LEVEL1.XXX').write_bytes(struct.pack('<6H',13,13,1,13,14,0x41d0))
            self.assertEqual(m.main([str(root),str(out),'--level','1','--lang','ru']),0)
            with Image.open(out/'ru/png/level01.png') as a, Image.open(out/'ru/webp/level01.webp') as b:
                self.assertIsNone(ImageChops.difference(a.convert('RGB'),b.convert('RGB')).getbbox())
            svg_only=Path(td)/'svg-only'
            self.assertEqual(m.main([str(root),str(svg_only),'--level','1','--lang','ru','--svg-only']),0)
            self.assertTrue((svg_only/'ru/svg/level01.svg').is_file())
            self.assertFalse((svg_only/'ru/png').exists())
            self.assertFalse((svg_only/'ru/webp').exists())
            uniform=Path(td)/'uniform'
            self.assertEqual(m.main([str(root),str(uniform),'--level','1','--uniform-size']),0)
            for lang in ('ru','en'):
                with Image.open(uniform/lang/'png/level01.png') as a, Image.open(uniform/lang/'webp/level01.webp') as b:
                    self.assertEqual(a.size,r.UNIFORM_MIN_SIZE)
                    self.assertEqual(b.size,a.size)
                    self.assertIsNone(ImageChops.difference(a.convert('RGB'),b.convert('RGB')).getbbox())
                tree=ET.parse(uniform/lang/'svg/level01.svg').getroot()
                self.assertEqual((int(tree.get('width')),int(tree.get('height'))),r.UNIFORM_MIN_SIZE)
            fixed=Path(td)/'fixed'
            self.assertEqual(m.main([str(root),str(fixed),'--level','1','--uniform-canvas','1680x1260']),0)
            for lang in ('ru','en'):
                with Image.open(fixed/lang/'png/level01.png') as a, Image.open(fixed/lang/'webp/level01.webp') as b:
                    self.assertEqual(a.size,(1680,1260))
                    self.assertEqual(b.size,a.size)
                    self.assertIsNone(ImageChops.difference(a.convert('RGB'),b.convert('RGB')).getbbox())
                tree=ET.parse(fixed/lang/'svg/level01.svg').getroot()
                self.assertEqual((int(tree.get('width')),int(tree.get('height'))),(1680,1260))
            too_small=Path(td)/'too-small'
            self.assertEqual(m.main([str(root),str(too_small),'--level','1','--uniform-canvas','40x30','--svg-only']),1)
            self.assertFalse(too_small.exists())
            self.assertFalse(list(Path(td).glob('.too-small-*')))

    def test_fixed_canvas_1500(self):
        from PIL import ImageChops
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)/'extracted'; root.mkdir(); out=Path(td)/'maps'
            (root/'LANDS.ENG.tsv').write_text('529\tГлэдстоун\n464\tФОНТАН\n',encoding='utf-8')
            raw=struct.pack('<HHH',32,32,4)+b''.join(bytes([0 if 1<=b%32<=30 and 1<=b//32<=30 else 1])*4 for b in range(1024))
            (root/'LEVEL1.CMZ').write_bytes(cmz(raw))
            (root/'LEVEL1.WLL').write_bytes(struct.pack('<H12H',0,0,0,0,0,0,63,1,0,0,0,7,255))
            (root/'LEVEL1.XXX').write_bytes(struct.pack('<6H',13,13,1,13,14,0x41d0))
            try:
                import cairosvg
                options=[]
            except ImportError:
                options=['--svg-only']
            self.assertEqual(m.main([str(root),str(out),'--level','1','--uniform-canvas','1500x1125',*options]),0)
            for lang in ('ru','en'):
                tree=ET.parse(out/lang/'svg/level01.svg').getroot()
                self.assertEqual(tree.get('viewBox'),'0 0 1500 1125')
                legend=next(e for e in tree.iter() if e.get('data-legend')=='1')
                self.assertEqual(legend.get('data-legend-width'),'360')
                cells=[e for e in tree.iter() if e.get('data-block') is not None]
                self.assertEqual(len(cells),900)
                self.assertTrue(all(e.get('width')==e.get('height')=='32' for e in cells))
                if not options:
                    with Image.open(out/lang/'png/level01.png') as a, Image.open(out/lang/'webp/level01.webp') as b:
                        self.assertEqual(a.size,b.size)
                        self.assertEqual(a.size,(1500,1125))
                        self.assertIsNone(ImageChops.difference(a.convert('RGB'),b.convert('RGB')).getbbox())

    def test_integration(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)/'extracted'; root.mkdir(); out=Path(td)/'maps'
            (root/'LANDS.ENG.tsv').write_text('529\tГлэдстоун\n464\tФОНТАН\n',encoding='utf-8')
            raw=struct.pack('<HHH',32,32,4)+b'\0'*4096
            (root/'LEVEL1.CMZ').write_bytes(cmz(raw));(root/'LEVEL1.WLL').write_bytes(struct.pack('<H6H',0,0,0,0,0,0,63))
            (root/'LEVEL1.XXX').write_bytes(struct.pack('<6H',13,13,1,13,14,0x41d0))
            self.assertEqual(m.main([str(root),str(out),'--level','1']),0)
            self.assertTrue((out/'catalog.tsv').read_text().splitlines()[1].endswith('\tcropped'))
            d=json.loads((out/'data/level01.json').read_text());self.assertEqual(d['title']['ru'],'Глэдстоун');self.assertEqual(d['summary']['candidate_cells'],1024)
            for lang in ('ru','en'): ET.parse(out/lang/'svg/level01.svg')
            self.assertEqual(m.main([str(root),str(out),'--level','1']),1)

if __name__=='__main__':unittest.main()
