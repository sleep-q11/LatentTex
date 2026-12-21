"""Recompute the course report from versioned CSVs, optionally checking local assets."""
import argparse
import csv
import hashlib
import json
import math
from collections import Counter
from pathlib import Path
from statistics import mean, median, quantiles

ROOT = Path(__file__).resolve().parents[1]
RUNS = ROOT/'outputs/runs'
MATERIALS = ('sand', 'rock', 'wood', 'brick', 'paint', 'cement', 'agedwood', 'leather')
VARIANTS = ('full', 'linear', 'fixed', 'absolute', 'motion')
MODES = ('base_hi', 'gate_hi', 'base_lo', 'gate_lo')


def read(path):
    return json.loads(path.read_bytes())


def rows(path):
    with path.open(encoding='utf-8', newline='') as f:
        return list(csv.DictReader(f))


def check(condition, label):
    if not condition:
        raise ValueError('Mismatch: ' + str(label))


def near(actual, expected, label, tol=1e-7):
    check(math.isclose(actual, expected, abs_tol=tol, rel_tol=0), (label, actual, expected))


def verify_files(folder, meta):
    files = [p for p in folder.rglob('*') if p.is_file()]
    check(sum(p.stat().st_size for p in files) == meta['bytes'], folder)
    hashes = {p.relative_to(folder).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
              for p in files}
    check(hashes == meta['sha256'], folder)


def quality(data, materials, modes, reference, engine=False):
    field = 'mode' if engine else 'method'
    expected = Counter()
    for name, m in materials.items():
        for mode in modes:
            for t in [m['pool'][0], *m['test'], m['pool'][-1]]:
                for angle in ([.08, .55, 1.15] if engine else [None]):
                    expected[name, mode, t, angle] += 1
    actual = Counter()
    for r in data:
        name, t = r['material'], int(r['time'])
        key = (name, r[field], t, float(r['angle']) if engine else None)
        actual[key] += 1
        m = materials[name]
        held = t in m['test']
        check(r['held_out'] == str(held) if engine else r['group'] == ('test' if held else 'end'), key)
        check(bool(r['change_mse']) == (t != m['pool'][0]), key)
        if not engine:
            near(mean(float(r[k]) for k in ('front','middle','side')), float(r['psnr']), key)
    check(actual == expected, 'missing, extra or duplicate scores')
    for mode in modes:
        values = []
        for name, m in materials.items():
            batch = [r for r in data if r['material'] == name and r[field] == mode]
            psnr = mean(float(r['psnr']) for r in batch if int(r['time']) in m['test'])
            change = math.sqrt(mean(float(r['change_mse']) for r in batch if r['change_mse']))
            ref = reference[mode]['materials'][name] if engine else m['scores'][mode]
            near(psnr, ref['psnr'], (mode, name))
            near(change, ref['change_rmse'], (mode, name))
            values.append((psnr, change))
        p, c = map(mean, zip(*values))
        if engine:
            near(p, reference[mode]['psnr'], mode)
            near(c, reference[mode]['change_rmse'], mode)
        size = '' if engine else sum(m['packages'][mode]['bytes'] for m in materials.values())
        print(f'{mode:9}  {p:.5f} dB  change {c:.5f}  {size}')


def timings(data, key, modes, rounds, count, ref, street=False):
    field = 'trial' if street else 'round'
    actual = Counter((r[key], int(r[field]), int(r['frame'])) for r in data)
    expected = Counter((m, j, i) for m in modes for j in range(rounds) for i in range(count))
    check(actual == expected, 'timing frame IDs')
    for mode in modes:
        sample = [float(r['gpu_ms']) for r in data if r[key] == mode and (street or int(r[field]))]
        metrics = ref[mode]['gpu_ms' if street else 'gpu']
        near(median(sample), metrics['median'], mode, 1e-5)
        near(quantiles(sample, n=100, method='inclusive')[94], metrics['p95'], mode, 1e-5)


def audit(assets=False):
    research = ROOT/'research'
    splits = {}
    for suffix in ('v1','low'):
        path = research/'time_gates'
        if suffix == 'low':
            path = path/'low'
        materials = read(path/'summary.json')['materials']
        check(set(materials) == set(MATERIALS), path)
        for name, m in materials.items():
            pool, test = m['pool'], m['test']
            times = sorted(set(pool+test))
            check(pool == sorted(set(times[::2]+times[-1:])) and test == sorted(set(times)-set(pool)), name)
            identity = (m['sha256'], pool, test)
            check(splits.setdefault(name, identity) == identity, name)
            packages = m['packages']
            check(set(packages) == set(VARIANTS), name)
            check(len({p['sha256']['material.ntc'] for p in packages.values()}) == 1, name)
            if assets:
                for method, meta in packages.items():
                    prefix = 'local_time_' if method == 'full' else 'time_gates_'
                    verify_files(RUNS/(prefix+suffix)/name/method/'package', meta)
        check((sum(len(m['pool']) for m in materials.values()),
               sum(len(m['test']) for m in materials.values())) == (76, 66), path)
        print('Offline', suffix)
        quality(rows(path/'scores.csv'), materials, VARIANTS, None)
    engine = research/'godot_adaptive'
    info = read(engine/'summary.json')
    print('Godot BC7')
    quality(rows(engine/'quality.csv'), materials, MODES, info['quality'], engine=True)
    if assets:
        root = RUNS/'godot_adaptive_v1'
        sizes = read(root/'sizes.json')
        for mode in MODES:
            verify_files(root/'bundles'/mode, sizes[mode])
            check(sizes[mode]['bytes'] == info['bundle_bytes'][mode], mode)
            path = research/'time_gates'/('low' if mode.endswith('lo') else '')
            for name, m in read(path/'summary.json')['materials'].items():
                check(sizes[mode]['sha256'][name+'/material.ntc'] ==
                      m['packages']['full']['sha256']['material.ntc'], (mode,name))
    for size in ('1080p','4k'):
        timings(rows(engine/(size+'_timings.csv')), 'mode', MODES, 9, 240, info[size]['results'])
    for csv_name, summary in [('simple','simple'), ('timings','summary')]:
        path = research/'godot_green'
        timings(rows(path/(csv_name+'.csv')), 'condition', ('rain','wet','sweep','dry'), 3, 180,
                read(path/(summary+'.json'))['results'], street=True)
    print('OK: 8 materials, 76 fit + 66 held out, 15360 steady viewport + 4320 street frames')
    if assets:
        print('OK: verified bytes and SHA-256 for 80 offline packages and 4 Godot bundles')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--assets', action='store_true', help='also verify local model files')
    audit(parser.parse_args().assets)
