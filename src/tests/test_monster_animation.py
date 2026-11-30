#!/usr/bin/env python3
"""Check numeric ordering, alpha, lossless playback and safe publication."""
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from monster_animation import export_animations, frame_paths, rgba, verify_animation


def rejects(fn, message):
    try:
        fn()
    except ValueError as exc:
        assert message in str(exc), str(exc)
    else:
        raise AssertionError(f"expected rejection: {message}")


with TemporaryDirectory() as temp:
    root = Path(temp)
    reference = root / "reference-monsters"
    monster = reference / "amazon"
    monster.mkdir(parents=True)
    # Deliberately write out of order, with partial alpha and repeated frames.
    for number in (0, 2, 1, 10, 3, 4, 9, 5, 6, 7, 8, 11):
        image = Image.new("RGBA", (17, 13), (0, 0, 0, 0))
        index = number if number != 2 else 1
        image.putpixel((index, 3), (30, 70, 200, 179))
        image.putpixel((index, 4), (170, 15, 90, 255))
        image.save(monster / f"frame-{number}.png")
        image.save(monster / f"frame-{number}.webp", lossless=True)
    paths = frame_paths(monster)
    assert [p.stem for p in paths] == [f"frame-{i}" for i in range(12)]
    out = root / "animation-monsters"
    results = export_animations(reference, out, 120)
    assert len(results) == 1 and results[0][:2] == ("amazon", 12)
    assert sorted(p.name for p in out.iterdir()) == ["amazon.webp"]
    with Image.open(out / "amazon.webp") as image:
        assert image.is_animated and image.info["loop"] == 0 and image.size == (17, 13)
    verify_animation(out / "amazon.webp", [rgba(p) for p in paths], 120)
    rejects(lambda: export_animations(reference, out), "output already exists")
    rejects(lambda: export_animations(reference, root / "bad-duration", 0), "duration")
    rejects(lambda: export_animations(reference, monster / "nested"), "outside")
    (monster / "frame-5.png").unlink()
    rejects(lambda: export_animations(reference, root / "bad-frames"), "missing or duplicate")
    assert not (root / "bad-frames").exists()
    empty = root / "empty"
    empty.mkdir()
    (empty / "catalog.tsv").write_text("profile\n")
    assert export_animations(empty, root / "empty-animations") == []
    assert list((root / "empty-animations").iterdir()) == []

print("Monster animation tests passed")
