"""Serial Vulkan replay. No other project GPU jobs should be active."""
import argparse
import csv
import json
from pathlib import Path
import random
import re
import subprocess

from scripts.ntc_fit import CLI,OUT,GROUPS,digest


def measure(out):
    rng = random.Random(2026)
    rows = []
    for g,names in GROUPS.items():
        if g=='dev':
            continue
        frozen = json.loads((out/g/'freeze.json').read_text())
        for n in names:
            jobs = [('mid',True),('weighted',True),('weighted',False)]
            rng.shuffle(jobs)
            for arm,coop in jobs:
                p = out/g/n/arm/'material.ntc'
                if digest(p)!=frozen['sources'][n]['arms'][arm]['sha256']:
                    raise ValueError(n)
                cmd = [CLI,p,'--vk','-D','--benchmark','20','--no-dithering']
                if not coop:
                    cmd.append('--no-coopVec')
                log = subprocess.check_output(cmd,text=True)
                if ('CoopVec [Y]' if coop else 'CoopVec [N]') not in log:
                    raise RuntimeError(log)
                ms = float(re.search(r'20 iterations: ([0-9.]+) ms',log)[1])
                rows.append(dict(group=g,material=n,arm=arm,coop=int(coop),vk_ms=ms))
            print(n,[(r['arm'],r['coop'],r['vk_ms']) for r in rows[-3:]],flush=True)
    with (out/'timing.csv').open('x',newline='') as f:
        w = csv.DictWriter(f,fieldnames=rows[0].keys(),lineterminator='\n')
        w.writeheader()
        w.writerows(rows)


if __name__=='__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--out',type=Path,default=OUT)
    measure(p.parse_args().out)
