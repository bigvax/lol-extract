#!/usr/bin/env python3
"""Exercise the indexed plot routines, including background and zero cases."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import numpy as np
from monster_background_audit import plot37, plot52

fade = np.arange(256, dtype=np.uint8)
fade[1] = 0
fade[2] = 18
bgfade = np.arange(255, -1, -1, dtype=np.uint8)
for b in range(256):
    assert plot37(0, b, fade, bgfade) == b
    assert plot37(1, b, fade, bgfade) == b
    assert plot37(2, b, fade, bgfade) == 18
    assert plot37(255, b, fade, bgfade) == (255-b or b)
# PlotType52 does not treat mapped zero or 255 specially unless TLC says so.
t1 = np.full(256, 255, dtype=np.uint8)
t2 = np.zeros((20, 256), dtype=np.uint8)
t1[2] = 3
t1[255] = 19
t2[3] = bgfade
t2[19] = fade
for b in range(256):
    assert plot52(0, b, t1, t2) == 0
    assert plot52(1, b, t1, t2) == 1
    assert plot52(2, b, t1, t2) == bgfade[b]
    assert plot52(255, b, t1, t2) == fade[b]
print('PASS: 2048 indexed plot checks')
