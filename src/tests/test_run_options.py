#!/usr/bin/env python3
"""CLI routing and output protection tests; no original game or decoder required."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

RUN = Path(__file__).resolve().parents[2] / 'run.sh'
STUB = r'''#!/bin/bash
set -eu
name=${0##*/}
printf '%s' "$name" >> "$RUN_TEST_LOG"
printf ' %s' "$@" >> "$RUN_TEST_LOG"
printf '\n' >> "$RUN_TEST_LOG"
case "$name" in
    lol-extract)
        target="${@: -1}/GENERAL"
        mkdir -p "$target"
        cat game/GENERAL.PAK > "$target/LANDS.ENG.tsv"
        if [[ "$1" == --en ]]; then printf en; else printf ru; fi >> "$target/LANDS.ENG.tsv"
        echo manifest ;;
    level_maps.py|monster_reference_export.py|monster_animation.py) mkdir "$2" ;;
    lol-shapes|lol-export) mkdir "${@: -1}" ;;
    lol-level-palettes) mkdir "$1/level-palettes" ;;
    lol-monsters) mkdir "${@: -2:1}" ;;
    monster_compose.py) mkdir "$4" ;;
    monster_full_catalog.py) mkdir "$3" ;;
    monster_atlas.py) touch "$2" "${@: -1}" ;;
    *) echo stub ;;
esac
'''

class RunOptionsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        shutil.copy2(RUN, self.root / 'run.sh')
        self.src = self.root / 'src'; self.src.mkdir()
        (self.src / 'Makefile').touch()
        game = self.root / 'game'; game.mkdir()
        (game / 'GENERAL.PAK').write_bytes(b'fixture')
        bin_dir = self.root / 'bin'; bin_dir.mkdir()
        (bin_dir / 'python3').write_text('#!/bin/bash\nexec /bin/bash "$@"\n')
        (bin_dir / 'python3').chmod(0o755)
        self.log = self.root / 'calls.log'
        self.env = dict(os.environ, RUN_TEST_LOG=str(self.log), PATH=str(bin_dir)+os.pathsep+os.environ['PATH'])
        self.env.pop('MAP_LAYOUT', None)
        self.env.pop('MAP_RASTER', None)
        for name in ('make', 'lol-extract', 'lol-items', 'lol-shapes', 'lol-export', 'lol-emc', 'lol-level-palettes', 'lol-monsters', 'lol-shp-audit', 'level_maps.py', 'monster_fx_flags.py', 'monster_reference_export.py', 'monster_animation.py', 'monster_compose.py', 'monster_full_catalog.py', 'monster_atlas.py'):
            dest = (bin_dir if name == 'make' else self.src) / name
            dest.write_text(STUB); dest.chmod(0o755)

    def invoke(self, *args, expected=0):
        self.log.write_text('')
        p = subprocess.run([str(self.root/'run.sh'), *args], cwd=self.root.parent, env=self.env, text=True, capture_output=True)
        self.assertEqual(p.returncode, expected, p.stdout+p.stderr)
        return self.log.read_text()

    def test_default_all(self):
        log = self.invoke()
        for name in ('level_maps.py', 'lol-items', 'lol-monsters', 'monster_animation.py', 'lol-shp-audit'):
            self.assertIn(name, log)
        self.assertIn('lol-extract extract game', log)
        self.assertIn('all\n', log)
        self.assertIn('--layout cropped',log)
        self.assertNotIn('--fragments',log)
        self.assertNotIn('--debug',log)
        self.assertNotIn('--no-coords',log)

    def test_raster_default_and_overrides(self):
        self.assertIn('--layout cropped --raster',self.invoke('--map'))
        shutil.rmtree(self.root/'output/maps')
        self.assertIn('--svg-only',self.invoke('--map','--svg-only'))
        shutil.rmtree(self.root/'output/maps')
        self.env['MAP_RASTER']='0'
        self.assertIn('--svg-only',self.invoke('--map'))
        shutil.rmtree(self.root/'output/maps')
        self.assertIn('--layout cropped --raster',self.invoke('--map','--raster'))
        shutil.rmtree(self.root/'output/maps')
        self.assertIn('--svg-only',self.invoke('--map','--raster','--svg-only'))

    def test_combination(self):
        log = self.invoke('--map', '--en', '--items')
        self.assertIn('lol-extract --en extract game', log)
        self.assertIn('level_maps.py', log); self.assertIn('lol-items', log)
        self.assertNotIn('lol-monsters', log); self.assertNotIn('lol-shp-audit', log)
        self.assertIn('--source-lang en', log)

    def test_monsters_only(self):
        log = self.invoke('--monsters', '--ru')
        self.assertIn('lol-monsters', log); self.assertIn('monster_animation.py', log)
        self.assertNotIn('level_maps.py', log); self.assertNotIn('lol-items', log)
        self.assertNotIn('lol-shp-audit', log)

    def test_explicit_all(self):
        log = self.invoke('--items', '--all', '--en')
        self.assertIn('level_maps.py', log); self.assertIn('lol-monsters', log)
        self.assertIn('lol-shp-audit', log)

    def test_reuse_protection(self):
        self.invoke('--map')
        log = self.invoke('--items')
        self.assertNotIn('lol-extract', log); self.assertNotIn('level_maps.py', log)
        self.assertTrue((self.root/'output/maps').is_dir())
        self.assertEqual(self.invoke('--map', expected=1), '')
        self.assertEqual(self.invoke('--en', '--monsters', expected=1), '')
        (self.root/'game/GENERAL.PAK').write_bytes(b'changed')
        self.assertEqual(self.invoke('--monsters', expected=1), '')

    def test_legacy_output(self):
        self.invoke('--map')
        (self.root/'output/source.sha256').unlink()
        log = self.invoke('--items')
        self.assertIn('lol-extract extract game output/.verify-source.', log)
        self.assertTrue((self.root/'output/source.sha256').is_file())
        self.assertFalse(list((self.root/'output').glob('.verify-source.*')))
        (self.root/'output/source.sha256').unlink()
        (self.root/'game/GENERAL.PAK').write_bytes(b'changed')
        log = self.invoke('--monsters', expected=1)
        self.assertNotIn('\nlol-monsters ', '\n' + log)
        self.assertFalse((self.root/'output/source.sha256').exists())

    def test_layout_options_and_precedence(self):
        self.env['MAP_LAYOUT']='grid'
        log=self.invoke('--map')
        self.assertIn('--layout grid',log)
        shutil.rmtree(self.root/'output/maps')
        log=self.invoke('--layout=compact','--map')
        self.assertIn('--layout compact',log)
        self.assertNotIn('lol-extract',log)
        shutil.rmtree(self.root/'output/maps')
        self.env['MAP_RASTER']='1'
        log=self.invoke('--map','--layout','auto')
        self.assertIn('--layout auto --raster',log)

    def test_uniform_size_option(self):
        log=self.invoke('--map','--uniform-size','--debug','--svg-only')
        self.assertIn('--layout cropped --debug --uniform-size --svg-only',log)
        shutil.rmtree(self.root/'output/maps')
        self.assertNotIn('--uniform-size',self.invoke('--map'))
        self.assertNotIn('level_maps.py',self.invoke('--monsters','--uniform-size'))

    def test_uniform_size_short_option(self):
        log=self.invoke('--map','-u','--debug','--svg-only')
        self.assertIn('--layout cropped --debug --uniform-size --svg-only',log)
        shutil.rmtree(self.root/'output/maps')
        log=self.invoke('-u','--map','--uniform-size')
        self.assertEqual(log.count('--uniform-size'),1)
        self.assertNotIn(' -u ',log)


    def test_uniform_1500_option(self):
        log=self.invoke('--map','-U','--svg-only')
        self.assertIn('--layout cropped --uniform-canvas 1500x1125 --svg-only',log)
        self.assertNotIn(' -U ',log)
        shutil.rmtree(self.root/'output/maps')
        log=self.invoke('--map','--uniform-1500','--debug')
        self.assertIn('--layout cropped --debug --uniform-canvas 1500x1125 --raster',log)
        self.assertNotIn('--uniform-size',log)
        shutil.rmtree(self.root/'output/maps')
        self.assertIn('--uniform-size --raster',self.invoke('--map','-U','-u'))
        shutil.rmtree(self.root/'output/maps')
        self.assertIn('--uniform-canvas 1500x1125 --raster',self.invoke('--map','-u','-U'))
        shutil.rmtree(self.root/'output/maps')
        self.assertNotIn('level_maps.py',self.invoke('--monsters','-U'))

    def test_fragment_option(self):
        log=self.invoke('--fragments','--map','--layout','cropped')
        self.assertIn('--layout cropped --debug',log)
        shutil.rmtree(self.root/'output/maps')
        log=self.invoke('--debug','--map','--layout','cropped')
        self.assertIn('--layout cropped --debug',log)
        shutil.rmtree(self.root/'output/maps')
        log=self.invoke('--map')
        self.assertNotIn('--fragments',log)
        self.assertNotIn('--debug',log)
        log=self.invoke('--monsters','--fragments')
        self.assertNotIn('level_maps.py',log)

    def test_no_coords_option(self):
        log=self.invoke('--no-coords','--map')
        self.assertIn('--layout cropped --no-coords',log)
        self.assertNotIn('--debug',log)
        shutil.rmtree(self.root/'output/maps')
        log=self.invoke('--fragments','--no-coords','--map')
        self.assertIn('--layout cropped --debug --no-coords',log)
        shutil.rmtree(self.root/'output/maps')
        log=self.invoke('--map')
        self.assertNotIn('--no-coords',log)
        log=self.invoke('--monsters','--no-coords')
        self.assertNotIn('level_maps.py',log)

    def test_coords_opt_in(self):
        log=self.invoke('--map','--coords')
        self.assertIn('--layout cropped --coords',log)
        self.assertNotIn('--debug',log)
        shutil.rmtree(self.root/'output/maps')
        log=self.invoke('--coords','--no-coords','--map')
        self.assertIn('--layout cropped --no-coords',log)
        shutil.rmtree(self.root/'output/maps')
        log=self.invoke('--no-coords','--coords','--fragments','--map')
        self.assertIn('--layout cropped --debug --coords',log)
        self.assertNotIn('--no-coords',log)
        shutil.rmtree(self.root/'output/maps')
        log=self.invoke('--map')
        self.assertNotIn('--coords',log)
        self.assertNotIn('--no-coords',log)

    def test_invalid_layout_before_export(self):
        self.assertEqual(self.invoke('--layout',expected=2),'')
        self.assertEqual(self.invoke('--map','--layout=unknown',expected=2),'')
        self.env['MAP_LAYOUT']='invalid'
        self.assertEqual(self.invoke('--map',expected=2),'')
        self.assertFalse((self.root/'output').exists())
        log=self.invoke('--map','--layout','cropped')
        self.assertIn('--layout cropped',log)

    def test_russian_help(self):
        p = subprocess.run([str(self.root/'run.sh'), '--help'], cwd=self.root.parent,
                           env=dict(self.env, LC_ALL='C'), encoding='utf-8', capture_output=True)
        self.assertEqual(p.returncode, 0)
        self.assertEqual(p.stderr, '')
        for title in ('\u0418\u0441\u043f\u043e\u043b\u044c\u0437\u043e\u0432\u0430\u043d\u0438\u0435',
                      '\u041e\u0444\u043e\u0440\u043c\u043b\u0435\u043d\u0438\u0435 \u043a\u0430\u0440\u0442',
                      '\u041f\u0440\u0438\u043c\u0435\u0440\u044b'):
            self.assertIn(title, p.stdout)
        for option in ('--ru', '--en', '--map', '--items', '--monsters', '--all',
                       '--layout', '-u', '--uniform-size', '-U', '--uniform-1500', '--debug', '--fragments',
                       '--coords', '--no-coords', '--svg-only', '--raster', '--help',
                       'cropped', 'grid', 'compact', 'auto', 'MAP_LAYOUT', 'MAP_RASTER',
                       'MONSTER_FRAME_MS'):
            self.assertIn(option, p.stdout)
        self.assertFalse((self.root/'output').exists())

    def test_russian_error_messages(self):
        for args, fragment in ((('--unknown',), '\u041d\u0435\u0438\u0437\u0432\u0435\u0441\u0442\u043d\u0430\u044f \u043e\u043f\u0446\u0438\u044f'),
                               (('--layout',), '\u041d\u0435 \u0443\u043a\u0430\u0437\u0430\u043d\u043e \u0437\u043d\u0430\u0447\u0435\u043d\u0438\u0435'),
                               (('--ru', '--en'), '\u0412\u044b\u0431\u0435\u0440\u0438\u0442\u0435')):
            p = subprocess.run([str(self.root/'run.sh'), *args], cwd=self.root.parent,
                               env=self.env, encoding='utf-8', capture_output=True)
            self.assertEqual(p.returncode, 2)
            self.assertIn(fragment, p.stderr)
            self.assertEqual(p.stdout, '')
        self.assertFalse((self.root/'output').exists())

    def test_help_and_invalid_options(self):
        self.assertEqual(self.invoke('--help'), '')
        self.assertEqual(self.invoke('--ru', '--en', expected=2), '')
        self.assertEqual(self.invoke('--unknown', expected=2), '')
        self.assertFalse((self.root/'output').exists())

if __name__ == '__main__':
    unittest.main()
