#!/usr/bin/env python3
"""Convert extracted Creative Voice resources to PCM WAV with FFmpeg."""
import argparse
from pathlib import Path
import subprocess
import tempfile
import sys


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('source', type=Path)
    p.add_argument('destination', type=Path)
    args = p.parse_args()
    source, dest = args.source.resolve(), args.destination.resolve()
    if not source.is_dir() or source == dest or source in dest.parents:
        p.error('source must be a directory and destination must be outside it')
    ok = failed = 0
    for path in sorted(source.rglob('*')):
        if not path.is_file():
            continue
        with path.open('rb') as f:
            if f.read(20) != b'Creative Voice File\x1a':
                continue
        out = dest / path.relative_to(source).parent / (path.name + '.wav')
        out.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
            temp = Path(tmp) / 'audio.wav'
            result = subprocess.run(['ffmpeg','-nostdin','-v','error','-xerror','-f','voc','-i',str(path),'-c:a','pcm_s16le',str(temp)], capture_output=True)
            if result.returncode == 0 and temp.exists():
                temp.replace(out)
                ok += 1
            else:
                failed += 1
                print(f'{path}: {result.stderr.decode(errors="replace").strip()}', file=sys.stderr)
    print(f'Converted: {ok}; failed: {failed}', file=sys.stderr)
    return int(bool(failed or not ok))


if __name__ == '__main__':
    sys.exit(main())
