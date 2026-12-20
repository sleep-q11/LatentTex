"""Estimate when each texel crosses the midpoint of the measured roughness range."""
import argparse
from pathlib import Path

import numpy as np

from scripts.eval_rust_weights import TEST, TIMES, check_bakes, write_csv
from scripts.eval_rust import load
from scripts.rust_pca import FRAMES, TRAIN, interpolate, maps, read_frame, save


def crossing(frames, roughness, threshold):
    """First upward crossing by linear interpolation, NaN for no event."""
    if len(frames)!=len(roughness) or np.any(np.diff(frames)<=0):
        raise ValueError('Need ordered observations')
    when = np.full(roughness[0].shape, np.nan, dtype='f4')
    when[roughness[0] >= threshold] = frames[0]
    for t, u, a, b in zip(frames, frames[1:], roughness, roughness[1:]):
        valid = np.isnan(when) & (a < threshold) & (b >= threshold)
        x = a[valid].astype('f4')
        when[valid] = t + (u-t)*(threshold-x)/(b[valid]-x)
    return when


def compare(ref, pred):
    a, b = np.isfinite(ref), np.isfinite(pred)
    both = a & b
    delta = pred[both] - ref[both]
    return dict(matches=int(both.sum()), missed=int((a & ~b).sum()), extra=int((~a & b).sum()),
                mae=float(np.abs(delta).mean(dtype='f8')), median=float(np.median(np.abs(delta))),
                p90=float(np.percentile(np.abs(delta), 90)), bias=float(delta.mean(dtype='f8')))


def evaluate(root, run, out):
    check_bakes()
    out.mkdir(parents=True)
    times = [0, *TIMES, 99]
    baked = [read_frame(TRAIN, t)[:, :, 5].copy() for t in FRAMES]
    reference = [baked[0], *[read_frame(TEST, t)[:, :, 5].copy() for t in TIMES], baked[-1]]
    threshold = (float(baked[0].min()) + float(baked[-1].max())) / 2
    when = crossing(times, reference, threshold)

    def segment(knots, frames):
        return [np.rint(interpolate(knots, frames, t).clip(0,255)).astype('u1') for t in times]

    ntc = [load(root/f'f{t:03d}')[1][:, :, 5].copy() for t in FRAMES]
    versions = dict(raw9=segment(FRAMES,baked), raw2=segment([0,99],[baked[0],baked[-1]]),
                    independent=segment(FRAMES,ntc), ends=segment([0,99],[ntc[0],ntc[-1]]))
    for name in ('uniform36','impact32'):
        _, predict = load(run/name)
        versions[name] = [maps(predict(t))[2][:, :, 1].copy() for t in times]
    # Isolate temporal interpolation in the demo by holding the spatial decoder fixed.
    _, full = load(run/'impact32')
    versions['impact_ends'] = segment([0,99],[full(0)[:,:,5],full(99)[:,:,5]])
    results, rows = {}, []
    for name, seq in versions.items():
        results[name] = compare(when, crossing(times, seq, threshold))
        for t, a, b in zip(times, reference, seq):
            rows.append(dict(method=name, frame=t, reference=float((a>=threshold).mean()),
                             estimate=float((b>=threshold).mean()),
                             disagreement=float(((a>=threshold)!=(b>=threshold)).mean())))
        results[name]['disagreement'] = float(np.mean([r['disagreement'] for r in rows
                                                       if r['method']==name and r['frame'] in TIMES]))
        print(name, results[name])
    write_csv(out/'coverage.csv', rows)
    save(out/'timing.json', dict(times=times, threshold=threshold, pixels=when.size,
                                 reference_crossed=int(np.isfinite(when).sum()), methods=results))


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('root', type=Path)
    p.add_argument('run', type=Path)
    p.add_argument('out', type=Path)
    args = p.parse_args()
    evaluate(args.root, args.run, args.out)
