"""File IO and command-line adapter for the pinned NVIDIA RTXNTC binary."""
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import time

import numpy as np
from PIL import Image

SDK = Path('outputs/runs/ntc_sdk/official')
CLI = SDK/'bin/windows-x64/ntc-cli.exe'


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def save(path,obj):
    with path.open('x',encoding='utf8') as f:
        json.dump(obj,f,indent=2,allow_nan=False)
        f.write('\n')


def rgb(path):
    with Image.open(path) as im:
        return np.array(im.convert('RGB'))


def invoke(args,log):
    start = time.perf_counter()
    proc = subprocess.run([str(CLI),*map(str,args)],stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT,encoding='utf8',errors='replace')
    log.write_text(proc.stdout,encoding='utf8')
    if proc.returncode:
        raise RuntimeError(proc.stdout[-1000:])
    return proc.stdout,time.perf_counter()-start
