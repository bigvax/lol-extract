#!/usr/bin/env python3
"""Unit tests for empirical export, independent of game or atlas files."""
import hashlib
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from monster_reference_export import checked_input, prepare_palette, render_frame, write_catalog, frame_lut, check_profiles, write_skipped, ProfileInputError
from monster_background_audit import recolor

with TemporaryDirectory() as tmp:
    d = Path(tmp)
    assert np.array_equal(recolor(d, 0), np.arange(256, dtype=np.uint8))
    assert np.array_equal(recolor(d, 7), np.arange(256, dtype=np.uint8))
    pal = d/'palette.pal'
    pal.write_bytes(bytes([63])*768)
    digest = hashlib.sha256(pal.read_bytes()).hexdigest()
    assert checked_input(d, pal.name, digest) == pal
    try:
        checked_input(d, pal.name, '0'*64)
    except ValueError:
        pass
    else:
        raise AssertionError('checksum mismatch accepted')
    assert checked_input(d, pal.name, '0'*64, [digest]) == pal
    try:
        checked_input(d, pal.name, '0'*64, ['1'*64])
    except ProfileInputError as e:
        assert e.expected == '0'*64 + ';' + '1'*64
    else:
        raise AssertionError('unlisted alternate checksum accepted')
    profiles = {
        'ok': dict(shp=pal.name, palette=pal.name, shp_sha256=digest, palette_sha256=digest),
        'different': dict(shp=pal.name, palette=pal.name, shp_sha256='0'*64, palette_sha256=digest),
        'missing': dict(shp='missing.shp', palette='missing.pal', shp_sha256=digest, palette_sha256=digest),
    }
    try:
        check_profiles(d, list(profiles), profiles)
    except ProfileInputError:
        pass
    else:
        raise AssertionError('strict mode accepted mismatched input')
    accepted, skipped = check_profiles(d, list(profiles), profiles, True)
    assert accepted == ['ok'] and len(skipped) == 3
    assert skipped[0] == ['different', 'shp', pal.name, 'checksum mismatch', '0'*64, digest]
    assert skipped[1][-1] == '' and skipped[1][3] == 'missing'
    assert check_profiles(d, ['missing'], profiles, True)[0] == []
    alternate = dict(profiles['different'], shp_sha256_alternatives=[digest])
    assert check_profiles(d, ['alternate'], {'alternate': alternate}) == (['alternate'], [])
    write_skipped(d, skipped)
    assert 'actual_sha256' in (d/'skipped-profiles.tsv').read_text()
    profile = {'brightness_factor':224, 'rgba_overrides':{'13':[1,2,3,0]},
               'layers':{'0':{'frame':17,'dx':1,'dy':0,'exclude_index':69}}}
    rgba = prepare_palette(pal, profile)
    assert tuple(rgba[127]) == (220,220,220,255)
    assert tuple(rgba[128]) == (252,252,252,255)
    assert tuple(rgba[13]) == (1,2,3,0)
    translucent = prepare_palette(pal, {**profile, 'alpha':204})
    assert tuple(translucent[127]) == (220,220,220,204)
    assert tuple(translucent[13]) == (1,2,3,0)
    for invalid in (0, 256, 204.0, True):
        try:
            prepare_palette(pal, {**profile, 'alpha':invalid})
        except ValueError:
            pass
        else:
            raise AssertionError('invalid alpha accepted')
    for i, idx, mask in [(0,[[255,13,58,5]],[[1,1,1,0]]),
                         (17,[[0,69,70,0]],[[0,1,1,0]])]:
        Image.fromarray(np.array([[[0,0,0,255*m] for m in mask[0]]],np.uint8)).save(d/f'raw-{i}.png')
        (d/f'indices-{i}.bin').write_bytes(np.array(idx,np.uint8).tobytes())
    base_lut = np.arange(256, dtype=np.uint8)
    base_lut[42] = 255  # recolor result can also be the sentinel
    bg_profile = {'background_zero':True, 'background_result_by_frame':{'14':16}}
    for frame, expected in [(0,0),(14,16),(15,0)]:
        fitted = frame_lut(base_lut, bg_profile, frame)
        assert fitted[255] == fitted[42] == expected
        assert fitted[0] == 0 and fitted[16] == 16
        assert base_lut[255] == base_lut[42] == 255
    assert frame_lut(base_lut, {'background_zero':False}, 14) is base_lut
    for invalid in (-1, 256, True, 1.5):
        try:
            frame_lut(base_lut, {'background_zero':True, 'background_result_by_frame':{'14':invalid}},14)
        except ValueError:
            pass
        else:
            raise AssertionError('invalid background output accepted')
    lut = np.arange(256,dtype=np.uint8)
    lut[255] = 0
    result = render_frame(d, 0, profile, rgba, lut)
    assert tuple(result[0,0]) == tuple(rgba[0])
    assert tuple(result[0,1]) == (0,0,0,0)
    assert tuple(result[0,2]) == tuple(rgba[58])
    assert tuple(result[0,3]) == tuple(rgba[70])
    assert result.shape == (1,4,4)
    substitute = dict(profile, layers={}, base_frame_by_frame={'0':{'frame':17,'dx':-1,'dy':0}})
    translated = render_frame(d, 0, substitute, rgba, lut)
    assert tuple(translated[0,0]) == tuple(rgba[69])
    assert tuple(translated[0,1]) == tuple(rgba[70])
    assert not translated[0,2:].any()
    profile.update(shp='A.SHP',palette='palette.pal',variant=0,background_zero=True,
                   reference_fit={'frames':16,'exact_frames':16})
    write_catalog(d,['test'],{'test':profile})
    assert '\texact\tstored-audit\t16\t16\t' in (d/'catalog.tsv').read_text()
print('Reference export tests passed')
