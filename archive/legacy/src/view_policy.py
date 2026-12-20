"""Offline policy. This module has no dependency on holdout views or their scores."""
from math import isfinite
from statistics import mean

CANDIDATES = ('adaptive','qat4','bcf')
COUNTS = (1,2,4,8)


def choose(scores, margin=0.):
    if set(scores)!=set(CANDIDATES) or not all(isfinite(v) for v in scores.values()):
        raise ValueError('Expected three finite candidate scores')
    neural = max(CANDIDATES[1:],key=scores.get)
    return neural if scores[neural]-scores['adaptive']>margin else 'adaptive'


def policies(preview, attribute):
    if any(r['split']!='preview' or int(r['seed'])!=42 for r in preview):
        raise ValueError('Holdout supplied to selector')
    cells = {(r['method'],int(r['index'])):float(r['psnr']) for r in preview}
    if len(preview)!=24 or set(cells)!={(m,i) for m in CANDIDATES for i in range(8)}:
        raise ValueError('Missing or repeated preview')
    if len(attribute)!=3 or any(int(r['seed'])!=42 for r in attribute):
        raise ValueError('Need three seed 42 attribute observations')
    loss = {r['method']:-float(r['loss']) for r in attribute}
    picks = {'attribute':choose(loss)}
    for k in COUNTS:
        scores = {m:mean(cells[m,i] for i in range(k)) for m in CANDIDATES}
        picks[f'view{k}'] = choose(scores)
        if k in (1,8):
            picks[f'cost{k}'] = choose(scores,1.)
    for i in range(8):
        picks[f'solo{i}'] = choose({m:cells[m,i] for m in CANDIDATES})
    return picks
