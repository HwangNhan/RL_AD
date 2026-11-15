"""pf/pd sensitivity check for Goal A V4 (supplementary; NOT part of the registered 615 runs).

usage:
  python scripts/r3_probes/v4_pfpd_sensitivity.py plan       # write PLAN.json (+ .sha256); refuses to change an existing plan
  python scripts/r3_probes/v4_pfpd_sensitivity.py gate       # regime-hook gate (base path identical, scaled draws, undo)
  python scripts/r3_probes/v4_pfpd_sensitivity.py run        # sequential runner, 1 worker, resumable, one runner at a time
  python scripts/r3_probes/v4_pfpd_sensitivity.py finalize   # CSVs + MANIFEST.json from complete runs only

Question: do the per-profile comparisons keep their sign when the simulated failure / detection range changes?
Regimes: base U(0, 0.2) = the registered value (taken from the original 615 rows, not re-run); narrow U(0, 0.1); wide U(0, 0.3).
Identities: the 15 runs of the learning-repro sample (first task of each profile x 3 manifests x Q seed 101).

How the range is changed without editing locked code (job process only):
  grounded_transition_v2.LOW/HIGH are module globals read at call time by build_manifest() and check_edge(); the job sets
  HIGH for its regime and replaces check_edge (in grounded_transition_v2 and the name imported by goal_a_v3.model) with the
  same checks using the regime's range and ps >= 1 - 2*HIGH. The per-edge uniform draw (sha256 of seed + edge identity) is
  unchanged, so for every edge pf_regime = pf_base * HIGH/0.2 and pd likewise: only the magnitude scales, the ranking of
  edges by risk is the same. Training, reward, horizon, seeds, C5 config, evaluator and comparators are untouched.
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import os
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / 'src'))
sys.path.insert(0, str(ROOT / 'scripts/r3_probes'))
import v4_learning_repro as lr  # noqa: E402  (reused read-only: load_inputs, research_result, helpers)

OUT = ROOT / 'outputs/review3/v4_full_rerun_20261114/pfpd'  # re-run 2026-11-14; original evidence only read
RUNS = OUT / 'runs'
LR_PLAN = ROOT / 'outputs/review3/rl_goal_a_v4_learning_repro_v1/PLAN.json'
REGIMES = {'narrow': 0.1, 'wide': 0.3}  # base 0.2 comes from the registered rows
BASE_HIGH = 0.2
TOL = 1e-9
SOURCES = lr.SOURCES + ('scripts/r3_probes/v4_pfpd_sensitivity.py', 'src/rladpath/env/grounded_transition_v2.py',
                       'src/rladpath/env/goal_a_v3/model.py', 'src/rladpath/env/goal_a_v3/adapter.py')
sha, write_json, load_json, now = lr.sha, lr.write_json, lr.load_json, lr.now


# ---------------------------------------------------------------- plan
def build_plan():
    base = load_json(LR_PLAN)
    runs = [{k: r[k] for k in ('run_id', 'profile', 'task_index', 'manifest_seed', 'q_seed', 'entry', 'target',
                               'original_row', 'original_row_sha256', 'original_q_sha256')} for r in base['runs']]
    identity = dict(base['identity'])
    identity['sources_sha256'] = {p: sha(ROOT / p) for p in sorted(set(SOURCES))}
    identity['learning_repro_plan_sha256'] = sha(LR_PLAN)
    return {
        'schema': 'goal-a-v4-pfpd-sensitivity-plan-v1', 'created_utc': now(),
        'status_statement': 'Supplementary sensitivity check planned after the 615 registered results existed; not a '
                            'pre-registration of the 615; its runs are not added to the 615.',
        'label': 'pf/pd sensitivity — supplementary, not part of the 615 registered runs',
        'question': 'Do per-profile comparisons keep their sign when the simulated failure/detection range changes?',
        'regimes': {'base': {'pf': [0.0, BASE_HIGH], 'pd': [0.0, BASE_HIGH], 'source': 'registered 615 rows (not re-run)'},
                    **{k: {'pf': [0.0, h], 'pd': [0.0, h], 'source': 'new runs'} for k, h in REGIMES.items()}},
        'regime_mechanism': 'same per-edge uniform draw; pf and pd scale by HIGH/0.2; ps = 1 - pf - pd; ps >= 1 - 2*HIGH',
        'sample_rule': base['sample_rule'] + ' Same 15 identities as the learning-repro check.',
        'identity': identity,
        'training': base['training'],
        'reading_rule': {
            'unit': 'run (one Q seed); per profile the mean over its 3 manifests',
            'compared': ['Q - best traditional baseline (max of Dijkstra, Greedy per run)', 'Q - Dijkstra', 'Q - Greedy',
                         'DP - Q', 'remediation dP(goal) of each method (top-3 edges, exact DP after removal)'],
            'sign_classes': f'+ if > {TOL}, 0 if |x| <= {TOL}, - otherwise',
            'stable': 'a profile comparison is reported as sign-stable when its sign class is the same in base, narrow and wide',
            'no_tests': 'one task per profile and one Q seed: descriptive only, no p-values',
            'declared_before_running': True},
        'resources': {'workers': 1, 'timeout_seconds': 1800, 'ram_guard_bytes': 3221225472},
        'resume_rule': 'a run is skipped only if runs/<regime>/<id>/RUN_DONE.json lists sha256 of every file and they match, '
                       'with the same plan sha256 and source digests',
        'runs': runs,
    }


def cmd_plan():
    path = OUT / 'PLAN.json'
    plan = build_plan()
    if path.exists():
        old = load_json(path)
        strip = lambda p: {k: v for k, v in p.items() if k != 'created_utc'}
        if strip(old) != strip(plan):
            raise SystemExit('PLAN.json exists and differs; refusing to change a plan')
        print('PLAN.json unchanged', sha(path))
        return
    write_json(path, plan)
    (OUT / 'PLAN.sha256').write_text(sha(path) + '\n', encoding='utf-8')
    print('PLAN.json written', sha(path), len(plan['runs']), 'identities x', len(REGIMES), 'regimes')


def plan_checked():
    path = OUT / 'PLAN.json'
    if sha(path) != (OUT / 'PLAN.sha256').read_text().strip():
        raise SystemExit('PLAN.json sha256 mismatch')
    plan = load_json(path)
    for p, digest in plan['identity']['sources_sha256'].items():
        if sha(ROOT / p) != digest:
            raise SystemExit(f'source changed since PLAN: {p}')
    return plan, sha(path)


# ---------------------------------------------------------------- regime hook (job process only)
def install_regime(high):
    from rladpath.env import grounded_transition_v2 as gt2
    from rladpath.env.goal_a_v3 import model as v3model
    original = (gt2.LOW, gt2.HIGH, gt2.check_edge, v3model.check_edge)
    low = 0.0

    def check_edge(pf, pd, ps):
        if not (low <= pf <= high and low <= pd <= high):
            raise ValueError(f'pf/pd outside [{low}, {high}]: {pf}, {pd}')
        if not 1.0 - 2.0 * high - 1e-12 <= ps <= 1.0:
            raise ValueError(f'ps outside [{1.0 - 2.0 * high}, 1.0]: {ps}')
        if abs(ps + pf + pd - 1.0) > gt2.SUM_TOLERANCE:
            raise ValueError(f'ps + pf + pd != 1: {ps + pf + pd}')

    gt2.LOW, gt2.HIGH, gt2.check_edge, v3model.check_edge = low, high, check_edge, check_edge

    def undo():
        gt2.LOW, gt2.HIGH, gt2.check_edge, v3model.check_edge = original
    return undo


def manifest_summary(result_task_manifest):
    edges = result_task_manifest['edges'].values()
    pf = [e['pf'] for e in edges]
    pd = [e['pd'] for e in edges]
    return {'edges': len(pf), 'pf_min': min(pf), 'pf_max': max(pf), 'pf_mean': statistics.fmean(pf),
            'pd_min': min(pd), 'pd_max': max(pd), 'pd_mean': statistics.fmean(pd),
            'distribution': result_task_manifest.get('distribution')}


def task_manifest(facts, task, run):
    from rladpath.env.goal_a_v4.mdp import build_research_task
    built = build_research_task(facts, task['entry'], task['target'], dataset_sha256=task['dataset_sha256'],
                                profile=task['profile'], manifest_seed=run['manifest_seed'])
    return built['manifest']['manifest']


# ---------------------------------------------------------------- job
def cmd_job(regime, run_id):
    plan, plan_sha = plan_checked()
    run = next(r for r in plan['runs'] if r['run_id'] == run_id)
    high = REGIMES[regime]
    staging = RUNS / regime / f'.staging_{run_id}_{os.getpid()}'
    task, hp, facts = lr.load_inputs(plan, run)
    undo = install_regime(high)
    t0 = time.perf_counter()
    try:
        summary = manifest_summary(task_manifest(facts, task, run))
        result = lr.research_result(facts, task, hp, run, plan['training']['episodes'], plan)
    finally:
        undo()
    if summary['pf_max'] > high + 1e-12 or summary['pd_max'] > high + 1e-12:
        raise SystemExit('regime not applied')
    staging.mkdir(parents=True)
    write_json(staging / 'result.json', result)
    write_json(staging / 'manifest_summary.json', {'regime': regime, 'high': high, **summary})
    write_json(staging / 'job_receipt.json', {'run_id': run_id, 'regime': regime, 'plan_sha256': plan_sha,
                                              'seconds': time.perf_counter() - t0, 'python': sys.version, 'finished_utc': now()})
    files = {p.relative_to(staging).as_posix(): sha(p) for p in sorted(staging.rglob('*')) if p.is_file()}
    write_json(staging / 'RUN_DONE.json', {'run_id': run_id, 'regime': regime, 'plan_sha256': plan_sha, 'files': files,
                                           'sources_sha256': plan['identity']['sources_sha256']})
    os.rename(staging, RUNS / regime / run_id)
    print('job complete', regime, run_id, result['q_sha256'])


def run_valid(plan, plan_sha, regime, run_id):
    folder = RUNS / regime / run_id
    done = folder / 'RUN_DONE.json'
    if not done.is_file():
        return False
    try:
        d = load_json(done)
    except ValueError:
        return False
    if d.get('plan_sha256') != plan_sha or d.get('sources_sha256') != plan['identity']['sources_sha256']:
        return False
    on_disk = {p.relative_to(folder).as_posix() for p in folder.rglob('*') if p.is_file()} - {'RUN_DONE.json'}
    return on_disk == set(d['files']) and all(sha(folder / n) == h for n, h in d['files'].items())


def cmd_run():
    from rladpath.runtime.supervisor import run_supervised
    plan, plan_sha = plan_checked()
    RUNS.mkdir(parents=True, exist_ok=True)
    state_path = OUT / 'RUN_STATE.json'
    with lr.RunnerLock(RUNS / 'runner.lock'):
        for p in RUNS.glob('*/.staging_*'):
            q = OUT / 'quarantine' / f'{p.parent.name}_{p.name}_{int(time.time())}'
            q.parent.mkdir(parents=True, exist_ok=True)
            os.replace(p, q)
        state = load_json(state_path) if state_path.exists() else {'runs': {}}
        for regime in REGIMES:
            for run in plan['runs']:
                key = f'{regime}/{run["run_id"]}'
                if run_valid(plan, plan_sha, regime, run['run_id']):
                    state['runs'].setdefault(key, {})['status'] = 'complete'
                    continue
                if (RUNS / regime / run['run_id']).exists():
                    q = OUT / 'quarantine' / f'{regime}_{run["run_id"]}_invalid_{int(time.time())}'
                    q.parent.mkdir(parents=True, exist_ok=True)
                    os.replace(RUNS / regime / run['run_id'], q)
                attempt = OUT / 'attempts' / f'{regime}_{run["run_id"]}_{time.time_ns()}'
                state['runs'][key] = {'status': 'running', 'started_utc': now()}
                state.update(plan_sha256=plan_sha, updated_utc=now())
                write_json(state_path, state)
                obs = run_supervised([sys.executable, str(Path(__file__).resolve()), '_job', regime, run['run_id']], attempt,
                                     timeout_seconds=plan['resources']['timeout_seconds'],
                                     memory_limit_bytes=plan['resources']['ram_guard_bytes'], heartbeat_interval=5,
                                     extra_env={'PYTHONPATH': str(ROOT / 'src'), 'PYTHONDONTWRITEBYTECODE': '1'})
                ok = obs['termination_source'] == 'completed' and run_valid(plan, plan_sha, regime, run['run_id'])
                state['runs'][key] = {'status': 'complete' if ok else 'failed', 'termination_source': obs['termination_source'],
                                      'exit_code': obs['exit_code'], 'elapsed_seconds': obs['elapsed_seconds'],
                                      'attempt': str(attempt.relative_to(OUT)), 'ended_utc': now()}
                write_json(state_path, state)
                print(key, state['runs'][key]['status'], round(obs['elapsed_seconds'], 1), flush=True)
                if not ok:
                    state['stopped'] = {'run': key, 'utc': now()}
                    write_json(state_path, state)
                    raise SystemExit(f'stopped at {key}')
        done = sum(run_valid(plan, plan_sha, g, r['run_id']) for g in REGIMES for r in plan['runs'])
        state.update(complete=done, total=len(REGIMES) * len(plan['runs']), updated_utc=now())
        write_json(state_path, state)
        print('complete', done, '/', len(REGIMES) * len(plan['runs']))


# ---------------------------------------------------------------- finalize
def sign(x):
    return '+' if x > TOL else '-' if x < -TOL else '0'


def run_row(regime, run, result):
    m = result['metrics']
    best = max(m['dijkstra']['return'], m['greedy']['return'])
    row = {'regime': regime, 'run_id': run['run_id'], 'profile': run['profile'], 'task_index': run['task_index'],
           'manifest_seed': run['manifest_seed'], 'q_seed': run['q_seed'], 'q_sha256': result['q_sha256']}
    for k in ('q', 'dp', 'dijkstra', 'greedy'):
        row[f'{k}_return'] = m[k]['return']
        row[f'{k}_p_goal'] = m[k]['p_goal']
        row[f'{k}_p_detected'] = m[k]['p_detected']
    row.update(q_minus_best=m['q']['return'] - best, q_minus_dijkstra=m['q']['return'] - m['dijkstra']['return'],
               q_minus_greedy=m['q']['return'] - m['greedy']['return'], dp_minus_q=m['dp']['return'] - m['q']['return'])
    for k in ('q', 'dp', 'dijkstra', 'greedy'):
        row[f'remediation_dP_goal_{k}'] = result['remediation'][k]['delta_P_goal']
    return row


def cmd_finalize():
    plan, plan_sha = plan_checked()
    bad = [f'{g}/{r["run_id"]}' for g in REGIMES for r in plan['runs'] if not run_valid(plan, plan_sha, g, r['run_id'])]
    if bad:
        raise SystemExit(f'incomplete or invalid runs: {bad}')
    rows = []
    for run in plan['runs']:
        if sha(ROOT / run['original_row']) != run['original_row_sha256']:
            raise SystemExit(f'original row changed: {run["original_row"]}')
        rows.append(run_row('base', run, load_json(ROOT / run['original_row'])))
    for regime in REGIMES:
        for run in plan['runs']:
            rows.append(run_row(regime, run, load_json(RUNS / regime / run['run_id'] / 'result.json')))
    keys = ['q_return', 'dijkstra_return', 'greedy_return', 'dp_return', 'q_p_goal', 'dijkstra_p_goal', 'q_p_detected',
            'dijkstra_p_detected', 'q_minus_best', 'q_minus_dijkstra', 'q_minus_greedy', 'dp_minus_q',
            'remediation_dP_goal_q', 'remediation_dP_goal_dijkstra', 'remediation_dP_goal_greedy', 'remediation_dP_goal_dp']
    prof = []
    for p in ('ACL_PROFILE', 'KERBEROS_PROFILE', 'GPO_PROFILE', 'MIXED_PROFILE', 'FULL_PROFILE'):
        for regime in ('base', *REGIMES):
            sel = [r for r in rows if r['profile'] == p and r['regime'] == regime]
            rec = {'profile': p, 'regime': regime, 'runs': len(sel)}
            rec.update({k: statistics.fmean(r[k] for r in sel) for k in keys})
            for k in ('q_minus_best', 'q_minus_dijkstra', 'q_minus_greedy'):
                rec[f'{k}_sign'] = sign(rec[k])
            prof.append(rec)
    stability = []
    for p in ('ACL_PROFILE', 'KERBEROS_PROFILE', 'GPO_PROFILE', 'MIXED_PROFILE', 'FULL_PROFILE'):
        recs = {r['regime']: r for r in prof if r['profile'] == p}
        entry = {'profile': p}
        for k in ('q_minus_best', 'q_minus_dijkstra', 'q_minus_greedy'):
            signs = [recs[g][f'{k}_sign'] for g in ('base', *REGIMES)]
            entry[f'{k}_signs'] = '/'.join(signs)
            entry[f'{k}_stable'] = len(set(signs)) == 1
        stability.append(entry)
    for name, data in (('sensitivity_runs.csv', rows), ('sensitivity_by_profile.csv', prof), ('sign_stability.csv', stability)):
        buf = io.StringIO()
        w = csv.DictWriter(buf, fieldnames=list(data[0].keys()), lineterminator='\n')
        w.writeheader()
        w.writerows(data)
        (OUT / name).write_text(buf.getvalue(), encoding='utf-8')
    files = {p.relative_to(OUT).as_posix(): sha(p) for p in sorted(OUT.rglob('*')) if p.is_file() and (
        p.relative_to(OUT).as_posix().startswith('runs/') and 'runner.lock' not in p.name
        or p.name in ('PLAN.json', 'PLAN.sha256', 'GATE_REPORT.json', 'sensitivity_runs.csv', 'sensitivity_by_profile.csv',
                      'sign_stability.csv'))}
    write_json(OUT / 'MANIFEST.json', {'schema': 'goal-a-v4-pfpd-sensitivity-manifest-v1', 'plan_sha256': plan_sha,
                                       'label': plan['label'], 'files': files, 'created_utc': now()})
    print(json.dumps(stability, indent=1), sha(OUT / 'MANIFEST.json'))


# ---------------------------------------------------------------- gate
def cmd_gate():
    """(1) the new job path with NO regime change reproduces the registered row exactly; (2) narrow/wide manifests are the
    base draws scaled by HIGH/0.2 and respect their range; (3) undo restores the module state."""
    from rladpath.env import grounded_transition_v2 as gt2
    from rladpath.env.goal_a_v3 import model as v3model
    plan, _ = plan_checked()
    run = plan['runs'][0]
    task, hp, facts = lr.load_inputs(plan, run)
    original = (gt2.LOW, gt2.HIGH, gt2.check_edge, v3model.check_edge)
    base_result = lr.research_result(facts, task, hp, run, plan['training']['episodes'], plan)
    registered = load_json(ROOT / run['original_row'])
    base_m = task_manifest(facts, task, run)
    report = {'run': run['run_id'],
              'base_path_reproduces_registered_row': json.dumps(base_result, sort_keys=True) == json.dumps(registered, sort_keys=True),
              'base_q_sha256': base_result['q_sha256'], 'registered_q_sha256': registered['q_sha256']}
    for regime, high in REGIMES.items():
        undo = install_regime(high)
        try:
            m = task_manifest(facts, task, run)
        finally:
            undo()
        scale = high / BASE_HIGH
        err = max(max(abs(m['edges'][a]['pf'] - base_m['edges'][a]['pf'] * scale),
                      abs(m['edges'][a]['pd'] - base_m['edges'][a]['pd'] * scale)) for a in base_m['edges'])
        report[regime] = {'max_scale_error': err, **manifest_summary(m),
                          'within_range': manifest_summary(m)['pf_max'] <= high and manifest_summary(m)['pd_max'] <= high}
    report['undo_restored'] = (gt2.LOW, gt2.HIGH, gt2.check_edge, v3model.check_edge) == original
    report['passed'] = (report['base_path_reproduces_registered_row'] and report['undo_restored'] and
                        all(report[g]['within_range'] and report[g]['max_scale_error'] < 1e-12 for g in REGIMES))
    write_json(OUT / 'GATE_REPORT.json', report)
    print(json.dumps(report, indent=1, default=str))
    if not report['passed']:
        raise SystemExit(1)


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('command', choices=('plan', 'gate', 'run', 'finalize', '_job'))
    ap.add_argument('args', nargs='*')
    a = ap.parse_args()
    if a.command == '_job':
        cmd_job(*a.args)
    else:
        {'plan': cmd_plan, 'gate': cmd_gate, 'run': cmd_run, 'finalize': cmd_finalize}[a.command]()
