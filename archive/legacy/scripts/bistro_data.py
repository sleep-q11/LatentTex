"""Fetch only referenced RTXGI Bistro resources, caching each DDS once."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from time import sleep
from urllib.request import urlopen

from src.bistro import Bistro, DATA

URL = 'https://raw.githubusercontent.com/NVIDIA-RTX/RTXGI-Assets/main/Bistro/'
PANEL = [2,3,7,8,9,11,16,19,28,29,36,47,48,50,51,52,56,59,88,89,90,94,95,96,97,99,113,115,121,193,194,196,200,206,215,232]
# Additional surfaces use shared fixed textures in every experiment.
EXTRA = [4,5,6,10,12,13,14,15,17,18,20,21,23,24,25,26,27,30,31,32,33,34,35,37,38,39,40,
         41,42,43,44,45,46,49,53,54,55,57,58,60,61,62,63,64,66,67,68,69,70,72,73,74,75,
         76,78,84,85,86,87,91,92,93,98,100,101,102,103,104,109,110,111,112,114,116,117,
         118,119,120,122,123,124,125,126,127,128,129,130,131,132,133,135,*range(136,167),195,198,199,201,
         202,203,207,208,209,210,211,212,213,214,216,217,218,219,220,221,222,223,224,225,
         226,227,228,229,231,233,234,236,237,238,239,240,241,242,243,244,245,246,247,248,249,250,251,252]


def asset(uri):
    if '..' in uri or ':' in uri or uri.startswith('/') or '\\' in uri:
        raise ValueError(uri)
    return DATA/'dds'/uri


def fetch(pair):
    uri,path = pair
    if path.is_file():
        return
    path.parent.mkdir(parents=True,exist_ok=True)
    for i in range(4):
        try:
            with urlopen(URL+uri,timeout=45) as response:
                raw = response.read()
            if uri.endswith('.dds') and (not raw.startswith(b'DDS ') or len(raw)<148):
                raise ValueError('Invalid DDS')
            with path.open('xb') as f:
                f.write(raw)
            return
        except Exception as ex:
            if i==3:
                print(uri,ex,flush=True)
                return uri
            sleep(i+1)


def download(extra):
    DATA.mkdir(exist_ok=True,parents=True)
    fetch(('bistro.gltf',DATA/'scene.gltf'))
    fetch(('bistro.bin',DATA/'mesh.bin'))
    b = Bistro()
    paths = sorted(set(uri for i in (EXTRA if extra else PANEL) for k,uri in b.maps(i).items()
                       if k=='base' or (not extra and k in ('normal','spec'))))
    print(len(paths),'textures',flush=True)
    with ThreadPoolExecutor(7) as pool:
        failed = []
        for j,v in enumerate(pool.map(fetch,[(p,asset(p)) for p in paths])):
            if v:
                failed.append(v)
            if (j+1)%10==0:
                print(j+1,flush=True)
    if failed:
        raise ValueError(failed)


if __name__=='__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--extra',action='store_true')
    download(p.parse_args().extra)
