# SHP pixel masks: stage 0.6.65

## Why the old monster output lost pixels

The SHP drawing stream distinguishes two things:

* A zero **stream command** followed by its count skips that many transparent pixels.
* A nonzero **stream byte** draws one pixel. An optional per-shape colour table can remap that pixel to *any* palette index, including `0` or `255`.

The original `shapes.cpp` already records an independent `opaque[x] = 1` whenever it encounters a drawn pixel. However, in the `variants=true` branch used by `lol-monsters`, the code also assigned alpha zero if the **mapped palette index** was 0 or 255. It repeated this error when creating colour variants. As a result, the PNG alpha mask lost genuine sprite pixels, although the SHP decoder's original occupancy mask remained correct.

0.6.65 uses the stream occupancy for transparency: skipped pixels remain alpha zero, all drawn pixels get alpha 255, except for the existing FX treatment (alpha 80). RGB values remain based on the mapped colour index. Both alpha assignments in `shapes.cpp` are corrected.

Reference: https://github.com/KForestland/lands-of-lore-1-re/blob/main/docs/formats/shp.md (format, decoding rules and 10-byte shape header). Additional description of the frame-16 colour-remap table and overlay frames: https://moddingwiki.shikadi.net/wiki/Westwood_SHP_Format_(Lands_of_Lore).

## Verification (original English floppy game)

* `make -j3`: successful (GCC C++17).
* `lol-extract extract`: 15 archives, 1,213 resources, no text errors.
* `lol-monsters --unique`: 55 exports, 10 reused, no failures, before and after the patch.
* Compared alpha masks for 3,679 exported frame PNGs: 2,603 masks changed, 436,727 previously hidden pixels revealed. This includes generated colour variants and remap-table frames, not just actual displayed monster poses.
* MOLDER: for reference cells 0..15, composite alpha masks of `frame-i.png` with `frame-(17+i).png`. Before: reference 25,988, output 25,107, missing 881, extra 0. After: reference and output 25,988, missing 0, extra 0, all 16 identical.
* Broader `monster_reference_grid.py` diagnostic on 1,363 comparable cells (best-frame silhouette IoU): 755 improved, 603 unchanged, 5 worsened, the latter all reference **cell 16** (three ORC and two AMAZON/AMAZONQ), which is a special colour-remap table and should not be treated as an animated character frame. Comparisons of other reference cells are not all semantically verified (composed layers and palette differences can remain).
* Synthetic regression tests: explicit colour indices 0 and 255 opaque after mapping, RLE skips alpha 0; both ordinary and variant renderers agree; FX-alpha remains 80.

## Remaining work

* RGB equivalence and exact composition in the original game have **not** been established by this mask test.
* Colour index 0 is not generally a synonym for transparency; keep the occupancy mask for future refactors, remap logic and palette consumers.
* Frame 16 is a remap table, not an ordinary sprite; exclude it from animation-only statistics.
* TLC (level-specific effect blending) needs a separate treatment for pixel RGB blending, not a blanket alpha rule. See https://github.com/KForestland/lands-of-lore-1-re/blob/main/docs/formats/tlc.md.
* ZDoom forum reference was not readable in the research environment (access challenge). WestPak2 is a Windows/Delphi LoL1 viewer; XCC Mixer chiefly covers C&C Westwood formats. Neither was substituted for source-level SHP evidence.
