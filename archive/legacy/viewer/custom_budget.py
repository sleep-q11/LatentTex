"""Create a separate user-defined deployment, using the existing 2K preview cache."""
import argparse
import json
from math import ceil
from pathlib import Path

from src.utils import write_json
from viewer.budget import DEST, NEURAL, read, digest
from viewer.plan_budget import allocate, catalog, export, probe


def build(source,dest,budget,limit):
    info = json.loads((source/'preview.json').read_text())
    if digest(source/'preview.csv')!=info['sha']:
        raise ValueError('Preview scores changed')
    data = catalog(read(source/'preview.csv'))
    if budget<=0 or not 0<=limit<=len(data):
        raise ValueError('Expected positive KiB and 0 to 36 neural materials')
    max_cost = sum(max(int(r['kib']) for r in group.values()) for group in data.values())
    target = min(budget,max_cost)
    attempts = []
    for step in range(4):
        picks = allocate(data,target,limit)
        if not step:
            dest.mkdir(parents=True,exist_ok=False)
        name = f'custom_v{step}'
        path = dest/'plans'/name
        files = {}
        export(source,path,picks,info,files)
        files[(path/'plan.json').relative_to(dest).as_posix()] = digest(path/'plan.json')
        sample,used = probe(dest,name)
        check,again = probe(dest,name)
        row = dict(name=name,cap=budget,target=target,neural=sum(k in NEURAL for k in picks.values()),
                   limit=limit,actual=used,repeat=again,pass_cap=int(max(used,again)<=budget),
                   bytes=sum(int(data[n][k]['bytes']) for n,k in picks.items()))
        print(row,flush=True)
        attempts.append(dict(**row,measurements=[sample,check]))
        write_json(dest/'attempts.json',attempts)
        if row['pass_cap']:
            write_json(dest/'custom.json',dict(**row,files=files,preview=info['sha']))
            return
        target -= 32*(1+ceil((max(used,again)-budget)/32))
    raise RuntimeError('Measured allocation still exceeds requested budget')


if __name__=='__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--source',type=Path,default=DEST)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--kib',type=int,required=True)
    p.add_argument('--limit',type=int,default=9)
    a = p.parse_args()
    build(a.source.resolve(),a.out.resolve(),a.kib,a.limit)
