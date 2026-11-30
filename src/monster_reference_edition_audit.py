#!/usr/bin/env python3
"""Compare three remaining reference-profile SHPs across floppy and CD DATA.

Compare every decoded graphical frame (excluding the service matrix), not
just the first sixteen reference cells. Use the same verified floppy palette
for both decodes; this does not establish CD runtime palette equivalence.
"""
import argparse
import csv
import hashlib
import json
import subprocess
import tempfile
from pathlib import Path

import numpy as np

from monster_reference_export import checked_input
from monster_residual_palette_audit import read_frame

HERE = Path(__file__).resolve().parent
CD_PATHS = {'necrosap': 'L23/NECROSAP.SHP', 'orc': 'MONSTER/ORC.SHP',
            'tcabalt': 'L27/TCABAL.SHP'}


def frame_ids(directory):
    return {int(p.stem.split('-')[1]) for p in directory.glob('raw-*.png')}


def audit(floppy, cd, report, probe):
    profiles = json.loads((HERE/'monster-reference-profiles.json').read_text())['profiles']
    with report.open('w', newline='') as f:
        w = csv.writer(f, delimiter='\t', lineterminator='\n')
        w.writerow(['profile', 'floppy_resource', 'cd_resource', 'floppy_sha256',
                    'cd_sha256', 'binary_equal', 'floppy_frames', 'cd_frames',
                    'matched_frames', 'missing_frames', 'dimension_mismatches',
                    'mask_mismatch_pixels', 'visible_index_mismatch_pixels',
                    'exact_frames'])
        for name, cd_path in CD_PATHS.items():
            p = profiles[name]
            fp = checked_input(floppy, p['shp'], p['shp_sha256'])
            cp = cd / cd_path
            pal = checked_input(floppy, p['palette'], p['palette_sha256'])
            hashes = [hashlib.sha256(src.read_bytes()).hexdigest() for src in (fp, cp)]
            with tempfile.TemporaryDirectory(prefix='lol-edition-audit-') as tmp:
                dirs = []
                for label, src in [('floppy', fp), ('cd', cp)]:
                    out = Path(tmp)/label
                    subprocess.run([str(probe), str(src), str(pal), str(out)],
                                   check=True, stdout=subprocess.DEVNULL)
                    dirs.append(out/'diagnostic')
                ids = [frame_ids(d) for d in dirs]
                common = ids[0] & ids[1]
                if not common:
                    raise ValueError(f'{name}: no common frames')
                dims = mask_diff = idx_diff = exact = 0
                for i in sorted(common):
                    a, b = [read_frame(d, i) for d in dirs]
                    if a[0].shape != b[0].shape:
                        dims += 1
                        continue
                    m = int(np.count_nonzero(a[0] != b[0]))
                    k = int(np.count_nonzero((a[1] != b[1]) & a[0] & b[0]))
                    mask_diff += m
                    idx_diff += k
                    exact += (m == 0 and k == 0)
                w.writerow([name, p['shp'], cd_path, *hashes, int(hashes[0] == hashes[1]),
                            len(ids[0]), len(ids[1]), len(common), len(ids[0]^ids[1]),
                            dims, mask_diff, idx_diff, exact])
                print(f'{name}: {exact}/{len(common)} equal graphical frames', flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for arg in ('floppy', 'cd', 'report'):
        p.add_argument(arg, type=Path)
    p.add_argument('--probe', type=Path, default=HERE/'lol-monster-probe')
    a = p.parse_args()
    audit(a.floppy, a.cd, a.report, a.probe.resolve())


if __name__ == '__main__':
    main()
