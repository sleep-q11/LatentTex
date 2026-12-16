"""2K: evaluate only frozen deployments. Share renders between identical choices."""
import argparse
from collections import defaultdict
import json
from pathlib import Path

import moderngl as gl
import numpy as np
import torch

from src.utils import write_json
from src.view_metrics import mask_for, quality
from viewer.bench_wall import measure, readback
from viewer.budget import DEST, SIDE, TEST, PREVIEW, NEURAL, assets, package, scene, render, inputs, metadata
from viewer.plan_budget import packages, verify_files, read, csv_out, PLANS
from viewer.wall import Wall, prepare_packages


def evaluate(folder,*,panel=None):
    if panel is None:
        inputs()
        panel = list(assets())
    torch.set_num_threads(2)
    freeze = json.loads((folder/'freeze.json').read_text())
    verify_files(folder,freeze['files'])
    config = json.loads((folder/'preview.json').read_text())
    ctx = gl.create_standalone_context(require=450)
    info = metadata(ctx)
    if any(info[k]!=config[k] for k in ('renderer','driver','preview','test','side','shader')):
        raise ValueError('Conditions changed')
    plans = {r['label']:folder/'plans'/r['name'] for r in read(folder/'plans.csv')}
    if set(plans)!=set(PLANS) or any(v in PREVIEW for v in TEST):
        raise ValueError('Incomplete plans or test overlap')
    dst = folder/'test'
    dst.mkdir()
    walls,unique,checks = {},defaultdict(dict),[]
    expected = {}
    names = [n for _,_,n,_ in panel]
    for label,path in plans.items():
        items = list(packages(path))
        if [p.parent.name for _,_,p in items]!=names:
            raise ValueError('Wall order')
        wall = Wall(ctx,prepare_packages(items))
        walls[label] = wall
        image = readback(ctx,wall,(1536,1536))
        for i,family,p in items:
            n,k = names[i],p.name
            unique[n][k] = p
            if (n,k) not in expected:
                r = scene(ctx,p)
                expected[n,k] = np.asarray(r.image((256,256),model=0,view=1,zoom=1.,light=.45,
                                                   bc=family=='bc'),dtype=np.int16)
                r.release()
            y,x = divmod(i,6)
            actual = image[256*y:256*y+256,256*x:256*x+256]
            err = int(np.abs(expected[n,k]-actual).max())
            if err>1 or ctx.error!='GL_NO_ERROR':
                raise ValueError((label,n,k,err))
            checks.append(dict(label=label,material=n,key=k,max_error=err))
    csv_out(dst/'check.csv',checks)
    print('Validated',len(checks),'tiles',flush=True)
    csv_out(dst/'gpu.csv',measure(ctx,walls,(1920,1080)))
    info['payload'] = {k:w.bytes for k,w in walls.items()}
    for w in walls.values():
        w.release()
    rows = []
    masks = [mask_for(v,SIDE) for v in TEST]
    for _,root,n,_ in panel:
        (dst/n).mkdir()
        r = scene(ctx,package(root,n,'qat4'),n)
        refs = [render(r,v,ref=True) for v in TEST]
        r.release()
        for i,ref in enumerate(refs):
            ref.save(dst/n/f'{i}_ref.png',compress_level=1)
        for key,path in unique[n].items():
            r = scene(ctx,path)
            for i,v in enumerate(TEST):
                im = render(r,v,bc=key not in NEURAL)
                scores = quality(np.asarray(refs[i]),np.asarray(im),masks[i],device='cuda')
                if scores['mse']<=0:
                    raise ValueError('Degenerate comparison')
                rows.append(dict(material=n,key=key,view=i,shape=v[0],**scores))
                im.save(dst/n/f'{i}_{key}.png',compress_level=1)
            r.release()
        if ctx.error!='GL_NO_ERROR':
            raise RuntimeError(n)
        print(n,len(rows),flush=True)
    csv_out(dst/'views.csv',rows)
    write_json(dst/'run.json',info)
    ctx.release()


if __name__=='__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--out',type=Path,default=DEST)
    evaluate(p.parse_args().out.resolve())
