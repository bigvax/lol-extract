#!/usr/bin/env python3
"""Build looping, lossless WebP previews from reference monster PNG frames."""
import argparse
import re
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image, ImageChops

FRAME_NAME = re.compile(r"frame-(\d+)\.png")
DEFAULT_DURATION = 150


def frame_paths(directory):
    numbered = []
    for path in directory.iterdir():
        match = FRAME_NAME.fullmatch(path.name)
        if match and path.is_file():
            numbered.append((int(match[1]), path))
    numbered.sort(key=lambda entry: entry[0])
    if not numbered:
        raise ValueError(f"no PNG frames in {directory}")
    if [number for number, _ in numbered] != list(range(len(numbered))):
        raise ValueError(f"missing or duplicate frame numbers in {directory}")
    return [path for _, path in numbered]


def rgba(path):
    with Image.open(path) as image:
        return image.convert("RGBA")


def visible_equal(a, b):
    if a.size != b.size:
        return False
    ar, ag, ab, aa = a.split()
    br, bg, bb, ba = b.split()
    if ImageChops.difference(aa, ba).getbbox():
        return False
    mask = aa.point(lambda x: 255 if x else 0)
    return all(not ImageChops.multiply(ImageChops.difference(x, y), mask).getbbox()
               for x, y in ((ar, br), (ag, bg), (ab, bb)))


def verify_animation(path, frames, duration):
    """Check playback, including durations when libwebp merges identical frames."""
    with Image.open(path) as animation:
        if not animation.is_animated:
            # WebP encoders may collapse a sequence of identical frames to a
            # single static image. The visual result is the same.
            if not all(visible_equal(animation.convert("RGBA"), frame) for frame in frames):
                raise ValueError(f"unexpected static WebP: {path}")
            return animation.n_frames
        if animation.info.get("loop") != 0:
            raise ValueError(f"WebP does not loop indefinitely: {path}")
        source_index = 0
        for index in range(animation.n_frames):
            animation.seek(index)
            decoded = animation.convert("RGBA")
            delay = animation.info.get("duration", 0)
            if delay <= 0 or delay % duration:
                raise ValueError(f"unexpected frame duration in {path}, frame {index}: {delay}")
            for _ in range(delay // duration):
                if source_index >= len(frames) or not visible_equal(decoded, frames[source_index]):
                    raise ValueError(f"RGBA mismatch in {path}, source frame {source_index}")
                source_index += 1
        if source_index != len(frames):
            raise ValueError(f"incorrect total duration in {path}")
        return animation.n_frames


def export_animations(source, output, duration=DEFAULT_DURATION):
    if not 1 <= duration <= 60000:
        raise ValueError("duration must be between 1 and 60000 ms")
    source, output = Path(source).resolve(), Path(output).absolute()
    if not source.is_dir():
        raise ValueError(f"reference directory does not exist: {source}")
    if output.exists() or output.is_symlink():
        raise ValueError(f"output already exists: {output}")
    if source == output.resolve() or source in output.resolve().parents:
        raise ValueError("output must be outside the reference directory")
    if not output.parent.is_dir():
        raise ValueError(f"output parent does not exist: {output.parent}")
    directories = sorted(p for p in source.iterdir() if p.is_dir())
    if not directories and not (source / "catalog.tsv").is_file():
        raise ValueError(f"no reference profiles in {source}")
    results = []
    # Publish the directory only after all animations have passed verification.
    with TemporaryDirectory(prefix=".monster-animation-", dir=output.parent) as temporary:
        stage = Path(temporary) / "animations"
        stage.mkdir()
        for directory in directories:
            paths = frame_paths(directory)
            frames = [rgba(path) for path in paths]
            if any(frame.size != frames[0].size for frame in frames):
                raise ValueError(f"inconsistent frame dimensions in {directory}")
            dest = stage / f"{directory.name}.webp"
            frames[0].save(dest, format="WEBP", save_all=True,
                           append_images=frames[1:], duration=duration,
                           loop=0, lossless=True, quality=75, method=3,
                           background=(0, 0, 0, 0), allow_mixed=False)
            encoded_count = verify_animation(dest, frames, duration)
            results.append((directory.name, len(frames), encoded_count))
        if output.exists() or output.is_symlink():
            raise ValueError(f"output already exists: {output}")
        stage.rename(output)
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="reference-monsters directory")
    parser.add_argument("output", type=Path, help="new animation-monsters directory")
    parser.add_argument("--duration", type=int, default=DEFAULT_DURATION, metavar="MS",
                        help="duration of each source frame in milliseconds (default: %(default)s)")
    args = parser.parse_args()
    try:
        results = export_animations(args.source, args.output, args.duration)
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(f"{len(results)} WebP animations; {sum(r[1] for r in results)} source frames; "
          f"{sum(r[2] for r in results)} encoded frames; {args.duration} ms/frame")
    return 0


if __name__ == "__main__":
    sys.exit(main())
