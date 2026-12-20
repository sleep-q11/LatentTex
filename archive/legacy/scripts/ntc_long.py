"""Post-hoc robustness check: alphabetical first of each test group, stock step count."""
import argparse
from pathlib import Path
import re

from scripts.ntc_fit import GROUPS,OUT,invoke,save,digest


def train(out):
    for g,group in GROUPS.items():
        if g=='dev':
            continue
        n = min(group)
        for arm in ('mid','weighted'):
            d = out/'long'/g/n/arm
            if (d/'stats.json').exists():
                continue
            d.mkdir(parents=True,exist_ok=True)
            src = out/g/n/('plain.json' if arm=='mid' else 'weighted.json')
            ntc = d/'material.ntc'
            log,seconds = invoke([src,'-c','-g','-b',3.75,'--randomSeed',2026,
                                  '--stepsPerIteration',10000,'--gdeflate','none','-o',ntc],d/'encode.log')
            steps = int(re.findall(r'Training: (\d+) steps',log)[-1])
            log,_ = invoke([ntc,'-d','--vk','-D','--benchmark',20,'--no-dithering',
                            '-i',d/'decoded','-F','PNG'],d/'decode.log')
            if 'CoopVec [Y]' not in log or steps!=100000:
                raise ValueError(n)
            save(d/'stats.json',dict(group=g,material=n,arm=arm,seed=2026,steps=steps,
                 bytes=ntc.stat().st_size,sha256=digest(ntc),seconds=seconds,
                 manifest=digest(src),decoded={p.name:digest(p) for p in (d/'decoded').glob('*.png')}))
            print(n,arm,steps,round(seconds,1),flush=True)


def score(out):
    import yaml
    from viewer.ntc_panel import VIEW,SIDE,GGX,load_maps,mask_for,quality,csv_out
    import json
    engine = GGX()
    views = yaml.safe_load(VIEW.read_text())['test'][:4]
    rows,stats = [],[]
    for g,group in GROUPS.items():
        if g=='dev':
            continue
        n = min(group)
        ref = engine.render(load_maps(out,g,n,'ref'),views)
        for arm in ('mid','weighted'):
            info = json.loads((out/'long'/g/n/arm/'stats.json').read_text())
            stats.append(info)
            d = out/'long'/g/n/arm
            if digest(d/'material.ntc')!=info['sha256'] or any(
                  digest(d/'decoded'/f)!=h for f,h in info['decoded'].items()):
                raise ValueError(d)
            images = engine.render(load_maps(out/'long',g,n,arm),views)
            for j,(x,y,v) in enumerate(zip(ref,images,views)):
                rows.append(dict(material=n,arm=arm,view=j,**quality(x,y,mask_for(v,SIDE),device='cuda')))
    csv_out(out/'long'/'test.csv',rows)
    save(out/'long'/'packages.json',stats)


if __name__=='__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--out',type=Path,default=OUT)
    a = p.parse_args()
    train(a.out)
    score(a.out)
