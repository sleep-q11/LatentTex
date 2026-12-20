"""Read just CAVE's fitted maps inside Blender, using its built-in EXR support."""
from hashlib import sha256
import json
from pathlib import Path
import re
import sys
import tarfile
from tempfile import TemporaryDirectory

import bpy
import numpy as np


SAMPLES = {20: ('rock',360,11), 27: ('brick',260,32), 29: ('wood',420,14)}


def time_axis(text):
    seconds = []
    for i,h,m,s in re.findall(r'(\d+)\s*:\s*(\d+)\s*:\s*(\d+)\s*:\s*(\d+)', text):
        if int(i)!=len(seconds):
            raise ValueError('Unexpected order in the measurement log')
        value = 3600*int(h) + 60*int(m) + int(s)
        if seconds and value < seconds[-1] - 12*3600:  # brick recording crosses midnight
            value += 24*3600
        seconds.append(value)
    if not seconds or min(np.diff(seconds)) <= 0:
        raise ValueError(seconds)
    return [t-seconds[0] for t in seconds]


def read_exr(path, size):
    image = bpy.data.images.load(str(path), check_existing=False)
    try:
        image.colorspace_settings.name = 'Non-Color'
        if tuple(image.size)!=(size,size) or not image.is_float:
            raise ValueError((image.name, image.size))
        a = np.empty(size*size*4,'f4')
        image.pixels.foreach_get(a)
        rgb = a.reshape(size,size,4)[::-1,:,:3].copy()
        if not np.isfinite(rgb).all():
            raise ValueError('Non-finite BRDF sample')
        return rgb
    finally:
        bpy.data.images.remove(image)


def convert(source, out, index):
    name, size, count = SAMPLES[index]
    out.mkdir(exist_ok=True, parents=True)
    prefix = f'tvBTF{index}'
    archive = source / (prefix+'.tar.gz')
    maps = np.empty((count,size,size,5),'f4')
    found = set()
    times = None
    pattern = re.compile(rf'{prefix}-(\d+)-xx-TSparam-(Kd|Ks|Sigma)\.exr')
    with TemporaryDirectory(dir=out) as tmp, tarfile.open(archive, mode='r|gz') as tar:
        for member in tar:
            path = Path(member.name)
            match = pattern.fullmatch(path.name)
            if not member.isfile() or member.size>8*1024*1024:
                continue
            if path.name==prefix+'-time.txt':
                times = time_axis(tar.extractfile(member).read().decode('latin1'))
            if not match or path.parent.name!='TSparamNew':
                continue
            t = int(match[1])
            kind = match[2]
            if (t,kind) in found:
                raise ValueError(path)
            found.add((t,kind))
            # Never extract arbitrary paths from the archive.
            local = Path(tmp)/'channel.exr'
            local.write_bytes(tar.extractfile(member).read())
            data = read_exr(local,size)
            if kind=='Kd':
                maps[t,:,:,:3] = data
            else:
                if not np.allclose(data[:,:,:1],data):
                    raise ValueError('Expected gray '+str(path))
                maps[t,:,:,3 if kind=='Ks' else 4] = data[:,:,0]
    if len(found)!=count*3 or times is None or len(times)!=count:
        raise ValueError((len(found),times))
    dest = out/name
    dest.mkdir()
    np.save(dest/'linear.npy', maps)
    info = dict(source=archive.name, sha256=sha256(archive.read_bytes()).hexdigest(),
                times=times, unit='seconds', model='TS', size=size,
                channels=['Kd.r','Kd.g','Kd.b','Ks','Sigma'], blender=bpy.app.version_string)
    (dest/'info.json').write_text(json.dumps(info,indent=2)+'\n', encoding='utf8')
    print('LOADED', name, maps.shape, times, flush=True)


if __name__ == '__main__':
    source, folder, *indices = sys.argv[sys.argv.index('--')+1:]
    for index in indices:
        convert(Path(source).resolve(), Path(folder).resolve(), int(index))
