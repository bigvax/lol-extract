#!/usr/bin/env python3
"""Compare alpha coverage and dark visible pixels between two exports."""
import argparse
import csv
from pathlib import Path
from PIL import Image

def stats(path):
    with Image.open(path) as im:
        pixels = list(im.convert('RGBA').getdata())
    visible = [p for p in pixels if p[3]]
    return len(visible), sum(max(p[:3]) <= 24 for p in visible)

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('baseline', type=Path)
    p.add_argument('candidate', type=Path)
    p.add_argument('report', type=Path)
    a = p.parse_args()
    count = missing = lost = darkened = 0
    with a.report.open('w', newline='') as f:
        w = csv.writer(f, delimiter='\t')
        w.writerow(['frame','visible_before','visible_after','dark_before','dark_after','status'])
        for path in sorted(a.baseline.rglob('frame-*.png')):
            rel = path.relative_to(a.baseline)
            other = a.candidate / rel
            if not other.is_file():
                missing += 1
                w.writerow([rel,'','','','','missing'])
                continue
            b,d = stats(path); c,e = stats(other)
            count += 1
            loss = c < b
            dark = e > d
            lost += loss; darkened += dark
            w.writerow([rel,b,c,d,e,'alpha-loss' if loss else 'darkened' if dark else 'ok'])
    print(f'{count} compared, {missing} missing, {lost} alpha-loss, {darkened} darkened')
if __name__ == '__main__':
    main()
