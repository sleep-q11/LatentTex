"""Build external Godot material bundles. Only the NTC variant needs runtime transcoding."""
import argparse
import json
from pathlib import Path
import shutil
import struct
import zipfile

import numpy as np
from PIL import Image

from scripts.rust_demo import coefficients
from scripts.rust_pca import SDK_HASH
from scripts.weather_fit import read_source
from src.ntc import CLI, digest, invoke, save

MATERIALS = ('sand','rock','wood','brick')
MODES = ('ends','curve','five','pca','ntc','mix')
# Exploratory preset chosen after the five-route comparison. No CLI needed at runtime.
MIX = dict(sand='curve',rock='five',wood='pca',brick='pca')


def cooked_channels(x, staf):
    # Four BC7 channels, plus BC4 (Sigma) or BC5 (XY).
    primary = x[:, :, [0,1,2,3 if staf else 5]]
    aux = x[:, :, 4:6] if staf else x[:, :, 3:5]
    return np.ascontiguousarray(primary), np.ascontiguousarray(aux)


def progress_curve(states):
    # Least-squares fit of a single mix weight at each knot, using training data only.
    start = states[0].astype('f4')
    span = states[-1]-start
    norm = np.sum(span**2,dtype='f8')
    weights = [np.sum((x-start)*span,dtype='f8')/max(norm,1e-10) for x in states]
    weights[0], weights[-1] = 0., 1.
    return np.clip(weights,0,1)


def table_bytes(times, values):
    t = np.asarray(times, dtype='f8')
    if len(t)<2 or min(np.diff(t))<=0:
        raise ValueError(times)
    values = np.asarray(values).reshape(len(t),-1)
    if not np.isfinite(values).all():
        raise ValueError('Bad curve')
    return np.column_stack(((t-t[0])/(t[-1]-t[0]),values)).astype('<f4').tobytes()


def pca_table(meta):
    # Six dot products, each with two vec4 inputs. Store six biases in two more vec4s.
    a = coefficients(meta)
    bias = np.pad(a[:,:,8],((0,0),(0,2)))
    return table_bytes(meta['frames'],np.column_stack((a[:,:,:8].reshape(len(a),48),bias)))


def dds_check(file, size, fmt):
    blob = file.read_bytes()
    w,h,mips = struct.unpack_from('<II8xI',blob,12)
    if (blob[:4]!=b'DDS ' or blob[84:88]!=b'DX10' or w!=size or h!=size or
            mips!=size.bit_length() or struct.unpack_from('<I',blob,128)[0]!=fmt):
        raise ValueError((file,w,h,mips,fmt))
    blocks = sum(((max(size>>i,1)+3)//4)**2 for i in range(mips))
    if len(blob)!=148+blocks*(8 if fmt==80 else 16):
        raise ValueError('Wrong block count')


def compress_pair(folder, primary, aux, staf):
    folder.mkdir(parents=True)
    Image.fromarray(primary).save(folder/'a.png')
    # Use an RGB source so RG really selects the two XY components, not gray and alpha.
    img = aux[:,:,0] if staf else np.dstack((aux, np.zeros_like(aux[:,:,0])))
    Image.fromarray(img).save(folder/'b.png')
    save(folder/'input.json',dict(textures=[
        dict(name='a',fileName='a.png',channelSwizzle='RGBA',bcFormat='BC7'),
        dict(name='b',fileName='b.png',channelSwizzle='R' if staf else 'RG',
             bcFormat='BC4' if staf else 'BC5')]))
    invoke([folder/'input.json','--vk','-g','--saveMips','--no-dithering','-i',folder/'bc'],
           folder/'encode.log')
    dds_check(folder/'bc/a.dds',len(primary),98)
    dds_check(folder/'bc/b.dds',len(primary),80 if staf else 83)


def build_material(name, source, run, out):
    info,x = read_source(source/name)
    split = json.loads((run/name/'split.json').read_text())
    if info!=split['info']:
        raise ValueError('Source data do not match '+name)
    staf = info['model']=='TS'
    times = info['times']
    full, five = [split['anchors'][k] for k in ('full','five')]
    delivery = {mode:out/'bundles'/mode/name for mode in MODES if mode!='mix'}
    for path in delivery.values():
        path.mkdir(parents=True)
    tmp = out/'work'/name
    ref = out/'reference'/name
    ref.mkdir(parents=True)
    for t in split['test']:
        a,b = cooked_channels(x[times.index(t)],staf)
        (ref/f'{t}.bin').write_bytes(a.tobytes()+b.tobytes())
    for i,t in enumerate(five):
        a,b = cooked_channels(x[times.index(t)],staf)
        folder = tmp/str(t)
        compress_pair(folder,a,b,staf)
        for ch in ('a','b'):
            src = folder/f'bc/{ch}.dds'
            shutil.copyfile(src,delivery['five']/f'{ch}{i}.dds')
            if i==0 or i==4:
                for k in ('curve','ends'):
                    shutil.copyfile(src,delivery[k]/f'{ch}{i//4}.dds')
    lookup = progress_curve([x[times.index(t)] for t in full])
    (delivery['curve']/'curve.bin').write_bytes(table_bytes(full,lookup))
    (delivery['five']/'curve.bin').write_bytes(table_bytes(five,np.arange(5)))
    root = run/name/'full'
    stats = json.loads((root/'stats.json').read_text())
    if stats['sha256']!={p.name:digest(p) for p in (root/'package').iterdir()}:
        raise ValueError('Unrecognized package')
    with np.load(root/'package/curves.npz') as meta:
        if meta['frames'].tolist()!=full:
            raise ValueError('Wrong samples')
        table = pca_table(meta)
    for k in ('ntc','pca'):
        (delivery[k]/'curve.bin').write_bytes(table)
    shutil.copyfile(root/'package/material.ntc',delivery['ntc']/'material.ntc')
    invoke([root/'input.json','--vk','-g','--saveMips','--no-dithering','-B','BC7',
            '-i',delivery['pca']],tmp/'pca.log')
    for path in delivery['pca'].glob('*.dds'):
        dds_check(path,info['size'],98)
    print(name, 'ready',flush=True)
    return dict(id=name,size=info['size'],ts=staf,duration=times[-1]), split['test']


def package(out, mode, assets):
    folder = out/'bundles'/mode
    if mode=='mix':
        assets = [dict(item,route=MIX[item['id']]) for item in assets]
        for name,route in MIX.items():
            shutil.copytree(out/'bundles'/route/name,folder/name)
    save(folder/'assets.json',dict(mode=mode, materials=assets))
    files = sorted(f for f in folder.rglob('*') if f.is_file())
    pack = out/(mode+'.zip')
    with zipfile.ZipFile(pack,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=9) as z:
        for f in files:
            z.write(f,f.relative_to(folder).as_posix())
    return dict(bytes=sum(f.stat().st_size for f in files),zip_bytes=pack.stat().st_size,
                sha256={f.relative_to(folder).as_posix():digest(f) for f in files})


def portable(out):
    """Create an isolated Godot project for the SDK-free, post-hoc preset."""
    dest = out/'standalone'
    dest.mkdir()
    for name in ['project.godot','main.tscn','main.gd','interface.gd','loader.gd',
                 'material.gdshader.txt','Run-weather.cmd']:
        shutil.copyfile(Path('engine/godot')/name,dest/name)
    shutil.copyfile('src/weather.glsl',dest/'lighting.txt')
    shutil.copytree(out/'bundles/mix',dest/'data/bundles/mix')
    (dest/'data/.gdignore').touch()
    (dest/'SOURCES.txt').write_text(
        "Academic and research use only. No public redistribution.\n"
        "Rock, wood and brick: Columbia CAVE STAF, Gu et al. (2006).\n"
        "https://www.cs.columbia.edu/CAVE/databases/staf/STAF_download.html\n"
        "Sand: Chen Liu and Tobias Ritschel, UCL, https://doi.org/10.5522/04/27284667\n"
        "CC BY 4.0 https://creativecommons.org/licenses/by/4.0/\n"
        "Derived using baking, resampling, compression and relighting.\n",encoding='utf8')


def build(source,run,out):
    if digest(CLI)!=SDK_HASH:
        raise ValueError('Unexpected ntc-cli version')
    out.mkdir(parents=True)
    assets, tests = [], {}
    for name in MATERIALS:
        item, tests[name] = build_material(name,source,run,out)
        assets.append(item)
    save(out/'reference/test.json',tests)
    summary = {}
    for mode in MODES:
        summary[mode] = package(out,mode,assets)
        print(mode,summary[mode]['bytes'],summary[mode]['zip_bytes'])
    save(out/'sizes.json',summary)
    portable(out)


if __name__=='__main__':
    p = argparse.ArgumentParser()
    p.add_argument('out',type=Path)
    p.add_argument('--source',type=Path,default=Path('outputs/runs/weather_sources'))
    p.add_argument('--run',type=Path,default=Path('outputs/runs/weather_v1'))
    args = p.parse_args()
    build(args.source,args.run,args.out)
