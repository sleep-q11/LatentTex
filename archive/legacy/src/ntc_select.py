"""Offline selection on preview data only. No class, material, or test-view overrides."""
from math import isfinite

POLICIES = {'stock':('mid',),'sensitivity':('weighted',),'pair':('mid','weighted'),
            'rates':('low','mid','high'),'combined':('low','mid','high','weighted')}


def solve(rows,choices,cap,floor=None):
    """Exact multiple-choice knapsack with domination pruning. Scores add in dB."""
    states = {0:(0.,())}
    for options in rows:
        merged = {}
        for cost,(score,path) in states.items():
            for arm in choices:
                price,db = options[arm]
                if price<=0 or not isfinite(db):
                    raise ValueError('Invalid candidate')
                size = cost+price
                if size<=cap and (size not in merged or score+db>merged[size][0]):
                    merged[size] = score+db,path+(arm,)
        states = {}
        best = -float('inf')
        for size,pair in sorted(merged.items()):
            if pair[0]>best:
                states[size] = pair
                best = pair[0]
    if not states:
        raise ValueError('Budget is infeasible')
    feasible = [size for size,(db,_) in states.items() if floor is None or db>=floor-1e-10]
    if not feasible:
        raise ValueError('Quality floor is infeasible')
    size = max(feasible) if floor is None else min(feasible)
    return size,states[size][1]


def choose(preview):
    rows = list(preview.values())
    cap = sum(r['mid'][0] for r in rows)
    plans = {}
    for key,allowed in POLICIES.items():
        cost,picks = solve(rows,allowed,cap)
        plans[key] = dict(bytes=cost,choices=dict(zip(preview,picks,strict=True)))
    cost,picks = solve(rows,POLICIES['combined'],cap,sum(r['mid'][1] for r in rows))
    plans['compact'] = dict(bytes=cost,choices=dict(zip(preview,picks,strict=True)))
    return dict(cap=cap,plans=plans)
