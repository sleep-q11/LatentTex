"""Evaluate the 2K protocol on the fixed Bistro panel."""
import argparse
import json
from pathlib import Path

from scripts.bistro_fit import PANEL, PBR, OUT, name
from src.allocation import SIDES, candidates, select_for_memory, save_selected
from src.bcn import MAPS
from viewer.allocate import error, render, PREVIEW
from viewer.budget import preview, csv_out, digest
from viewer.eval_budget import evaluate


def prepare(folder,r,n,ref,costs):
    root = folder/'search'/n
    root.mkdir(parents=True)
    cache = {(w,k):(folder/'cache'/n/str(w)/k).read_bytes() for w in SIDES for k in MAPS}
    rows = []
    for dims in candidates():
        parts = [cache[w,k] for w,k in zip(dims,MAPS)]
        r.upload_bc(parts,dims)
        mse = error(render(r,'plane',PREVIEW),ref)
        if not 0<mse<=1 or r.bc_bytes!=sum(map(len,parts)):
            raise ValueError('Invalid search')
        rows.append(dict(material=n,color=dims[0],xy=dims[1],arm=dims[2],bytes=r.bc_bytes,mse=mse))
    csv_out(root/'search.csv',rows)
    a,b,_,_ = select_for_memory(rows,costs)
    paths = [root/'adaptive',root/'selected']
    for p,row in zip(paths,[a,b]):
        save_selected(cache,row,p)
    return paths,b['mse']


def run(folder,phase):
    sources = json.loads((folder/'sources.json').read_text())['materials']
    panel = [('2l',folder,name(i),None) for i in PANEL]
    for _,_,n,_ in panel:
        for k,h in sources[n]['maps'].items():
            if digest(PBR/n/(k+'.png'))!=h:
                raise ValueError(n)
    if phase=='preview':
        preview(folder,panel=panel,prepare=prepare)
    else:
        evaluate(folder,panel=panel)


if __name__=='__main__':
    p = argparse.ArgumentParser()
    p.add_argument('phase',choices=['preview','test'])
    p.add_argument('--out',type=Path,default=OUT)
    args = p.parse_args()
    run(args.out.resolve(),args.phase)
