"""Static opponents of the registered proposal vs the frozen C5 Q policy (plan static_opponents, approved 2026-11-03:
"chốt thay đối thủ chính"). Exact evaluation under reward_reference_v1_base, H = d* + 1, 15 tuning entries only.
Trains nothing, changes no artifact; maxprob_replan / DP rows stay in the r4 results as supplementary baselines.

    python scripts/benchmark_static_opponents.py check <plan.yaml> <out dir>
    python scripts/benchmark_static_opponents.py run   <plan.yaml> <out dir>
    python scripts/benchmark_static_opponents.py --worker <plan.yaml> <entry> <out dir>

Per entry (one child process, killed at the plan's limit; a killed entry is `inconclusive`, never re-run with a larger budget):
* static_hop      : fewest-steps path (Dijkstra, unit weights), planned ONCE; K seeded random tie-breaks (primary = their mean: one
                    arbitrary shortest path) plus the deterministic id-order tie-break; best / worst reported;
* static_weighted : most probable path (weight -log p), planned once, deterministic;
* greedy          : one-step greedy over the Q filter's offer (highest immediate success probability, ties by smallest id);
* each static path under both break rules: 'stop' (repo StaticPath semantics) and 'smallest_id' (fallback of every other policy).
Invariants (stop the run): smallest_id and greedy values <= DP_full / DP_filtered + tol; identity 100 P(goal) - actions = return for
the 'smallest_id' variant and greedy; the r4 rows for the entry exist.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
import subprocess
import sys
import time
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
sys.path.insert(0, str(ROOT / 'src'))


def read_lines(path):
    path = Path(path)
    return [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines() if line.strip()] if path.exists() else []


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def tag(entry):
    return entry[-4:]


def worker(plan_path, entry, out):
    from r3_tuning import build, horizon_of
    from rladpath.env import legal_cache, membership_index
    from rladpath.env import reward_reference as rr
    from rladpath.env import reward_reference_exact as rx
    from rladpath.env import reward_reference_fast_eval as fe
    from rladpath.experiment_v2 import static_baselines as sbl
    from rladpath.experiment_v2 import v22
    sys.setrecursionlimit(10_000)
    plan = yaml.safe_load(open(plan_path, encoding='utf-8'))
    tol, limit = plan['tolerance'], plan['evaluation_deadline_seconds']
    r3 = yaml.safe_load(open(ROOT / plan['r3_plan'], encoding='utf-8'))
    graph, actions = build(r3)
    cfg = v22.read_config(ROOT / r3['env_config']['path'])
    table, p_max = v22.load_table22(ROOT / r3['risk_table']['path'])
    d_star = horizon_of(r3, entry)
    task = {'entry': entry, 'target': r3['target'], 'horizon': d_star + plan['horizon_offset'], 'goal_mode': r3['goal_mode']}
    base = {r['stage']: r for r in read_lines(ROOT / plan['baseline']['results']) if r['entry'] == entry and r.get('seed') is None}
    dp_full, dp_filtered = base['dp_full']['dp_value'], base['dp_filtered']['dp_value']
    started = time.perf_counter()
    deadline = lambda: time.perf_counter() + limit  # noqa: E731

    def evaluate_path(path, on_break):
        t0 = time.perf_counter()
        v, g, n = sbl.static_path_evaluate(env, path, deadline=deadline(), on_break=on_break)
        return {'return': v, 'goal_probability': g, 'expected_actions': n, 'evaluation_seconds': round(time.perf_counter() - t0, 3)}

    with membership_index.fast_membership(), legal_cache.fast_legal_actions():
        env = rr.make_reference_env('base', cfg, table, p_max, graph, actions, task)
        row = {'entry': entry, 'd_star': d_star, 'horizon': task['horizon'], 'plan_sha256': sha256(plan_path), 'status': 'complete',
               'dp_full': dp_full, 'dp_filtered': dp_filtered, 'opponents': {}}
        # deterministic hop path, K seeded random tie-breaks, weighted path
        t0 = time.perf_counter()
        hop = sbl.plan_static_path(env, sbl.hop_weight, deadline=deadline())
        plan_s = round(time.perf_counter() - t0, 3)
        row['opponents']['static_hop_id_order'] = {'path': hop, 'path_length': len(hop) if hop else None, 'plan_seconds': plan_s,
                                                   **{b: evaluate_path(hop, b) for b in ('stop', 'smallest_id')}}
        samples = []
        for k in range(plan['tie_samples']):
            rng = random.Random(f"{plan['bench_seed']}:tie:{entry}:{k}")
            t0 = time.perf_counter()
            path = sbl.plan_static_path(env, sbl.hop_weight, rng=rng, deadline=deadline())
            samples.append({'k': k, 'path': path, 'path_length': len(path) if path else None,
                            'plan_seconds': round(time.perf_counter() - t0, 3), **{b: evaluate_path(path, b) for b in ('stop', 'smallest_id')}})
        row['opponents']['static_hop_ties'] = {'samples': samples, 'distinct_paths': len({tuple(s['path'] or ()) for s in samples})}
        t0 = time.perf_counter()
        weighted = sbl.plan_static_path(env, sbl.probability_weight(env), deadline=deadline())
        plan_s = round(time.perf_counter() - t0, 3)
        row['opponents']['static_weighted'] = {'path': weighted, 'path_length': len(weighted) if weighted else None, 'plan_seconds': plan_s,
                                               **{b: evaluate_path(weighted, b) for b in ('stop', 'smallest_id')}}
        filt = fe.FastGoalFilter(env)
        t0 = time.perf_counter()
        v, g, n = rx.evaluate(env, sbl.greedy_chooser(env, filt), deadline=deadline())
        row['opponents']['greedy'] = {'return': v, 'goal_probability': g, 'expected_actions': n,
                                      'evaluation_seconds': round(time.perf_counter() - t0, 3)}
        # invariants
        problems = []
        every = [('static_hop_id_order', row['opponents']['static_hop_id_order']), ('static_weighted', row['opponents']['static_weighted'])]
        every += [(f'static_hop_tie_{s["k"]}', s) for s in samples]
        for name, o in every:
            if o['smallest_id']['return'] > dp_full + tol:
                problems.append({'kind': 'above_dp_full', 'opponent': name, 'rule': 'smallest_id', 'return': o['smallest_id']['return']})
        g_ = row['opponents']['greedy']
        if g_['return'] > dp_filtered + tol or g_['return'] > dp_full + tol:
            problems.append({'kind': 'greedy_above_dp', 'return': g_['return']})
        for name, o in every:
            if abs((100.0 * o['smallest_id']['goal_probability'] - o['smallest_id']['expected_actions']) - o['smallest_id']['return']) > 1e-8:
                problems.append({'kind': 'identity', 'opponent': name})
        if abs((100.0 * g_['goal_probability'] - g_['expected_actions']) - g_['return']) > 1e-8:
            problems.append({'kind': 'identity', 'opponent': 'greedy'})
        if hop is None or weighted is None:
            problems.append({'kind': 'no_path'})
        row['problems'], row['seconds'] = problems, round(time.perf_counter() - started, 1)
    from r3_build_graph import peak_memory_mib
    row['peak_working_set_mib'] = peak_memory_mib()
    with open(Path(out) / 'results.jsonl', 'a', encoding='utf-8') as handle:
        handle.write(json.dumps(row) + '\n')
    print(json.dumps({'entry': tag(entry), 'problems': problems, 'seconds': row['seconds']}), flush=True)


def run_child(args, kill_after, log):
    import psutil
    started = time.perf_counter()
    child = subprocess.Popen([sys.executable, __file__, '--worker', *args], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    proc = psutil.Process(child.pid)
    max_rss, killed = 0, False
    while child.poll() is None:
        try:
            max_rss = max(max_rss, proc.memory_info().rss)
        except psutil.Error:
            pass
        if time.perf_counter() - started > kill_after:
            child.kill()
            killed = True
            break
        time.sleep(0.5)
    output = child.communicate()[0] if not killed else ''
    child.wait()
    row = {'time': time.strftime('%Y-%m-%dT%H:%M:%S'), 'args': args[1:2], 'exit_code': child.returncode, 'killed_by_parent': killed,
           'kill_after_seconds': kill_after, 'wall_seconds': round(time.perf_counter() - started, 1),
           'max_rss_mib_sampled': round(max_rss / 1048576, 1), 'output_tail': (output or '').splitlines()[-12:]}
    with open(log, 'a', encoding='utf-8') as handle:
        handle.write(json.dumps(row) + '\n')
    print(json.dumps({k: v for k, v in row.items() if k != 'output_tail'}), flush=True)
    return row


def orphans():
    import psutil
    me = psutil.Process().pid
    return [p.pid for p in psutil.process_iter(['pid', 'cmdline'])
            if p.pid != me and 'benchmark_static_opponents.py' in ' '.join(p.info.get('cmdline') or []) and '--worker' in (p.info.get('cmdline') or [])]


def check_plan(plan_path, out):
    plan = yaml.safe_load(open(plan_path, encoding='utf-8'))
    for path, digest in plan['locked'].items():
        if sha256(ROOT / path) != digest:
            raise SystemExit(f'changed since the plan was locked: {path}')
    from r3_tuning import check_inputs
    r3 = yaml.safe_load(open(ROOT / plan['r3_plan'], encoding='utf-8'))
    check_inputs(r3)
    entries = r3['split']['tuning_entries']
    if sorted(tag(e) for e in entries) != sorted(str(x) for g in plan['groups']['members'].values() for x in g):
        raise SystemExit('tuning entries differ from the registered groups')
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    manifest, digest = out / 'run_manifest.json', sha256(plan_path)
    if manifest.exists():
        if json.loads(manifest.read_text(encoding='utf-8'))['plan_sha256'] != digest:
            raise SystemExit('this out dir belongs to another plan: refusing to write into it')
    else:
        manifest.write_text(json.dumps({'plan': str(plan_path), 'plan_sha256': digest, 'created': time.strftime('%Y-%m-%dT%H:%M:%S')}, indent=1),
                            encoding='utf-8')
    return plan, entries


def run(plan_path, out):
    plan, entries = check_plan(plan_path, out)
    out = Path(out)
    if orphans():
        raise SystemExit('static-opponent workers still alive (possible orphans)')
    for entry in entries:
        if any(r['entry'] == entry for r in read_lines(out / 'results.jsonl')):
            continue
        row = run_child([str(plan_path), entry, str(out)], plan['kill_after_seconds'], out / 'parent.jsonl')
        if row['killed_by_parent'] or row['exit_code'] != 0:
            with open(out / 'results.jsonl', 'a', encoding='utf-8') as handle:
                handle.write(json.dumps({'entry': entry, 'status': 'inconclusive' if row['killed_by_parent'] else 'failed',
                                         'reason': 'killed_by_parent' if row['killed_by_parent'] else f"exit_code_{row['exit_code']}",
                                         'output_tail': row['output_tail']}) + '\n')
            if not row['killed_by_parent']:
                raise SystemExit(f'worker failed for {entry}; investigate before resuming')
            continue
        done = [r for r in read_lines(out / 'results.jsonl') if r['entry'] == entry][-1]
        if done.get('problems'):
            print(json.dumps({'stopped': 'invariant violation: investigate before resuming', 'entry': entry, 'problems': done['problems']}))
            raise SystemExit(3)


if __name__ == '__main__':
    if len(sys.argv) > 1 and sys.argv[1] == '--worker':
        worker(*sys.argv[2:5])
    else:
        parser = argparse.ArgumentParser()
        parser.add_argument('mode', choices=('check', 'run'))
        parser.add_argument('plan')
        parser.add_argument('out')
        a = parser.parse_args()
        if a.mode == 'check':
            plan, entries = check_plan(a.plan, a.out)
            print(json.dumps({'locked_files': len(plan['locked']), 'entries': len(entries), 'tie_samples': plan['tie_samples']}))
        else:
            run(a.plan, a.out)
