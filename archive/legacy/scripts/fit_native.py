"""Partial neural material reconstruction. Learn a filtered R8 mip chain and 6-16-2 head."""
import argparse
import json
from pathlib import Path
from time import perf_counter

import numpy as np
import torch
from torch import nn
from torch.nn import functional as F

from scripts.native4k import ROOT, SLOTS, decode, digest, sizes
from src.utils import set_seed, select_device, write_json

SEED,STEPS,BATCH = 43,2400,8192
LR,GRID_LR = .012,.025


def sample(image,uv):
    # The input has a 1 texel periodic border, including the 1x1 mip.
    n = image.shape[-1]-2
    return F.grid_sample(image,(uv*(n/(n+2)))[None,None],align_corners=False)[0,:,0].T


def pad(x):
    return F.pad(x,(1,1,1,1),mode='circular')


def quant(z):
    with torch.no_grad():
        q = (z.clamp(0,1)*255).round()/255
    return q+(z-z.detach())


def inputs(folder,device):
    pyramid = []
    for n in sizes(4096):
        parts = [decode((folder/f'color{n}.bc').read_bytes(),n),
                 decode((folder/f'xy{n}.bc').read_bytes(),n,True)[...,:2],
                 np.fromfile(folder/f'arm{n}.raw','u1').reshape(n,n,3)[...,1:]]
        x = torch.from_numpy(np.concatenate(parts,2)).to(device).permute(2,0,1)[None]/255
        pyramid.append(pad(x.contiguous()))
    return pyramid


def fit(folder,tex,latent,steps):
    set_seed(SEED)
    device = tex[0].device
    model = nn.Sequential(nn.Linear(6,16),nn.ReLU(),nn.Linear(16,2),nn.Sigmoid()).to(device)
    # Start the latent from the low-pass metalness and optimize it jointly with the head.
    features = [nn.Parameter(.1+.8*x[:,6:7,1:-1,1:-1].clone()) for x in tex[3:]] if latent else []
    opt = torch.optim.Adam([dict(params=model.parameters(),lr=LR),dict(params=features,lr=GRID_LR)])
    rng = np.random.default_rng(SEED)
    torch.cuda.reset_peak_memory_stats()
    torch.cuda.synchronize()
    t0 = perf_counter()
    history = []
    for j in range(steps):
        if j in (steps*3//4,steps*9//10):
            for g in opt.param_groups:
                g['lr'] *= .3
        uv = torch.rand(BATCH,2,device=device)*2-1
        lod = rng.uniform(0,3) if rng.random()<.5 else rng.uniform(0,12)
        l = int(lod)
        target = torch.lerp(sample(tex[l],uv),sample(tex[l+1],uv),lod-l)
        if latent:
            # The feature texture's base is three octaves coarser.
            f = max(0.,lod-3)
            k = int(f)
            def at(i):
                return sample(pad(quant(features[i])),uv)
            z = torch.lerp(at(k),at(k+1),f-k) if f>0 else at(0)
        else:
            z = torch.full_like(target[:,:1],.5)
        x = torch.cat([target[:,:5],z],1)
        y = model(x*2-1)
        loss = F.mse_loss(y,target[:,5:])
        opt.zero_grad(set_to_none=True)
        loss.backward()
        opt.step()
        if j%200==0 or j==steps-1:
            history.append([j+1,float(lod),loss.item()])
    torch.cuda.synchronize()
    stats = dict(seconds=perf_counter()-t0,peak_mib=torch.cuda.max_memory_allocated()/2**20,
                 steps=steps,batch=BATCH,seed=SEED,lr=LR,grid_lr=GRID_LR,history=history)
    if not np.isfinite(history).all():
        raise FloatingPointError(folder)
    folder.mkdir()
    w = nn.utils.parameters_to_vector(model.parameters()).detach().cpu().numpy().astype('<f4')
    if w.size!=146 or not np.isfinite(w).all():
        raise ValueError(w.shape)
    w.tofile(folder/'head.f32')
    for n,z in zip(sizes(512),features):
        if not torch.isfinite(z).all():
            raise FloatingPointError(n)
        (z.detach().clamp(0,1)*255).round().byte().cpu().numpy().tofile(folder/f'z{n}.r8')
    stats['hashes'] = {p.name:digest(p) for p in sorted(folder.iterdir())}
    write_json(folder/'training.json',stats)
    print(folder.name,folder.parent.name,round(stats['seconds'],2),stats['peak_mib'],history[-1],flush=True)


if __name__=='__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--root',type=Path,default=ROOT)
    p.add_argument('--slots',type=int,nargs='+',choices=SLOTS[1:],default=SLOTS[1:])
    a = p.parse_args()
    device = select_device('cuda')
    torch.set_num_threads(2)
    print(torch.__version__,torch.version.cuda,torch.cuda.get_device_name(),flush=True)
    for i in a.slots:
        folder = a.root/str(i)
        for file,h in json.loads((folder/'source.json').read_text())['outputs'].items():
            if digest(folder/file)!=h:
                raise ValueError(file)
        tex = inputs(folder,device)
        for family in ('neural','head'):
            fit(folder/family,tex,family=='neural',STEPS)
        del tex
