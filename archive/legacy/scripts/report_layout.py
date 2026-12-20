"""Recompute phase 2J accounting, paired timings and local interactive report."""
import argparse
import json
from pathlib import Path

import numpy as np

from viewer.allocate import read, PREVIEW, LIGHTS, VIEWS
from viewer.memory_choice import choices
from viewer.bench_layout import CODECS, DEST, LABELS, MODES, SIZES
from viewer.profile import csv_out
from viewer.size_probe import WIDTHS


def aggregate(folder):
    resource = {r['label']:r for r in read(folder/'resources.csv')}
    buckets = read(folder/'buckets.csv')
    checks = read(folder/'validation.csv')
    samples = read(folder/'gpu.csv')
    if set(resource)!=set(LABELS) or len(samples)!=180:
        raise ValueError('Missing strategies or GPU samples')
    validations = {(r['codec'],int(r['width']),float(r['light']),int(r['tile'])) for r in checks}
    expected = {(k,w,a,i) for k in CODECS for w,a in [(1536,-1.15),(1536,.45),(1536,1.15),(1920,.45)]
                for i in range(36)}
    if validations!=expected or len(checks)!=len(expected) or any(int(r['max_error']) for r in checks):
        raise ValueError('Invalid visual comparison')
    memory,stats = [],[]
    for k in CODECS:
        base = resource[k+'_single']
        for mode in MODES:
            label = k+'_'+mode
            p = resource[label]
            group = [r for r in buckets if r['label']==label]
            overhead = int(p['payload'])-int(base['payload'])
            if (len(group)!=int(p['objects']) or sum(int(r['bytes']) for r in group)!=int(p['texture'])
                    or any(p[key]!=base[key] for key in ('disk','texture'))
                    or overhead!=int(p['table'])-int(base['table'])):
                raise ValueError('Inconsistent resource totals')
            trials = []
            for t in (0,1):
                rows = read(folder/f'mem_{t}_{label}.csv')
                if [int(r['copies']) for r in rows]!=[0,1,2,5,9,17,33]:
                    raise ValueError('Missing memory sample')
                for r in rows:
                    if (int(r['trial'])!=t or r['method']!=label or int(r['position'])!=LABELS[::1 if t==0 else -1].index(label)
                            or int(r['bytes'])!=int(r['copies'])*int(p['payload'])):
                        raise ValueError('Invalid allocation metadata')
                x = [int(r['usage']) for r in rows]
                trials.append([(x[1]-x[0])/2**20,(x[-1]-x[1])/32/2**20])
            first,mib = np.mean(trials,axis=0)
            memory.append(dict(**p,first_mib=first,mib=mib,trial0=trials[0][1],trial1=trials[1][1]))
            for w,h in SIZES:
                records = [r for r in samples if int(r['width'])==w and int(r['height'])==h]
                if (sorted(int(r['trial']) for r in records)!=list(range(60)) or
                        any(set(r['order'].split())!=set(LABELS) for r in records)):
                    raise ValueError('Incomplete paired samples')
                a = np.array([float(r[label]) for r in records])
                b = np.array([float(r[k+'_single']) for r in records])
                if not np.isfinite(a).all() or a.min()<=0:
                    raise ValueError('Invalid GPU time')
                stats.append(dict(label=label,height=h,median=np.median(a),p95=np.percentile(a,95),
                                  paired_delta=np.median(a-b)))
    return memory,stats


def choice_stats(folder,mem):
    calibration = read(folder/'calibrate.csv')
    if (len(calibration)!=48 or
            {(r['format'],int(r['width'])) for r in calibration}!=
            {(fmt,w) for fmt in ('bc5','bc7') for w in range(32,217,8)} or
            any(r['layout']!='single' or int(r['count'])!=512 or
                (int(r['after'])-int(r['before']))/512!=float(r['per_map']) for r in calibration)):
        raise ValueError('Invalid calibration')
    picks = read(folder/'choice.csv')
    quality = read(folder/'quality.csv')
    gpu = read(folder/'choice_gpu.csv')
    memory = read(folder/'choice_memory.csv')
    reference = next(r for r in mem if r['label']=='adaptive_single')
    if picks!=[{k:str(v) for k,v in r.items()} for r in choices(folder)]:
        raise ValueError('Cannot reproduce selection')
    expected = {('plane',a,0.,0.) for a in LIGHTS}|{('sphere',*v) for v in VIEWS}
    if len(quality)!=len(picks)*len(expected) or [int(r['trial']) for r in gpu]!=list(range(60)):
        raise ValueError('Incomplete comparison')
    for p in picks:
        rows = [r for r in quality if r['material']==p['material']]
        if {(r['shape'],float(r['angle']),float(r['u']),float(r['v'])) for r in rows}!=expected:
            raise ValueError('View mismatch')
        for r in rows:
            loss = float(r['baseline'])-float(r['selected'])
            preview = r['shape']=='plane' and float(r['angle'])==PREVIEW
            if (not np.isclose(loss,float(r['loss'])) or (preview and
                    (loss>.250001 or not np.isclose(loss,float(p['loss_db']),atol=1e-6)))
                    or (p['changed']=='0' and loss!=0)):
                raise ValueError('Inconsistent readback')
        for s in ('plane','sphere'):
            losses = [float(r['loss']) for r in rows if r['shape']==s and
                      (s!='plane' or float(r['angle'])!=PREVIEW)]
            p[s] = np.mean(losses)
            p[s+'_max'] = max(losses)
    disk = sum(int(p['bytes']) for p in picks)
    payload = disk+int(reference['payload'])-int(reference['disk'])
    trials = []
    for t in (0,1):
        rows = [r for r in memory if int(r['trial'])==t]
        if ([int(r['copies']) for r in rows]!=[0,1,2,5,9,17,33] or
                any(int(r['bytes'])!=payload*int(r['copies']) for r in rows)):
            raise ValueError('Allocation mismatch')
        trials.append((int(rows[-1]['usage'])-int(rows[1]['usage']))/32/2**20)
    result = dict(changed=sum(int(p['changed']) for p in picks),disk=disk,payload=payload,
                  trial0=trials[0],trial1=trials[1],mib=np.mean(trials),
                  savings=1-np.mean(trials)/reference['mib'])
    for s in ('plane','sphere'):
        losses = [float(r['loss']) for r in quality if r['shape']==s and
                  (s!='plane' or float(r['angle'])!=PREVIEW)]
        result.update({s:np.mean(losses),s+'_max':max(losses),s+'_over':sum(x>.25 for x in losses)})
    for k in ('baseline','selected'):
        a = [float(r[k]) for r in gpu]
        result[k+'_ms'] = np.median(a)
        result[k+'_p95'] = np.percentile(a,95)
    result['paired_ms'] = np.median([float(r['selected'])-float(r['baseline']) for r in gpu])
    return result,picks


def report(folder,output=None):
    output = output or folder
    output.mkdir(parents=True,exist_ok=True)
    mem,gpu = aggregate(folder)
    sizes = read(folder/'sizes.csv')
    if [(int(r['width']),r['layout']) for r in sizes]!=[(w,m) for w in WIDTHS for m in MODES]:
        raise ValueError('Missing size measurements')
    for r in sizes:
        if (int(r['raw'])!=int(r['width'])**2 or int(r['count'])!=512
                or (int(r['after'])-int(r['before']))/512!=float(r['per_map'])):
            raise ValueError('Size arithmetic mismatch')
    ram = {r['label']:r['mib'] for r in mem}
    old,new = [ram['adaptive_'+m]-ram['auto_'+m] for m in MODES]
    reduction = 1-abs(new/old) if old else None
    print('gap MiB',old,new,'reduction',reduction)
    choice,picks = choice_stats(folder,mem)
    print(choice)
    for name,rows in [('allocation',mem),('timing',gpu),('choice_stats',[choice])]:
        csv_out(output/(name+'.csv'),rows)
    page = Path(__file__).with_name('layout.html').read_text(encoding='utf8')
    data = dict(mem=mem,gpu=gpu,sizes=sizes,reduction=reduction,old=old,new=new,choice=choice,picks=picks)
    with (output/'index.html').open('x',encoding='utf8') as f:
        f.write(page.replace('/*DATA*/',json.dumps(data,allow_nan=False)))


if __name__=='__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--out',type=Path,default=DEST)
    p.add_argument('--input',type=Path,help='Read measurements from an existing archive')
    args = p.parse_args()
    report(args.input or args.out,args.out)
