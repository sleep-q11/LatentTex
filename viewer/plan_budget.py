"""Solve 2K offline and check each allocation in a fresh process before freezing."""
import argparse
from collections import defaultdict
import json
from math import ceil
from pathlib import Path
import shutil
import subprocess
import sys
from time import perf_counter

from src.budget import Option, solve
from src.utils import write_json
from viewer.bench_wall import memory
from viewer.budget import DEST, ROOT, NEURAL, read, csv_out, digest
from viewer.wall import prepare_packages

BUDGETS = (1792,2048,2304)
PLANS = {f'{tag}_{b}':(b,n,4) for b in BUDGETS for tag,n in [('bc',0),('mix',9),('open',36)]}
PLANS.update(single=(2048,9,1),uniform=(0,0,4),local=(0,0,4),auto=(0,36,4))


def catalog(rows):
    data = defaultdict(dict)
    for r in rows:
        n,k = r['material'],r['key']
        if k in data[n]:
            raise ValueError('Duplicate option')
        data[n][k] = r
    if len(data)!=36 or any(not set(NEURAL).issubset(g) or len(g)<72 for g in data.values()):
        raise ValueError('Incomplete pool')
    return data


def choose(data,label,budget):
    _,limit,views = PLANS[label]
    if label=='uniform':
        return {n:'128x128x128' for n in data}
    if label in ('auto','local'):
        tag = 'j' if label=='local' else 'auto'
        picked = {}
        for n,group in data.items():
            picked[n], = [k for k,r in group.items() if int(r[tag])]
        return picked
    return allocate(data,budget,limit,views)


def allocate(data,budget,limit,views=4):
    groups = [[Option(k,int(r['kib']),k in NEURAL,sum(float(r[f'p{i}']) for i in range(views))/views)
               for k,r in g.items()] for g in data.values()]
    return dict(zip(data,(o.key for o in solve(groups,budget,limit)),strict=True))


def packages(path):
    picks = json.loads((path/'plan.json').read_text())
    for i,(n,k) in enumerate(picks.items()):
        yield i,k if k in NEURAL else 'bc',path/n/k


def probe(folder,name):
    raw = subprocess.check_output([sys.executable,'-m','viewer.plan_budget','--out',str(folder),
                                   '--probe',name],cwd=ROOT,text=True)
    rows = json.loads(raw)
    usage = {r['copies']:r['usage'] for r in rows}
    return rows,(usage[33]-usage[1])/32768


def export(folder,path,picks,info,files):
    for n,k in picks.items():
        source = folder/'pool'/n/k
        dest = path/n/k
        shutil.copytree(source,dest)
        for f in dest.iterdir():
            rel = f.relative_to(path.parents[1]).as_posix()
            files[rel] = digest(f)
            if files[rel]!=info['files'][(source/f.name).relative_to(folder).as_posix()]:
                raise ValueError('Changed pool file')
    write_json(path/'plan.json',picks)


def verify_files(folder,manifest):
    for f,h in manifest.items():
        if digest(folder/f)!=h:
            raise ValueError('Changed package '+f)


def run(folder):
    info = json.loads((folder/'preview.json').read_text())
    if digest(folder/'preview.csv')!=info['sha']:
        raise ValueError('Changed preview')
    data = catalog(read(folder/'preview.csv'))
    base = folder/'plans'
    base.mkdir()
    rows,logs,mem,files = [],[],[],{}
    for label,(cap,limit,views) in PLANS.items():
        target = cap
        for step in range(4):
            start = perf_counter()
            picks = choose(data,label,target)
            secs = perf_counter()-start
            name = f'{label}_v{step}'
            path = base/name
            export(folder,path,picks,info,files)
            estimate = sum(int(data[n][k]['kib']) for n,k in picks.items())
            size = sum(int(data[n][k]['bytes']) for n,k in picks.items())
            sample,used = probe(folder,name)
            mem.extend(dict(pass_id=0,**r) for r in sample)
            count = sum(k in NEURAL for k in picks.values())
            row = dict(label=label,name=name,cap=cap,target=target,estimate=estimate,actual=used,
                       neural=count,bytes=size,solve_s=secs,views=views)
            print(label,step,estimate,used,count,round(secs,3),flush=True)
            logs.append(row.copy())
            if not cap or used<=cap or step==3:
                rows.append(row)
                break
            target -= 32*(1+ceil((used-cap)/32))
    for r in reversed(rows):
        sample,r['repeat'] = probe(folder,r['name'])
        mem.extend(dict(pass_id=1,**s) for s in sample)
        r['first'] = (sample[1]['usage']-sample[0]['usage'])/1024
        r['pass_cap'] = int(not r['cap'] or max(r['actual'],r['repeat'])<=r['cap'])
        print('repeat',r['name'],r['repeat'],flush=True)
    for k,records in [('plans',rows),('memory',mem),('attempts',logs)]:
        csv_out(folder/(k+'.csv'),records)
    for f in [*base.glob('*/plan.json'),*folder.glob('*.csv'),folder/'preview.json']:
        files[f.relative_to(folder).as_posix()] = digest(f)
    write_json(folder/'freeze.json',dict(files=files,git=subprocess.check_output(
        ['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()))


if __name__=='__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--out',type=Path,default=DEST)
    p.add_argument('--probe')
    args = p.parse_args()
    if args.probe:
        memory(args.out,args.probe,prepare_packages(packages(args.out/'plans'/args.probe)))
    else:
        run(args.out.resolve())
