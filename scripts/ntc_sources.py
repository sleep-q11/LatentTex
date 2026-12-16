"""Pin an independent Poly Haven test panel. Only --fetch goes online."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path

from PIL import Image

from scripts.cohort_data import KEYS,read_url

FRESH = ["aerial_rocks_02","asphalt_03","blue_floor_tiles_01","box_profile_metal_sheet","brick_moss_001","clay_roof_tiles","concrete_tiles_02","dark_paneled_wood","denim_fabric_03","dirty_tiles","granite_tile_02","coast_land_rocks_01","brick_floor_003","concrete_moss","dark_rock_02"]
HIGH = ('brick_moss_001','brick_floor_003')
PATH = Path('data/processed/ntc_fresh')
PIN = Path('research/2n/fresh.json')


def metadata(n):
    size = '4k' if n in HIGH else '1k'
    meta = json.loads(read_url('https://api.polyhaven.com/files/'+n,2**20))
    return {k:{a:meta[k][size]['jpg'][a] for a in ('url','size','md5')} for k in KEYS}


def acquire(fetch):
    if PIN.exists():
        items = json.loads(PIN.read_text())
    elif fetch:
        with ThreadPoolExecutor(4) as pool:
            items = dict(zip(FRESH,pool.map(metadata,FRESH)))
    else:
        raise FileNotFoundError(PIN)
    total = sum(info['size'] for row in items.values() for info in row.values())
    if total>50*2**20 or list(items)!=FRESH:
        raise ValueError(total)
    print('Panel bytes',total,flush=True)

    def verify(pair):
        n,k = pair
        info = items[n][k]
        if not info['url'].startswith('https://dl.polyhaven.org/'):
            raise ValueError(info)
        path = PATH/n/(k+'.jpg')
        if fetch and not path.exists():
            buf = read_url(info['url'],info['size'])
            if hashlib.md5(buf).hexdigest()!=info['md5']:
                raise ValueError(path)
            path.parent.mkdir(parents=True,exist_ok=True)
            with path.open('xb') as f:
                f.write(buf)
        buf = path.read_bytes()
        if len(buf)!=info['size'] or hashlib.md5(buf).hexdigest()!=info['md5']:
            raise ValueError(path)
        sha = hashlib.sha256(buf).hexdigest()
        if info.setdefault('sha256',sha)!=sha:
            raise ValueError(path)
        w = 4096 if n in HIGH else 1024
        with Image.open(path) as im:
            if max(im.size)!=w or min(im.size)<w-4 or im.format!='JPEG':
                raise ValueError(path)
            im.verify()
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(verify,[(n,k) for n in FRESH for k in KEYS]))
    if not PIN.exists():
        PIN.parent.mkdir(parents=True,exist_ok=True)
        with PIN.open('x') as f:
            json.dump(items,f,indent=2)
            f.write('\n')
    print(len(items),'new triplets checked')


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--fetch',action='store_true')
    acquire(p.parse_args().fetch)
