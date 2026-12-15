"""Display RGB scores with explicit foreground support."""
import flip_evaluator
import numpy as np
import torch
from torch.nn import functional as F


def mask_for(view, side):
    if view[0]!='sphere':
        return np.ones((side,side),bool)
    q = ((np.arange(side)+.5)/side-.5)*2/view[2]
    return q[:,None]**2+q[None,:]**2<1.


def structural(x, y, mask, device):
    a,b = [torch.as_tensor(v,device=device).permute(2,0,1) for v in (x,y)]
    m = torch.as_tensor(mask,device=device,dtype=torch.float32)
    valid = F.max_pool2d((1-m)[None],11,stride=1)[0]==0
    axis = torch.arange(-5,6,device=device,dtype=torch.float32)
    g = torch.softmax(-axis.square()/(2*1.5**2),dim=0)
    batch = torch.cat((a,b,a*a,b*b,a*b))[:,None]
    smoothed = F.conv2d(F.conv2d(batch,g[None,None,None,:]),g[None,None,:,None])
    ax,by,xx,yy,xy = smoothed[:,0].chunk(5)
    mu = (2*ax*by+.01**2)/(ax.square()+by.square()+.01**2)
    cov = (2*(xy-ax*by)+.03**2)/(xx-ax.square()+yy-by.square()+.03**2)
    return float((mu*cov)[:,valid].mean().clamp(-1.,1.))


def quality(ref, image, mask, device='cpu', perceptual=True):
    if ref.shape!=image.shape or ref.shape[:2]!=mask.shape or not mask.any():
        raise ValueError('Bad image pair or empty mask')
    x,y = [np.ascontiguousarray(v,dtype=np.float32)/255 for v in (ref,image)]
    diff = np.square(x-y).mean(2,dtype=np.float64)
    mse = float(diff[mask].mean())
    row = dict(pixels=int(mask.sum()),mse=mse,psnr=float(-10*np.log10(max(mse,1e-15))))
    if perceptual:
        row['ssim'] = structural(x,y,mask,device)
        flip,_,_ = flip_evaluator.evaluate(x,y,'LDR',inputsRGB=True,applyMagma=False,
                                           parameters={'ppd':67.0})
        row['flip'] = float(flip[...,0][mask].mean(dtype=np.float64))
    if not all(np.isfinite(v) for v in row.values()):
        raise ValueError('Invalid image metrics')
    return row
