"""Re-run the frozen panel in one matched batch per seed without touching 2D/2E."""
import argparse
import subprocess
import sys
from pathlib import Path

import yaml

from scripts.cohort_data import ROOT, PIN, audit, names

DEFAULT = ROOT/'outputs/runs/cohort24'


def train(root, partitions=None, pin=PIN):
    audit(partitions, pin)
    root.mkdir(parents=True,exist_ok=False)
    for method in ('qat','bcf'):
        cfg = yaml.safe_load((ROOT/f'configs/{method}.yaml').read_text())
        cfg.update(materials=names(partitions),run_dir=str((root/method).relative_to(ROOT)))
        path = root/f'{method}.yaml'
        path.write_text(yaml.safe_dump(cfg,sort_keys=False))
        args = ['--control',str(root/'qat')] if method=='bcf' else []
        subprocess.run([sys.executable,'-m',f'scripts.fit_{method}','--config',str(path),*args],
                       cwd=ROOT,check=True)
    subprocess.run([sys.executable,'-m','scripts.score_qat','--run',str(root/'qat')],
                   cwd=ROOT,check=True)


if __name__=='__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--root',type=Path,default=DEFAULT)
    train(p.parse_args().root.resolve())
