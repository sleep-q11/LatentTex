"""LOD0 BC1 experiment. Match QAT4's joint decoder, UVs, loss and step budget."""
import argparse
import hashlib
import json
import subprocess
import time
import torch

from models.material import Material, sample_batch, unit
from scripts.ablate_material import ParallelFits, ROOT
from src.bcf import BCFeatures
from src.material import load_maps, objective
from src.utils import load_yaml, select_device, set_seed, write_json


def fit(cfg, tex, seed, root):
    set_seed(seed)
    device = tex.device
    count = len(tex)
    base = Material('joint',cfg['size']//2)  # same RNG sequence as the scalar control
    model = ParallelFits(base,count).to(device)
    model.grid.requires_grad_(False)
    latent = BCFeatures(count,cfg['grid']).to(device)
    rng = torch.Generator(device=device).manual_seed(seed)
    opt = torch.optim.Adam([dict(params=latent.parameters(),lr=cfg['grid_lr']),
                            dict(params=model.params.parameters(),lr=cfg['head_lr'])])
    history = []
    torch.cuda.synchronize()
    torch.cuda.reset_peak_memory_stats()
    start = time.perf_counter()
    for step in range(cfg['steps']):
        if step>=cfg['warmup']:
            t = (step+1-cfg['warmup'])/(cfg['steps']-cfg['warmup'])
            for group,key in zip(opt.param_groups,('grid_lr','head_lr')):
                group['lr'] = cfg[key]*(1-t*(1-cfg['final_lr_factor']))
        uv = torch.rand(cfg['samples'],2,generator=rng,device=device).expand(count,-1,-1)
        ref = sample_batch(tex,uv)
        ref[...,3:6] = unit(ref[...,3:6])
        pred = model(uv,latent())
        loss = objective(pred.reshape(-1,9),ref.reshape(-1,9))
        opt.zero_grad(set_to_none=True)
        (loss*count).backward()
        opt.step()
        if step==0 or (step+1)%100==0:
            history.append([step+1,loss.item()])
    torch.cuda.synchronize()
    stats = dict(seconds=time.perf_counter()-start,history=history,
                 peak_mib=torch.cuda.max_memory_allocated()/2**20)
    if not all(torch.isfinite(t).all() for t in latent.parameters()):
        raise FloatingPointError(seed)
    part = root/str(seed)
    for i,name in enumerate(cfg['materials']):
        latent.save(i, model.unpack(base,i),part/name)
    write_json(part/'training.json',stats)
    print(seed,stats,flush=True)


if __name__=='__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--config',default='configs/bcf.yaml')
    p.add_argument('--control',default='outputs/runs/qat_v2')
    args = p.parse_args()
    cfg = load_yaml(ROOT/args.config)
    control = ROOT/args.control
    manifest = json.loads((control/'manifest.json').read_text())
    for k,v in cfg.items():
        if k not in ('grid','run_dir') and manifest['config'][k]!=v:
            raise ValueError(f'Control differs: {k}')
    torch.set_num_threads(2)
    tex = torch.cat([load_maps(ROOT/'data/processed/pbr'/n,cfg['size']) for n in cfg['materials']])
    hashes = {n:hashlib.sha256(x.numpy().tobytes()).hexdigest() for n,x in zip(cfg['materials'],tex)}
    if hashes!=manifest['inputs']:
        raise ValueError('Control material mismatch')
    root = ROOT/cfg['run_dir']
    root.mkdir(parents=True,exist_ok=False)
    files = ['src/bcf.py','scripts/fit_bcf.py','scripts/ablate_material.py','models/material.py',
             'src/material.py','src/utils.py']
    write_json(root/'manifest.json',dict(config=cfg,inputs=hashes,torch=str(torch.__version__),
            git=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
            hashes={p:hashlib.sha256((ROOT/p).read_bytes()).hexdigest() for p in files},
            device=torch.cuda.get_device_name(),cuda=torch.version.cuda))
    tex = tex.to(select_device(cfg['device']))
    for seed in cfg['seeds']:
        fit(cfg,tex,seed,root)
