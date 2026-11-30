import copy
import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from map_features import visible_faces
from map_object_profiles import object_preview
from map_render import svg_preview
import xml.etree.ElementTree as ET


class ObjectProfileTest(unittest.TestCase):
    def fixture(self):
        cells = [dict(block=b,x=b%32,y=b//32,walls=[0]*4,
                      automap_class='excluded',undefined_wall_ids=[]) for b in range(1024)]
        cells[33]['automap_class']='candidate'
        cells[34]['automap_class']='candidate'
        cells[34]['walls']=[0,0,0,1]
        records=[dict(id=i,automap_shape=s,automap=s,wall_flags=0,special_type=0) for i,s in ((0,31),(1,14),(2,10))]
        raw=dict(level=1,title={'ru':'Test','en':'Test'},cells=cells,legend=[],summary={},undefined_wall_ids=[],
                 wall_table={'records':records},resources={'CMZ':{'sha256':'fixture'}})
        face=dict(source=33,direction=1,target=34,before=[0,0,0,1],wall_id=1,before_shape=14,shape=10,
                  evidence={'kind':'inf-reference','alternative_ids':[2]})
        profiles={'level01':{'resources':{'CMZ':['fixture']},'faces':[face]}}
        return raw,profiles

    def test_overlay_does_not_mutate_static_data_or_debug(self):
        data,profiles=self.fixture(); before=copy.deepcopy(data)
        preview,reason=object_preview(data,Path('.'),profiles)
        self.assertIsNone(reason)
        self.assertEqual(data,before)
        self.assertEqual(preview['cells'],data['cells'])
        self.assertEqual(list(visible_faces(preview)),list(visible_faces(data)))
        old=[f for f in visible_faces(data) if f['block']==33 and f['direction_index']==1]
        new=[f for f in visible_faces(preview,object_overrides=True) if f['block']==33 and f['direction_index']==1]
        self.assertEqual(old[0]['shape'],14)
        self.assertEqual(new[0]['shape'],10)
        self.assertEqual(new[0]['wall_id'],1)
        for lang in ('ru','en'):
            for layout in ('cropped','grid','compact','auto'):
                self.assertEqual(svg_preview(data,lang,layout,debug=True),svg_preview(preview,lang,layout,debug=True))
                def mask(x):
                    return {e.get('data-block') for e in ET.fromstring(x).iter() if 'data-block' in e.attrib}
                self.assertEqual(mask(svg_preview(data,lang,layout)),mask(svg_preview(preview,lang,layout)))

    def test_invalid_hash_or_wall_rejects_entire_profile(self):
        for mutation in ('hash','before','alternative','duplicate'):
            with self.subTest(mutation=mutation):
                data,profiles=self.fixture(); before=copy.deepcopy(data)
                spec=profiles['level01']; face=spec['faces'][0]
                if mutation=='hash': spec['resources']['CMZ']=['different']
                elif mutation=='before': face['before']=[1,1,1,1]
                elif mutation=='alternative': face['evidence']['alternative_ids']=[1]
                else: spec['faces'].append(copy.deepcopy(face))
                preview,reason=object_preview(data,Path('.'),profiles)
                self.assertIs(preview,data)
                self.assertIsNotNone(reason)
                self.assertEqual(data,before)


if __name__=='__main__':
    unittest.main()
