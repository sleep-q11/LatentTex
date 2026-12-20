"""Paired, per-material 4-bit fake quantization study. Run as python -m scripts.fit_qat."""
import argparse
import hashlib
import subprocess
import time

import torch

from models.material import Material, sample_batch, unit
from scripts.ablate_material import ParallelFits, ROOT
from src.material import export, load_maps, objective
from src.utils import load_yaml, select_device, set_seed, write_json


def ste4(z):
    """Use export's 16 levels per material and channel. Identity backward."""
    with torch.no_grad():
        lo, hi = torch.aminmax(z.flatten(-2), dim=-1)
        lo, hi = lo[..., None, None], hi[..., None, None]
        step = (hi - lo) / 15
        step = torch.where(step > 0, step, 1.)
        q = ((z - lo) / step).round().clamp(0, 15) * step + lo
    return q + (z - z.detach())


def train(cfg, textures, seed, root, device, *, paired=True):
    set_seed(seed)
    base = Material('joint', cfg['grid'])
    n = len(textures)
    arms = 2 if paired else 1
    model = ParallelFits(base, arms*n).to(device)
    tex = torch.cat(textures).to(device)
    rng = torch.Generator(device=device).manual_seed(seed)
    opt = torch.optim.Adam([dict(params=[model.grid], lr=cfg['grid_lr']),
                            dict(params=model.params.parameters(), lr=cfg['head_lr'])])
    cuda = device.type == 'cuda'
    if cuda:
        torch.cuda.synchronize()
        torch.cuda.reset_peak_memory_stats()
    start = time.perf_counter()
    history = []
    for i in range(cfg['steps']):
        if paired and i == cfg['warmup']:
            # CUDA grid sampling has nondeterministic backward accumulation.
            # Fork the same checkpoint including both Adam moment buffers.
            with torch.no_grad():
                for p in model.parameters():
                    for buf in (p, opt.state[p]['exp_avg'], opt.state[p]['exp_avg_sq']):
                        buf[n:].copy_(buf[:n])
                        assert torch.equal(buf[:n], buf[n:])
        uv = torch.rand(cfg['samples'], 2, device=device, generator=rng)
        target = sample_batch(tex, uv.expand(n, -1, -1))
        target[..., 3:6] = unit(target[..., 3:6])
        grid = model.grid
        if i >= cfg['warmup']:
            t = (i + 1 - cfg['warmup']) / (cfg['steps'] - cfg['warmup'])
            for group, key in zip(opt.param_groups, ('grid_lr', 'head_lr')):
                group['lr'] = cfg[key] * (1 - t * (1 - cfg['final_lr_factor']))
            grid = torch.cat((grid[:n], ste4(grid[n:]))) if paired else ste4(grid)
        pred = model(uv.expand(arms*n, -1, -1), grid)
        losses = [objective(x.reshape(-1, 9), target.reshape(-1, 9)) for x in pred.chunk(arms)]
        opt.zero_grad(set_to_none=True)
        (sum(losses) * n).backward()
        opt.step()
        if i == 0 or (i+1) % 100 == 0:
            history.append([i+1, *[v.item() for v in losses]])
    if cuda:
        torch.cuda.synchronize()
    stats = dict(seconds=time.perf_counter()-start, fits=arms*n, history=history,
                 peak_mib=torch.cuda.max_memory_allocated()/2**20 if cuda else 0)
    model.cpu()
    for j, name in enumerate(cfg['materials']):
        exports = [('ptq4', j, 4), ('qat4', j+n, 4), ('ptq8', j, 8)] if paired else [('qat4', j, 4)]
        for label, index, bits in exports:
            export(model.unpack(base, index), root / str(seed) / name / label, cfg['size'], bits)
    write_json(root / str(seed) / 'training.json', stats)
    print(seed, stats, flush=True)


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--config', default='configs/qat.yaml')
    cfg = load_yaml(ROOT / p.parse_args().config)
    torch.set_num_threads(2)
    device = select_device(cfg['device'])
    src = ROOT / 'data/processed/pbr'
    textures = [load_maps(src / name, cfg['size']) for name in cfg['materials']]
    root = ROOT / cfg['run_dir']
    root.mkdir(parents=True, exist_ok=False)
    files = ['models/material.py', 'scripts/fit_qat.py', 'scripts/ablate_material.py',
             'src/material.py', 'src/packed.py', 'src/utils.py']
    write_json(root / 'manifest.json', dict(
        config=cfg, torch=str(torch.__version__), cuda=torch.version.cuda,
        device=torch.cuda.get_device_name() if device.type == 'cuda' else 'cpu',
        git=subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
        sources={p: hashlib.sha256((ROOT/p).read_bytes()).hexdigest() for p in files},
        inputs={name: hashlib.sha256(t.numpy().tobytes()).hexdigest()
                for name, t in zip(cfg['materials'], textures)}))
    for seed in cfg['seeds']:
        train(cfg, textures, seed, root, device)


if __name__ == '__main__':
    main()
