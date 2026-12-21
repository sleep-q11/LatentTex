"""Data preparation and parameter export for TS and GGX surfaces."""
from itertools import combinations
import json

import numpy as np
from PIL import Image

from src.ntc import digest


def read_source(folder):
    info = json.loads((folder/'info.json').read_text())
    if info['model']=='TS':
        src = folder/'linear.npy'
        # Fixed ranges across captures. Keep the published lobe exponent,
        # never reinterpret a fitted Sigma as GGX perceptual roughness.
        linear = np.load(src)
        kd, ks, sigma = linear[:,:,:,:3], linear[:,:,:,3], linear[:,:,:,4]
        info['out_of_range'] = {key:float(((a<0)|(a>cap)).mean()) for key,a,cap in
                                [('Kd',kd,1), ('Ks',ks,4), ('Sigma',sigma,1024)]}
        x = np.zeros((*kd.shape[:3],6),'f4')
        c = np.clip(kd,0,1)
        x[:,:,:,:3] = np.where(c<=.0031308,12.92*c,1.055*c**(1/2.4)-.055)
        x[:,:,:,3] = np.sqrt(ks.clip(0,4)/4)
        x[:,:,:,4] = np.log1p(sigma.clip(0,1024))/np.log(1025)
        data = np.rint(x*255).astype('u1')
    elif info['model']=='ggx':
        src = folder/'maps.npy'
        data = np.load(src)
    else:
        raise ValueError(info['model'])
    info['array_hash'] = digest(src)
    if data.dtype!=np.uint8 or data.shape!=(len(info['times']),info['size'],info['size'],6):
        raise ValueError(data.shape)
    return info, data


def split(times):
    if len(times)<9 or min(np.diff(times))<=0:
        raise ValueError('Need nine or more ordered times')
    pool = sorted(set(times[::2]) | {times[-1]})
    test = sorted(set(times)-set(pool))
    targets = np.linspace(times[0],times[-1],5)[1:-1]
    near = min(combinations(pool[1:-1],3), key=lambda v:sum((t-u)**2 for t,u in zip(v,targets)))
    return pool, test, [times[0],*near,times[-1]]


def maps(x):
    x = np.rint(np.clip(x, 0, 255)).astype('u1')
    arm = np.full_like(x[:, :, :3], 255)
    arm[:, :, 1] = x[:, :, 5]
    return [x[:, :, :3], x[:, :, 3:5], arm]


def write_surface(x, profile, out):
    if profile == 'TS-v1':
        # Preserve the CAVE parameterization instead of fabricating a GGX normal map.
        codes = np.rint(x.clip(0, 255)).astype('f4') / 255
        rgb = codes[:, :, :3]
        kd = np.where(rgb<=.04045, rgb/12.92, ((rgb+.055)/1.055)**2.4)
        np.savez(out/'reflectance.npz', Kd=kd, Ks=4*codes[:, :, 3]**2,
                 Sigma=np.expm1(codes[:, :, 4]*np.float32(np.log(1025))))
        return
    if profile not in ('rust', 'ggx-v1'):
        raise ValueError(profile)
    base, xy, arm = maps(x)
    if profile == 'ggx-v1':
        arm[:, :, 2] = 0  # dielectric sand
    z = np.sqrt(np.maximum(0, 1 - ((xy/127.5 - 1)**2).sum(2)))
    normal = np.dstack((xy, np.rint(127.5*(1+z)).astype('u1')))
    for name, a in zip(('Diffuse', 'nor_gl', 'arm'), (base, normal, arm)):
        Image.fromarray(a).save(out/(name+'.png'))
