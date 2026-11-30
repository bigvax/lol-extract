import copy
import json
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import cave_routes as c
import map_render as r


class CaveRoutesTest(unittest.TestCase):
    def fixture(self, n):
        profile = c.load_profiles()['levels'][str(n)]
        # Build a small independent synthetic baseline with the profile's
        # expected original walls at every patch location.
        cells = [dict(block=b,x=b%32,y=b//32,walls=[0]*4,automap_class='excluded',undefined_wall_ids=[]) for b in range(1024)]
        for spec in profile['routes'].values():
            for b in spec['cells']:
                cells[b]['automap_class']='candidate'
        ids={0,1,2,46}
        for spec in profile['routes'].values():
            for patch in spec['patches']:
                b=patch['block']; cells[b]['walls']=list(patch['before']); ids.update(patch['before']); ids.update(patch['after'])
                if patch['after']==[0]*4:
                    cells[b]['automap_class']='excluded'
        legend=[]
        if n==8:
            cells[254].update(walls=[24]*4,automap_class='candidate')
            cells[222]['walls']=[33]*4
            ids.update((24,33))
            legend=[dict(number=1,marker_x=30,marker_y=7,marker_valid=True,shape=4,text_id=16864,text={'ru':'ДРАРАКЛ','en':"DRARACLE'S LAIR"},trigger_x=30,trigger_y=7,trigger_valid=True)]
        return dict(level=n,cells=cells,legend=legend,title={'ru':'Пещера','en':'Caves'},summary={},
                    wall_table={'records':[dict(id=i,automap_shape={24:26,33:15}.get(i,31),automap={24:26,33:15}.get(i,31),special_type=0,wall_flags=0) for i in ids]},
                    undefined_wall_ids=[],resources={}),profile

    def test_profiles_and_render_masks(self):
        for n in (7,8):
            data,p=self.fixture(n); before=copy.deepcopy(data)
            variants=[c.build_route(data,route,p,'test') for route in c.NAMES]
            self.assertEqual(data,before)
            a,b=variants
            self.assertNotEqual(a['route']['visible_blocks'],b['route']['visible_blocks'])
            self.assertTrue(set(a['route']['visible_blocks']) & set(b['route']['visible_blocks']))
            for v in variants:
                self.assertEqual(r.display_blocks(v),set(v['route']['visible_blocks']) | ({254} if n==8 else set()))
                for lang in ('ru','en'):
                    for layout in r.LAYOUTS:
                        svg=r.svg_preview(v,lang,layout)
                        tree=ET.fromstring(svg)
                        self.assertIn(c.NAMES[v['route']['id']][lang],svg)
                        self.assertEqual({int(e.attrib['data-block']) for e in tree.iter() if 'data-block' in e.attrib},r.display_blocks(v))

    def test_hash_mismatch_falls_back(self):
        data,p=self.fixture(7); data['resources']={e:{'sha256':'wrong'} for e in ('CMZ','WLL','XXX')}
        variants,reason=c.route_previews(data,Path('.'),c.load_profiles())
        self.assertEqual(variants,[data]); self.assertIn('CMZ differs',reason)

    def test_patch_mismatch_rejected(self):
        data,p=self.fixture(7); data['cells'][130]['walls']=[0]*4
        with self.assertRaisesRegex(ValueError,'patch mismatch'):
            c.build_route(data,'emerald',p,'test')

    def test_draracle_landmark_overlay(self):
        data,p=self.fixture(8); before=copy.deepcopy(data)
        for route in c.NAMES:
            v=c.build_route(data,route,p,'test')
            self.assertEqual(v['cells'][254]['walls'],[24]*4)
            for layout in r.LAYOUTS:
                for lang in ('ru','en'):
                    for debug in (False,True):
                        svg=ET.fromstring(r.svg_preview(v,lang,layout,debug=debug))
                        faces={(e.get('data-feature-shape'),e.get('data-source-block'),e.get('data-target-block')) for e in svg.iter() if e.get('data-feature-shape')}
                        self.assertEqual(('26','253','254') in faces,debug)
                        self.assertEqual(('15','254','222') in faces,not debug)
                        self.assertTrue(any(e.get('data-marker-block')=='254' for e in svg.iter()))
        self.assertEqual(data,before)
