#!/usr/bin/env python3
"""Export fixed empirical reference profiles from original game resources.
No reference images are needed to render. The optional comparison is read-only
and runs after rendering. These profiles are not game-engine settings.
"""
import argparse
import csv
import hashlib
import json
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

import numpy as np
from PIL import Image

from monster_amazonq_reference_audit import overlay
from monster_background_audit import recolor
from monster_residual_palette_audit import read_frame, tiles

HERE = Path(__file__).resolve().parent


class ProfileInputError(ValueError):
    """A missing or different input, not a decoding or configuration error."""

    def __init__(self, path, expected, actual, reason):
        self.path, self.expected, self.actual, self.reason = path, expected, actual, reason
        super().__init__(f'profile input {reason}: {path} (expected {expected}, actual {actual or "missing"})')


def checked_input(root, relative, digest, alternatives=()):
    # Only explicitly verified alternative digests are accepted.
    expected = (digest, *alternatives)
    if any(not isinstance(h, str) or len(h) != 64 or
           any(c not in "0123456789abcdef" for c in h) for h in expected):
        raise ValueError("invalid expected SHA-256")
    expected_text = ";".join(expected)
    p = root / relative
    try:
        actual = hashlib.sha256(p.read_bytes()).hexdigest()
    except FileNotFoundError as exc:
        raise ProfileInputError(p, expected_text, '', 'missing') from exc
    if actual not in expected:
        raise ProfileInputError(p, expected_text, actual, 'checksum mismatch')
    return p


def check_profiles(root, names, profiles, skip_mismatched=False):
    """Check both inputs for each profile before rendering any image."""
    accepted, skipped = [], []
    for name in names:
        profile = profiles[name]
        errors = []
        for key in ('shp', 'palette'):
            try:
                checked_input(root, profile[key], profile[key+'_sha256'],
                              profile.get(key+'_sha256_alternatives', ()))
            except ProfileInputError as exc:
                if not skip_mismatched:
                    raise
                errors.append([name, key, profile[key], exc.reason, exc.expected, exc.actual])
        if errors:
            skipped.extend(errors)
        else:
            accepted.append(name)
    return accepted, skipped


def write_skipped(stage, skipped):
    with (stage/'skipped-profiles.tsv').open('w', newline='', encoding='utf-8') as f:
        w = csv.writer(f, delimiter='\t', lineterminator='\n')
        w.writerow(['profile', 'input_type', 'input', 'reason', 'expected_sha256', 'actual_sha256'])
        w.writerows(skipped)


def prepare_palette(palette, profile):
    b = palette.read_bytes()
    if len(b) != 768 or max(b) > 63:
        raise ValueError('expected 768-byte VGA palette')
    rgb = np.frombuffer(b, np.uint8).reshape(256, 3).astype(np.int32)
    rgb[:128] = rgb[:128] * profile['brightness_factor'] // 256
    alpha = profile.get('alpha', 255)
    if type(alpha) is not int or not 1 <= alpha <= 255:
        raise ValueError('profile alpha must be an integer in 1..255')
    rgba = np.column_stack((rgb*4, np.full(256, alpha))).astype(np.uint8)
    for k, value in profile.get('rgba_overrides', {}).items():
        rgba[int(k)] = value
    return rgba


def render_frame(d, frame, profile, rgba, lut):
    base_rule = profile.get('base_frame_by_frame', {}).get(str(frame))
    source_frame = base_rule['frame'] if base_rule else frame
    base = read_frame(d, source_frame)
    if base is None:
        raise ValueError(f'missing base frame {source_frame}')
    mask, indices = base
    if base_rule:
        # Empirical atlas cell substitution, not an animation rule.
        dx, dy = base_rule.get('dx', 0), base_rule.get('dy', 0)
        if type(source_frame) is not int or source_frame < 0 or type(dx) is not int or type(dy) is not int:
            raise ValueError('invalid base frame substitution')
        mask, indices = overlay(np.zeros_like(mask), np.zeros_like(indices), base, dx, dy)
    indices = lut[indices]
    layer = profile['layers'].get(str(frame))
    if layer:
        raw = read_frame(d, layer['frame'])
        if raw is None:
            raise ValueError(f'missing equipment frame {layer["frame"]}')
        mask, indices = overlay(mask, indices, raw, layer['dx'], layer['dy'],
                                layer.get('exclude_index'))
    out = rgba[indices].copy()
    out[~mask] = 0
    out[out[:, :, 3] == 0] = 0
    return out


def frame_lut(lut, profile, frame):
    """Apply empirical background output only to mapped sentinel 255.

    A per-frame result represents a fitted background effect, not a claim
    about the original scene. Explicit ordinary index 0 is not modified.
    """
    overrides = profile.get('background_result_by_frame', {})
    if not profile['background_zero']:
        if overrides:
            raise ValueError('background overrides require background_zero')
        return lut
    result = overrides.get(str(frame), 0)
    if type(result) is not int or not 0 <= result <= 255:
        raise ValueError('background result must be an integer in 0..255')
    mapped = lut.copy()
    mapped[lut == 255] = result
    return mapped


def render_profile(root, name, profile, probe, stage):
    shp = checked_input(root, profile['shp'], profile['shp_sha256'],
                        profile.get('shp_sha256_alternatives', ()))
    pal = checked_input(root, profile['palette'], profile['palette_sha256'],
                        profile.get('palette_sha256_alternatives', ()))
    rgba = prepare_palette(pal, profile)
    output = stage / name
    output.mkdir()
    with tempfile.TemporaryDirectory(prefix='lol-reference-probe-') as tmp:
        p = Path(tmp) / 'frames'
        subprocess.run([str(probe), str(shp), str(pal), str(p)], check=True,
                       stdout=subprocess.DEVNULL)
        d = p / 'diagnostic'
        lut = recolor(d, profile['variant'])
        for rule in profile.get('variant_ranges', []):
            s = slice(rule['first'], rule['last']+1)
            lut[s] = recolor(d, rule['variant'])[s]
        for i in range(16):
            pixels = render_frame(d, i, profile, rgba, frame_lut(lut, profile, i))
            im = Image.fromarray(pixels, 'RGBA')
            im.save(output / f'frame-{i:02d}.png', optimize=True)
            im.save(output / f'frame-{i:02d}.webp', lossless=True, method=6)
    print(f'{name}: 16 PNG + 16 lossless WebP', flush=True)


def compare(stage, names, reference):
    with zipfile.ZipFile(reference) as z, (stage/'reference-audit.tsv').open('w', newline='') as f:
        w = csv.writer(f, delimiter='\t', lineterminator='\n')
        w.writerow(['profile','frame','visible_pixels','mask_missing','mask_extra',
                    'rgba_mismatch_visible','webp_mismatch_pixels','exact',
                    'rgb_mismatch_visible','alpha_mismatch_visible'])
        for name in names:
            with Image.open(z.open(name+'.png')) as im:
                ref = np.array(im.convert('RGBA'))
            shape = np.array(Image.open(stage/name/'frame-00.png')).shape[:2]
            cells = tiles(ref, shape)
            if len(cells) != 16:
                raise ValueError(f'{name}: reference has fewer than 16 cells')
            for i, target in enumerate(cells):
                with Image.open(stage/name/f'frame-{i:02d}.png') as im:
                    a = np.array(im.convert('RGBA'))
                with Image.open(stage/name/f'frame-{i:02d}.webp') as im:
                    b = np.array(im.convert('RGBA'))
                am, tm = a[:,:,3] > 0, target[:,:,3] > 0
                common = am & tm
                missing, extra = int((tm & ~am).sum()), int((am & ~tm).sum())
                mismatch = int(np.any(a[common] != target[common], axis=1).sum())
                webp = int(np.any(a != b, axis=2).sum())
                w.writerow([name,i,int(tm.sum()),missing,extra,mismatch,webp,
                            int(missing+extra+mismatch+webp == 0),
                            int(np.any(a[common,:3] != target[common,:3], axis=1).sum()),
                            int((a[common,3] != target[common,3]).sum())])


FIT_FIELDS = ('visible_pixels', 'mask_missing', 'mask_extra', 'rgba_mismatch_visible',
              'webp_mismatch_pixels', 'rgb_mismatch_visible', 'alpha_mismatch_visible')


def audit_summary(path):
    summaries = {}
    with path.open() as f:
        for row in csv.DictReader(f, delimiter='\t'):
            fit = summaries.setdefault(row['profile'], dict(frames=0, exact_frames=0,
                                           **{k:0 for k in FIT_FIELDS}))
            fit['frames'] += 1
            fit['exact_frames'] += int(row['exact'])
            for key in FIT_FIELDS:
                fit[key] += int(row[key])
    return summaries


def write_catalog(stage, names, profiles, verified=None):
    with (stage/'catalog.tsv').open('w', newline='') as f:
        w = csv.writer(f, delimiter='\t', lineterminator='\n')
        w.writerow(['profile','resource','palette','brightness_factor','variant','background_zero',
                    'layer_frames','status','assessment','frames','exact_frames',*FIT_FIELDS])
        for name in names:
            profile = profiles[name]
            fit = verified[name] if verified is not None else profile.get('reference_fit', {})
            status = ('exact' if fit.get('frames') == 16 and fit.get('exact_frames') == 16
                      else 'approximate' if fit else 'not-assessed')
            w.writerow([name, profile['shp'], profile['palette'], profile['brightness_factor'],
                        profile['variant'], int(profile['background_zero']), len(profile['layers']), status,
                        'current-audit' if verified is not None else 'stored-audit' if fit else '',
                        fit.get('frames',''), fit.get('exact_frames',''),
                        *(fit.get(k,'') for k in FIT_FIELDS)])


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('extracted', type=Path)
    p.add_argument('output', type=Path)
    selection = p.add_mutually_exclusive_group()
    selection.add_argument('--only', nargs='+', metavar='PROFILE')
    selection.add_argument('--exact-only', action='store_true',
                           help='export profiles with 16/16 exact frames in stored audit')
    p.add_argument('--probe', type=Path, default=HERE/'lol-monster-probe')
    p.add_argument('--verify', type=Path, metavar='REFERENCE_ZIP')
    p.add_argument('--skip-mismatched', action='store_true',
                   help='skip profiles with missing or mismatched SHP/palette; report them in skipped-profiles.tsv')
    a = p.parse_args()
    config = json.loads((HERE/'monster-reference-profiles.json').read_text())
    if config['schema'] != 1:
        p.error('unsupported reference profile schema')
    profiles = config['profiles']
    names = a.only or list(profiles)
    if a.exact_only:
        names = [n for n in names if profiles[n].get('reference_fit', {}).get('exact_frames') == 16]
        if not names:
            p.error('no profiles with 16 exact frames in stored audit')
    if len(set(names)) != len(names) or any(n not in profiles for n in names):
        p.error('select unique known profiles: '+', '.join(profiles))
    output = a.output.resolve()
    if output.exists():
        p.error('output already exists')
    if not a.probe.is_file():
        p.error('build lol-monster-probe first (make lol-monster-probe)')
    output.parent.mkdir(parents=True, exist_ok=True)
    try:
        names, skipped = check_profiles(a.extracted.resolve(), names, profiles, a.skip_mismatched)
        for name, key, relative, reason, expected, actual in skipped:
            print(f'warning: skipping {name}: {key} {reason}: {relative} '
                  f'(expected {expected}, actual {actual or "missing"})', file=sys.stderr)
        with tempfile.TemporaryDirectory(prefix='.lol-reference-', dir=output.parent) as tmp:
            stage = Path(tmp)/'output'
            stage.mkdir()
            for name in names:
                render_profile(a.extracted.resolve(), name, profiles[name], a.probe.resolve(), stage)
            (stage/'profiles.json').write_text(json.dumps({**config, 'profiles': {n:profiles[n] for n in names}}, indent=2)+'\n')
            verified = None
            if a.verify:
                compare(stage, names, a.verify)
                verified = audit_summary(stage/'reference-audit.tsv')
            write_catalog(stage, names, profiles, verified)
            if a.skip_mismatched:
                write_skipped(stage, skipped)
            stage.rename(output)
        print(f'{len(names)} profiles exported; {len({r[0] for r in skipped})} skipped')
    except (OSError, ValueError, KeyError, subprocess.CalledProcessError) as e:
        p.exit(1, f'error: {e}\n')


if __name__ == '__main__':
    main()
