#!/usr/bin/env python3
"""Regression: SHP RLE skip is transparent; mapped colour indices 0 and 255 are opaque.

Run after `make lol-shapes`: python3 tests/test_shape_alpha.py
Requires GCC, pkg-config, libpng/libwebp and Pillow.
"""
from pathlib import Path
from tempfile import TemporaryDirectory
import shlex
import struct
import subprocess

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]


def fixture(path, mapped):
    if mapped:
        table = bytearray(16)
        table[1], table[2], table[3] = 255, 0, 5
        stream = bytes([0, 1, 1, 2, 3])
        flags = 3  # colour table and uncompressed line data
    else:
        table = b''
        stream = bytes([0, 1, 1, 255, 2])
        flags = 2  # uncompressed line data
    size = 10 + len(table) + len(stream)
    header = struct.pack('<HBHBHH', flags, 1, 4, 1, size, len(stream))
    shape = header + table + stream
    # Offset table entries are relative to byte 2.
    path.write_bytes(struct.pack('<HII', 1, 8, 8 + len(shape)) + shape)


def verify(path, expected):
    im = Image.open(path).convert('RGBA')
    assert im.size == (4, 1), (path, im.size)
    alpha = [im.getpixel((x, 0))[3] for x in range(im.width)]
    assert alpha == expected, (path, alpha, expected)
    assert im.getpixel((0, 0))[:3] == (0, 0, 0), path


def main():
    with TemporaryDirectory(prefix='lol-shape-alpha-') as temp:
        root = Path(temp)
        pal = root / 'palette.pal'
        # Valid VGA palette; all 256 indices exist.
        pal.write_bytes(bytes([i % 64 for i in range(768)]))
        runner_src = root / 'runner.cpp'
        runner_src.write_text(r'''
#define LOL_SHAPES_LIBRARY
#include "shapes.cpp"
int main(int argc, char **argv) {
    if (argc != 5) return 2;
    B pal = read(argv[2]);
    B fx;
    B special;
    if (std::string(argv[4]) == "fx") {
        fx = pal;
        special = {5};
    }
    shapes(argv[1], pal, argv[3], true, false, false, fx, special, std::string(argv[4]) == "background");
    return 0;
}
''')
        flags = shlex.split(subprocess.check_output(
            ['pkg-config', '--cflags', '--libs', 'libpng', 'libwebp'], text=True))
        runner = root / 'runner'
        subprocess.run(['g++', '-std=c++17', '-O2', '-I', str(ROOT),
                        str(runner_src), '-o', str(runner), *flags], check=True)
        for mapped in (False, True):
            source = root / ('mapped.shp' if mapped else 'unmapped.shp')
            fixture(source, mapped)
            name = source.stem
            # Ordinary renderer has the same mask as monster renderer.
            basic = root / f'{name}-basic'
            subprocess.run([str(ROOT / 'lol-shapes'), str(source),
                            str(pal), str(basic)], check=True, capture_output=True)
            verify(basic / 'frame-0.png', [0, 255, 255, 255])
            variant = root / f'{name}-monster'
            subprocess.run([str(runner), str(source), str(pal),
                            str(variant), 'base'], check=True, capture_output=True)
            verify(variant / 'frame-0.png', [0, 255, 255, 255])
            if mapped:
                special = root / 'mapped-fx'
                subprocess.run([str(runner), str(source), str(pal),
                                str(special), 'fx'], check=True, capture_output=True)
                verify(special / 'frame-0.png', [0, 255, 255, 80])
                bg = root / 'mapped-background'
                subprocess.run([str(runner), str(source), str(pal),
                                str(bg), 'background'], check=True, capture_output=True)
                for suffix in ('png', 'webp'):
                    rendered = bg / f'frame-0.{suffix}'
                    verify(rendered, [0, 255, 255, 255])
                    im = Image.open(rendered).convert('RGBA')
                    assert im.getpixel((1, 0)) == im.getpixel((2, 0))
                    assert im.getpixel((1, 0)) == (0, 4, 8, 255)
                    assert im.getpixel((3, 0)) == (60, 64, 68, 255)
        # Construct 17 frames: remap 5 -> 255 and 255 -> 5 in variant 1.
        # Frame 16 stores a 2x2 matrix of explicit indices.
        def shape(flags, w, h, table, stream):
            return struct.pack('<HBHBHH', flags, h, w, h,
                               10 + len(table) + len(stream), len(stream)) + table + stream
        table = bytearray(16)
        table[1], table[2] = 5, 255
        base = shape(3, 2, 1, table, bytes([1, 2]))
        matrix = shape(2, 2, 2, b'', bytes([5, 255, 255, 5]))
        frames = [base]*16 + [matrix]
        offset = 4*(len(frames)+1)
        offsets = []
        for f in frames:
            offsets.append(offset)
            offset += len(f)
        src = root / 'recolor.shp'
        src.write_bytes(struct.pack('<H',len(frames)) +
                        struct.pack('<'+'I'*(len(frames)+1),*offsets,offset)+b''.join(frames))
        out = root / 'recolor-background'
        subprocess.run([str(runner), str(src), str(pal), str(out), 'background'],
                       check=True, capture_output=True)
        for suffix in ('png','webp'):
            im = Image.open(out / f'frame-0.{suffix}').convert('RGBA')
            remap = Image.open(out / 'variant-1' / f'frame-0.{suffix}').convert('RGBA')
            assert list(remap.getdata()) == list(reversed(list(im.getdata())))
        print('PASS: skipped pixels transparent, explicit indices 0/255 opaque, FX alpha preserved')


if __name__ == '__main__':
    main()
