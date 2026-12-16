"""Turn an arbitrary aligned RGB / OpenGL normal / ARM triplet into a standard NTC file."""
import argparse
from pathlib import Path
from time import perf_counter

from scripts.ntc_fit import CLI,prepare,rgb,run


def encode(paths,out,rate=3.75,steps=None,compare=False):
    if out.exists():
        raise FileExistsError('Use a new output directory')
    if not CLI.is_file():
        raise FileNotFoundError('Install the official CLI as described in research/2n/README.md')
    maps = list(map(rgb,paths))
    h,w,_ = maps[0].shape
    if not 256<=w<=4096 or h!=w or w&(w-1) or any(a.shape!=maps[0].shape for a in maps):
        raise ValueError('Supply three aligned 8-bit RGB squares, power of two, 256 to 4096')
    if steps is not None and steps<1000:
        raise ValueError('Use at least 1000 steps')
    steps = steps or max(4000,4000*w//1024)
    start = perf_counter()
    prepare(paths[0].stem,out,maps)
    print('Prepared input and weights in %.3f s'%(perf_counter()-start),flush=True)
    for arm in (['mid','weighted'] if compare else ['weighted']):
        run(out,arm,steps,rate)
        print(out/arm/'material.ntc')


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    for key in ('color','normal','arm','out'):
        p.add_argument('--'+key,required=True,type=Path)
    p.add_argument('--steps',type=int)
    p.add_argument('--rate',type=float,choices=[2.5,3.75,5.0],default=3.75)
    p.add_argument('--compare',action='store_true')
    a = p.parse_args()
    encode([a.color,a.normal,a.arm],a.out,a.rate,a.steps,a.compare)
