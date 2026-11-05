"""GD9.1 benchmark on SYNTHETIC graphs: shared vs independent traversals, one controlled batch of each analysis subtask, checkpoint growth and a projection.

    python scripts/gd9_1_benchmark.py --out outputs/selector_v3/gd9_1          (driver: one fresh subprocess per size)
    python scripts/gd9_1_benchmark.py --nodes 1000 --json-only                  (one size)

Everything is measured on the machine that ran it, on graphs generated in memory from a local seeded RNG; nothing reads `datasets/`, nothing analyses a
real environment, and nothing here exact-analyses a whole universe. A metric that cannot be measured is null with a note. The projection is arithmetic on the
measured numbers and says what it assumes; it is NOT an ETA and NOT a claim that a full universe can be finished.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
sys.path.insert(0, str(ROOT / 'scripts'))


def timed(fn):
    started = time.perf_counter()
    value = fn()
    return value, round(time.perf_counter() - started, 4)


def dir_bytes(path):
    path = Path(path)
    return sum(f.stat().st_size for f in path.rglob('*') if f.is_file()) if path.exists() else 0


def measure(nodes, workdir):
    import gd9_benchmark as base
    from rladpath.env.attack_path_env import AttackPathEnv
    from rladpath.experiment_v2 import candidate_analysis as ca
    from rladpath.experiment_v2 import lazy_universe as lu
    from rladpath.experiment_v2 import resumable_choke as rc
    from rladpath.experiment_v2 import resumable_routes as rr
    from rladpath.experiment_v2 import resumable_search as rs
    from rladpath.experiment_v2 import shared_search as sh
    from rladpath.experiment_v2 import v22
    from rladpath.experiment_v2.scale_fixture import synthetic_graph

    workdir = Path(workdir)
    out = {'requested_nodes': nodes, 'notes': []}
    out['ram_mib_before'] = base.memory_mib()[0]
    (graph, actions), _ = timed(lambda: synthetic_graph(nodes))
    lazy, out['universe_build_seconds'] = timed(lambda: lu.build_lazy_universe(graph, actions))
    index, out['structural_index_seconds'] = timed(lambda: lazy.structural_index(10))
    finite = sum(1 for i in range(len(lazy)) if index.distances[i] != lu.NO_DISTANCE)
    out.update(node_count=graph.number_of_nodes(), action_count=len(actions), entry_count=lazy.counts['entries_eligible'],
               target_count=lazy.counts['targets_selectable'], pair_count=len(lazy), pairs_with_finite_lower_bound=finite,
               finite_fraction=round(finite / max(1, len(lazy)), 4))
    task = {'dataset_id': 'SYNTHETIC', 'parser_version': 'synthetic', 'action_model_version': 'a3-capabilities-v2'}
    by_source = {}
    for action in actions.values():
        by_source[action['source']] = by_source.get(action['source'], 0) + 1
    entries = sorted((e for e, _ in lazy.entries), key=lambda e: (-by_source.get(e, 0), e))[:5]

    # --- shared vs independent traversals on a sample of entries (the shared traversal is bounded to 3 slices of 5 000 states)
    pairs_by_entry = {}
    for i in range(len(lazy)):
        pair = lazy.pair_at(i)
        if pair['entry'] in entries and pair['goal_mode'] == 'OBJECT_CONTROL':
            pairs_by_entry.setdefault(pair['entry'], []).append(pair)
    shared_rows, slice_cache = [], {}
    for entry in entries:
        members = pairs_by_entry.get(entry, [])
        if not members:
            continue
        directory = workdir / f'shared_{nodes}_{abs(hash(entry)) % 10 ** 6}'
        shutil.rmtree(directory, ignore_errors=True)
        search, build_s = timed(lambda: sh.SharedEntrySearch(graph, actions, entry, members, directory, task=task, slice_cache=slice_cache))
        _, run_s = timed(lambda: [search.run_slice(5000, 60) for _ in range(3) if not search.finished()])
        verdicts = search.verdicts()
        settled = [v for v in verdicts.values() if v['verdict'] is not None]
        sample = members[:25]
        indep_states = indep_s = 0
        for pair in sample:
            env = AttackPathEnv(graph, actions, pair['entry'], pair['target'], pair['horizon'], pair['goal_mode'], action_model_version='a3-capabilities-v2')
            probe_dir = workdir / 'probe'
            shutil.rmtree(probe_dir, ignore_errors=True)
            result, seconds = timed(lambda: rs.ResumableSearch(env, probe_dir, task=task).run_slice(5000, 30))
            indep_states += result['states_in_slice']
            indep_s += seconds
        shared_rows.append({'entry_actions': by_source.get(entry, 0), 'targets_in_group': len(members), 'traversals_independent': len(members),
                            'traversals_shared': 1, 'traversals_avoided': len(members) - 1, 'shared_states_expanded': search.engine.head['cumulative_states'],
                            'shared_finished': search.finished(), 'shared_seconds': round(build_s + run_s, 3), 'pairs_settled_by_shared': len(settled),
                            'settled_unreachable': sum(v['verdict'] == 'unreachable' for v in settled), 'settled_reachable': sum(v['verdict'] == 'reachable' for v in settled),
                            'sample_independent_pairs': len(sample), 'sample_independent_states_expanded': indep_states,
                            'sample_independent_states_per_pair': round(indep_states / max(1, len(sample)), 1),
                            'sample_independent_seconds': round(indep_s, 3)})
    out['shared_vs_independent'] = shared_rows
    out['notes'].append('shared traversal bounded to 3 slices x 5 000 states per entry; independent sample = first 25 pairs of the entry, 5 000-state slice each')

    # --- one controlled batch of each subtask
    pool = [lazy.pair_at(int(index.order[i])) for i in range(0, min(4000, finite), max(1, min(4000, finite) // 40))][:40]
    batch = pool[:20]
    reach_dir = workdir / f'batch_reach_{nodes}'
    shutil.rmtree(reach_dir, ignore_errors=True)
    statuses, reach_s = timed(lambda: [rs.ResumableSearch(AttackPathEnv(graph, actions, p['entry'], p['target'], p['horizon'], p['goal_mode'],
                                                                         action_model_version='a3-capabilities-v2'),
                                                          reach_dir / p['digest'][:12], task=task).run_slice(2000, 20) for p in batch])
    reachable = [p for p, s in zip(batch, statuses) if s['status'] == 'complete_reachable']
    out['batch_reachability'] = {'pairs': len(batch), 'seconds': reach_s, 'states_per_second': round(sum(s['states_in_slice'] for s in statuses) / max(reach_s, 1e-9), 1),
                                 'complete_reachable': len(reachable), 'complete_unreachable': sum(s['status'] == 'complete_unreachable' for s in statuses),
                                 'paused': sum(s['status'] == 'paused_for_next_slice' for s in statuses), 'checkpoint_bytes': dir_bytes(reach_dir)}
    routes_dir = workdir / f'batch_routes_{nodes}'
    shutil.rmtree(routes_dir, ignore_errors=True)
    targets = (reachable or batch)[:10]
    engines = [rr.ResumableRoutes(AttackPathEnv(graph, actions, p['entry'], p['target'], p['horizon'], p['goal_mode'], action_model_version='a3-capabilities-v2'),
                                  routes_dir / p['digest'][:12], task=task) for p in targets]
    route_out, routes_s = timed(lambda: [e.run_slice(3000, 20) for e in engines])
    out['batch_routes'] = {'pairs': len(engines), 'seconds': routes_s, 'complete': sum(o['routes_complete'] for o in route_out),
                           'paused': sum(o['status'] == 'paused_for_next_slice' for o in route_out), 'states': sum(o['states_in_slice'] for o in route_out),
                           'checkpoint_bytes': dir_bytes(routes_dir),
                           'bytes_per_state': round(dir_bytes(routes_dir) / max(1, sum(o['states_in_slice'] for o in route_out)), 1)}
    choke_dir = workdir / f'batch_choke_{nodes}'
    shutil.rmtree(choke_dir, ignore_errors=True)
    done_engines = [(p, e) for p, e, o in zip(targets, engines, route_out) if o['routes_complete'] and o['status'] == 'complete_reachable'][:3]
    choke_results, choke_s = timed(lambda: [rc.ResumableChoke(e.env, choke_dir / p['digest'][:12], base=e._summary('complete_reachable'), task=task).run_slice(3000, 20)
                                            for p, e in done_engines])
    out['batch_choke'] = {'candidates_analysed': len(done_engines), 'seconds': choke_s, 'complete': sum(r['choke_complete'] for r in choke_results),
                          'counterfactuals_total': sum(r['candidates_total'] for r in choke_results), 'counterfactuals_done': sum(r['candidates_done'] for r in choke_results),
                          'checkpoint_bytes': dir_bytes(choke_dir)}
    if not done_engines:
        out['batch_choke']['note'] = 'no pair of the sample had a COMPLETE route enumeration within the slice, so no choke batch could start'
    # --- a small adaptive-gate batch (the synthetic graph's action types must be in the parameter table, else the gate says so)
    cfg = v22.read_config()
    table, p_max = v22.load_table22(v22.ROOT / cfg['data']['action_table'])
    from rladpath.experiment_v2 import resumable_gate as rg
    gate_rows, gate_dir = [], workdir / f'batch_gate_{nodes}'
    shutil.rmtree(gate_dir, ignore_errors=True)
    started = time.perf_counter()
    for p, e in done_engines[:2] or [(t, None) for t in targets[:2]]:
        try:
            gate = rg.ResumableGate(cfg, table, p_max, graph, actions, {'entry': p['entry'], 'target': p['target'], 'horizon': p['horizon'],
                                                                        'goal_mode': p['goal_mode'], 'task_id': 'bench'}, 'SYNTHETIC', gate_dir / p['digest'][:12],
                                    parser_version='synthetic', routes=None if e is None else e._summary('complete_reachable'))
            slices = [gate.run_slice(3000, 15) for _ in range(3)]
            gate_rows.append({'stage_after_3_slices': slices[-1]['stage'], 'pass': slices[-1]['pass'], 'complete': slices[-1].get('gate_complete', False)})
        except Exception as error:  # noqa: BLE001 - reported, not hidden
            gate_rows.append({'error': f'{type(error).__name__}: {error}'[:160]})
    out['batch_gate'] = {'pairs': len(gate_rows), 'seconds': round(time.perf_counter() - started, 3), 'rows': gate_rows, 'checkpoint_bytes': dir_bytes(gate_dir)}
    # --- a CandidateAnalysis end to end for the first reachable pair that finishes quickly (growth + restore per subtask)
    analysis_dir = workdir / f'analysis_{nodes}'
    shutil.rmtree(analysis_dir, ignore_errors=True)
    candidate = (reachable or batch)[0]
    cand, _ = timed(lambda: ca.CandidateAnalysis(graph, actions, candidate, analysis_dir, task=task))
    slices_run, started = 0, time.perf_counter()
    while not cand.summary()['candidate_analysis_complete'] and slices_run < 60 and time.perf_counter() - started < 60:
        cand.run_slice(3000, 10)
        slices_run += 1
    summary = cand.summary()
    restored, restore_s = timed(lambda: ca.CandidateAnalysis(graph, actions, candidate, analysis_dir, task=task))
    out['candidate_analysis_sample'] = {'slices_run': slices_run, 'stage': summary['stage'], 'complete': summary['candidate_analysis_complete'],
                                        'cumulative_states': summary['cumulative_states'], 'checkpoint_bytes': dir_bytes(analysis_dir), 'restore_seconds': restore_s,
                                        'bytes_per_state': round(dir_bytes(analysis_dir) / max(1, summary['cumulative_states']), 1),
                                        'seconds': round(time.perf_counter() - started, 3)}
    ws, peak = base.memory_mib()
    out.update(ram_mib_final=ws, ram_mib_peak=peak, oom=False)
    # --- a projection: arithmetic on the numbers above, with its assumptions in the open
    states_per_pair = [r['sample_independent_states_per_pair'] for r in shared_rows if r['sample_independent_states_per_pair']]
    sps = out['batch_reachability']['states_per_second']
    mean_states = round(sum(states_per_pair) / len(states_per_pair), 1) if states_per_pair else None
    bytes_per_state = out['candidate_analysis_sample']['bytes_per_state']
    out['projection'] = {
        'assumptions': 'every pair with a finite lower bound needs exactly the sample mean of states for REACHABILITY ONLY; routes, gate and choke points are not included; '
                       'pairs without a finite lower bound are NOT assumed unreachable (they are listed as not projected); no shared traversal credit is taken',
        'pairs': len(lazy), 'pairs_with_finite_lower_bound': finite, 'pairs_without_finite_lower_bound_not_projected': len(lazy) - finite,
        'measured_mean_states_per_pair_5000_state_slice': mean_states, 'measured_states_per_second': sps, 'measured_bytes_per_state': bytes_per_state,
        'reachability_states_if_every_finite_pair_took_the_mean': None if mean_states is None else int(finite * mean_states),
        'reachability_seconds_by_that_arithmetic': None if mean_states is None or not sps else round(finite * mean_states / sps),
        'checkpoint_bytes_by_that_arithmetic': None if mean_states is None or not bytes_per_state else int(finite * mean_states * bytes_per_state),
        'caveat': 'the 5 000-state slice truncates the independent samples, so the mean is a LOWER bound for pairs that do not finish inside it; this is not an ETA'}
    return out


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument('--out', default=str(ROOT / 'outputs/selector_v3/gd9_1'))
    parser.add_argument('--nodes', type=int)
    parser.add_argument('--workdir')
    parser.add_argument('--json-only', action='store_true')
    parser.add_argument('--sizes', default='500,1000,1500')
    args = parser.parse_args(argv)
    if args.nodes:
        workdir = Path(args.workdir or tempfile.mkdtemp(prefix='gd91bench_'))
        workdir.mkdir(parents=True, exist_ok=True)
        print(json.dumps(measure(args.nodes, workdir), ensure_ascii=False))
        return 0
    import gd9_benchmark as base
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    report = {'environment': base.environment(), 'sizes': [], 'generated_by': 'scripts/gd9_1_benchmark.py'}
    for size in (int(x) for x in args.sizes.split(',')):
        workdir = Path(tempfile.mkdtemp(prefix=f'gd91bench_{size}_'))
        started = time.perf_counter()
        proc = subprocess.run([sys.executable, str(Path(__file__).resolve()), '--nodes', str(size), '--workdir', str(workdir)], capture_output=True, text=True,
                              env={**os.environ, 'PYTHONPATH': str(ROOT / 'src')})
        shutil.rmtree(workdir, ignore_errors=True)
        if proc.returncode != 0:
            report['sizes'].append({'requested_nodes': size, 'failed': True, 'returncode': proc.returncode, 'stderr_tail': proc.stderr[-900:]})
            continue
        row = json.loads(proc.stdout.strip().splitlines()[-1])
        row['seconds_total'] = round(time.perf_counter() - started, 2)
        report['sizes'].append(row)
    (out / 'benchmark_gd9_1.json').write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding='utf-8')
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
