"""Exact multiple-choice knapsack for quantized memory and neural draw counts."""
from dataclasses import dataclass
from math import isfinite
import numpy as np


@dataclass(frozen=True)
class Option:
    key: str
    kib: int
    neural: bool
    score: float


def solve(groups, budget, limit):
    """Return one option per group. Ties prefer fewer neural decodes then fewer KiB."""
    if not groups or budget<=0 or not 0<=limit<=len(groups):
        raise ValueError('Invalid constraints')
    # At each (count, exact cost), store the best sum so far and the last choice.
    best = np.full((limit+1,budget+1),-np.inf)
    best[0,0] = 0.
    trace = []
    for group in groups:
        if not group or len({r.key for r in group})!=len(group):
            raise ValueError('Empty or duplicate options')
        if any(r.kib<=0 or not isfinite(r.score) for r in group):
            raise ValueError('Invalid cost or score')
        new = np.full_like(best,-np.inf)
        parent = np.full(best.shape,-1,dtype=np.int32)
        # Discard options dominated within the same compute class.
        high = {False:-np.inf,True:-np.inf}
        for j,r in sorted(enumerate(group),key=lambda x:(x[1].kib,-x[1].score,x[1].key)):
            c,k = int(r.neural),r.kib
            if c>limit or k>budget or r.score<=high[r.neural]:
                continue
            high[r.neural] = r.score
            proposed = best[:limit+1-c,:budget+1-k]+r.score
            current = new[c:,k:]
            better = proposed>current
            np.copyto(current,proposed,where=better)
            parent[c:,k:][better] = j
        best = new
        trace.append(parent)
    i,b = np.unravel_index(best.argmax(),best.shape)
    if not np.isfinite(best[i,b]):
        raise ValueError('No feasible allocation')
    picks = []
    for group,parent in zip(reversed(groups),reversed(trace)):
        r = group[parent[i,b]]
        picks.append(r)
        i,b = i-int(r.neural),b-r.kib
    return picks[::-1]
