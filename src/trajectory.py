"""Linear model of aligned, six-channel material trajectories."""
import numpy as np


def pca(data, k):
    h, w, c = data.shape
    x = data.reshape(-1, c).astype('f4')
    mean = x.mean(0, dtype='f8').astype('f4')
    x -= mean
    # Only the small channel x time covariance needs an eigendecomposition.
    gram = sum(block.T @ block for block in np.array_split(x, 32))
    eig, vec = np.linalg.eigh(gram)
    basis = vec[:, ::-1][:, :k].T.copy()
    scores = (x @ basis.T).reshape(h, w, k)
    energies = eig[::-1].cumsum(dtype='f8')
    return mean, basis, scores, energies / energies[-1]


def quantize(scores):
    lo, hi = scores.min((0, 1)), scores.max((0, 1))
    step = np.maximum(hi - lo, 1e-7) / 255
    return np.rint((scores-lo)/step).clip(0, 255).astype('u1'), lo, step


def interpolate(frames, values, t):
    if not frames[0] <= t <= frames[-1]:
        raise ValueError('Time out of range')
    j = int(np.searchsorted(frames, t))
    if t == frames[j]:
        return values[j]
    u = float(t - frames[j-1]) / float(frames[j] - frames[j-1])
    return (1-u) * values[j-1] + u * values[j]


def synthesize(scores, meta, t):
    frames = meta['frames']
    mean = interpolate(frames, meta['mean'].reshape(-1, 6), t)
    curves = meta['basis'].reshape(scores.shape[2], len(frames), 6)
    basis = interpolate(frames, curves.transpose(1, 0, 2), t)
    return scores @ basis + mean
