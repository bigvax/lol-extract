#!/usr/bin/env python3
"""Synthetic tests for diagnostic-only equipment composition and scoring."""
from pathlib import Path
import sys
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from monster_amazonq_reference_audit import overlay, score, geometry_search

mask = np.zeros((3, 4), dtype=bool)
mask[1, 1] = True
idx = np.zeros_like(mask, dtype=np.uint8)
idx[1, 1] = 58
lm = np.zeros_like(mask)
lm[0, 0] = lm[0, 1] = lm[2, 3] = True
li = np.zeros_like(idx)
li[0, 0], li[0, 1], li[2, 3] = 69, 70, 72
rgb = np.repeat(np.arange(256, dtype=np.int16)[:, None], 3, axis=1)
mm, ii = overlay(mask, idx, (lm, li), 1, 1)
assert mm.sum() == 2 and ii[1, 1] == 69 and ii[1, 2] == 70
assert mask.sum() == 1 and idx[1, 1] == 58
ref = np.zeros((3, 4, 4), dtype=np.uint8)
ref[mm, :3] = rgb[ii[mm]]
ref[mm, 3] = 255
assert score(mm, ii, ref, rgb) == (0, 0, 2, 0, 0)
assert geometry_search(mask, idx, (lm, li), ref, rgb, 2) == (1, 1, 1)
mm, ii = overlay(mask, idx, (lm, li), 1, 1, 69)
assert mm.sum() == 2 and ii[1, 1] == 58 and ii[1, 2] == 70
assert score(mm, ii, ref, rgb) == (0, 0, 2, 1, 33)
print('AMAZONQ diagnostic composition tests passed')
