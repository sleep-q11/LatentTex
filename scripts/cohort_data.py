"""Pin and verify small Poly Haven triplets. Fetch only on explicit --fetch."""
import argparse
import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
import time
from urllib.error import URLError

import yaml
from PIL import Image

from scripts.prepare_rgb import get
from scripts.prepare_pbr import ROOT, DATA

SPEC = ROOT/'configs/cohort.yaml'
PIN = ROOT/'research/2f/sources.json'
KEYS = ('Diffuse','nor_gl','arm')


def groups():
    cfg = yaml.safe_load(SPEC.read_text())
    return {'pilot':cfg['pilot'],**cfg['groups']}


def names(partitions=None):
    items = sum((groups() if partitions is None else partitions).values(),[])
    if len(set(items)) != len(items) or not all(n.replace('_','').isalnum() for n in items):
        raise ValueError('Duplicate or invalid material')
    return items


def read_url(url, size):
    for i in range(3):
        try:
            return get(url,size)
        except (URLError,TimeoutError):
            if i==2:
                raise
            time.sleep(2**i)


def files(name):
    meta = json.loads(read_url('https://api.polyhaven.com/files/'+name,2**20))
    return {key:meta[key]['1k']['jpg'] for key in KEYS}


def download(partitions=None, limit_mib=40):
    pending = []
    for n in names(partitions):
        for k in KEYS:
            path = DATA/n/(k+'.jpg')
            if not path.exists():
                pending.append((n,k))
    with ThreadPoolExecutor(3) as pool:
        need = sorted({n for n,_ in pending})
        meta = dict(zip(need,pool.map(files,need)))
        jobs = []
        for n,k in pending:
            info = meta[n][k]
            if not info['url'].startswith('https://dl.polyhaven.org/'):
                raise ValueError(info['url'])
            rgb = ROOT/'data/processed/real_rgb/sources'/(n+'.jpg')
            cached = rgb if k=='Diffuse' and rgb.is_file() else None
            jobs.append((n,k,info,cached))
        total = sum(m['size'] for _,_,m,c in jobs if not c)
        print('Missing',len(jobs),'download bytes',total,flush=True)
        # A fresh checkout also needs the four pilot sets.
        if total>limit_mib*1024**2:
            raise ValueError('Download limit exceeded')
        def fetch(job):
            n,k,m,cache = job
            data = cache.read_bytes() if cache else read_url(m['url'],m['size'])
            if len(data)!=m['size'] or hashlib.md5(data).hexdigest()!=m['md5']:
                raise ValueError(f'Unexpected content {n}/{k}')
            with Image.open(BytesIO(data)) as img:
                if img.size!=(1024,1024) or img.format!='JPEG':
                    raise ValueError(n)
                img.load()
            (DATA/n).mkdir(exist_ok=True,parents=True)
            with (DATA/n/(k+'.jpg')).open('xb') as f:
                f.write(data)
            print(n,k,len(data),'cache' if cache else 'fetched',flush=True)
        list(pool.map(fetch,jobs))


def audit(partitions=None, pin=PIN):
    out = {}
    seen = set()
    for n in names(partitions):
        record = {'origin':'https://polyhaven.com/a/'+n}
        for k in KEYS:
            path = DATA/n/(k+'.jpg')
            with Image.open(path) as img:
                if img.size!=(1024,1024) or img.format!='JPEG':
                    raise ValueError(path)
                pixels = hashlib.sha256(img.convert('RGB').tobytes()).hexdigest()
            if k=='Diffuse':
                if pixels in seen:
                    raise ValueError('Duplicate diffuse pixels')
                seen.add(pixels)
            record[k] = dict(bytes=path.stat().st_size,sha256=hashlib.sha256(path.read_bytes()).hexdigest())
        out[n] = record
    if pin.exists() and json.loads(pin.read_text())!=out:
        raise ValueError('Asset hashes changed')
    return out


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--fetch',action='store_true')
    args=p.parse_args()
    if args.fetch:
        download()
    records = audit()
    if not PIN.exists() and args.fetch:
        PIN.parent.mkdir(parents=True,exist_ok=True)
        with PIN.open('x') as f:
            json.dump(records,f,indent=2)
    print(len(records),'complete materials, unique diffuse maps')
