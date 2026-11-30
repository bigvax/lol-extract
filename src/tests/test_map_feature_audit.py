"""Synthetic tests for reference-only shading and exact candidate discovery."""
import csv
import io
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from map_feature_audit import audit, matches, shade_colors


class FeatureAuditTest(unittest.TestCase):
    def palette(self):
        # Three distinct overlay steps: 40 -> 32 -> 26, plus black.
        return bytes([0, 0, 0, 40, 40, 40, 32, 32, 32, 26, 26, 26] + [0]*756)

    def test_native_overlay(self):
        self.assertEqual(shade_colors(self.palette())[(160,)*3],
                         {(160,)*3, (128,)*3, (104,)*3})
        self.assertEqual(shade_colors(self.palette(), 0)[(160,)*3], {(160,)*3})
        self.assertEqual(shade_colors(self.palette(), 1)[(160,)*3], {(160,)*3, (128,)*3})

    def test_invalid_palette(self):
        for palette, passes in [(b'\0', 2), (bytes([64])*768, 2), (self.palette(), -1)]:
            with self.assertRaises(ValueError):
                shade_colors(palette, passes)

    def test_black_pixels_not_independent_evidence(self):
        im = np.zeros((200, 320, 3), dtype=np.uint8)
        im[4, 5] = (128,)*3
        im[4, 6] = (12,)*3
        templates = {(15, 0): [(0, 0, (160,)*3), (1, 0, (160,)*3)]}
        self.assertEqual(matches(im, 0, 0, 15, (0, 0), templates), (0, 1, 2))
        self.assertEqual(matches(im, 0, 0, 15, (0, 0), templates,
                                 shade_colors(self.palette())), (1, 1, 2))

    def test_shading_only_confirms_existing_objects(self):
        # Two shaded switches. Only one is actually exported; the other must
        # not become a new reference candidate through relaxed matching.
        templates = {(15, d): [(0, 0, (160,)*3)] for d in range(4)}
        pixels = np.full((480, 640, 3), 255, dtype=np.uint8)
        for b in (0, 1):
            pixels[int(4.5*2.4), (5+7*b)*2+1] = (128,)*3
        png = io.BytesIO(); Image.fromarray(pixels).save(png, format='PNG')
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with zipfile.ZipFile(root/'maps.zip', 'w') as z:
                z.writestr('image001.png', png.getvalue())
            with (root/'geometry.tsv').open('w', newline='') as f:
                w = csv.writer(f, delimiter='\t')
                w.writerow(['reference', 'map', 'state', 'shift_x', 'shift_y'])
                w.writerow(['image001.png', 'level01', 'selected', 0, 0])
            with patch('map_feature_audit.CHECK', (15,)), \
                 patch('map_feature_audit.reference_cells', return_value={(0,0),(1,0)}), \
                 patch('map_feature_audit.svg_objects', return_value={(15,0,0):[(0,0)]}):
                args = (root/'maps.zip', root/'geometry.tsv', root, templates)
                exact = list(audit(*args))
                shaded = list(audit(*args, shade_colors(self.palette())))
        self.assertEqual([r['status'] for r in exact], ['export-not-confirmed'])
        self.assertEqual([r['status'] for r in shaded], ['native-shaded-template-match'])

    def test_alternate_door_only_confirms_exported_door(self):
        templates = {(13, d): [(0, 0, (160,)*3)] for d in range(4)}
        templates.update({(21, d): [(0, 0, (92,68,56))] for d in range(4)})
        pixels = np.full((480, 640, 3), 255, dtype=np.uint8)
        for b in (0, 1):
            pixels[int(4.5*2.4), (5+7*b)*2+1] = (92,68,56)
        png = io.BytesIO(); Image.fromarray(pixels).save(png, format='PNG')
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with zipfile.ZipFile(root/'maps.zip', 'w') as z:
                z.writestr('image001.png', png.getvalue())
            (root/'geometry.tsv').write_text('reference\tmap\tstate\tshift_x\tshift_y\nimage001.png\tlevel01\tselected\t0\t0\n')
            with patch('map_feature_audit.CHECK', (13,)), \
                 patch('map_feature_audit.reference_cells', return_value={(0,0),(1,0)}), \
                 patch('map_feature_audit.svg_objects', return_value={(13,1,1):[(0,1)]}):
                args = (root/'maps.zip', root/'geometry.tsv', root, templates)
                exact = list(audit(*args))
                alternate = list(audit(*args, shade_colors(self.palette())))
        self.assertEqual([r['status'] for r in exact], ['export-not-confirmed'])
        self.assertEqual([r['status'] for r in alternate], ['native-alternate-door-template-match'])
        self.assertEqual(alternate[0]['matched_black_total'], (1,0,1))


if __name__ == '__main__':
    unittest.main()
