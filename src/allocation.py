"""Discrete BC7 / BC5 / BC7 rate allocation with exact sizes from disk."""
from itertools import product
from math import isfinite

from src.bcn import MAPS

CAP = 50463
FLOOR = 49152
SIDES = range(32, 217, 8)


def candidates():
    return [w for w in product(SIDES, repeat=3) if FLOOR<=sum(s*s for s in w)<=CAP]


def select(rows, cap):
    valid = [r for r in rows if FLOOR<=r['bytes']<=cap and isfinite(r['mse'])]
    if not valid:
        raise ValueError('No valid candidate')
    return min(valid, key=lambda r:(r['mse'],r['bytes'],widths(r)))


def widths(row):
    return tuple(int(row[k]) for k in ('color','xy','arm'))


def save_selected(cache, row, folder):
    folder.mkdir(parents=True,exist_ok=False)
    for name,w in zip(MAPS,widths(row)):
        (folder/name).write_bytes(cache[w,name])
    if sum(p.stat().st_size for p in folder.iterdir())!=row['bytes']:
        raise ValueError('Saved payload changed size')
