"""Reward-weight sensitivity check for Goal A V4 (supplementary; NOT part of the registered 615 runs).

usage:
  python scripts/r3_probes/v4_reward_sensitivity.py plan       # write PLAN.json (+ .sha256); refuses to change an existing plan
  python scripts/r3_probes/v4_reward_sensitivity.py gate       # reward-hook gate (base path identical, patched rewards, undo)
  python scripts/r3_probes/v4_reward_sensitivity.py run        # sequential runner, 1 worker, resumable, one runner at a time
  python scripts/r3_probes/v4_reward_sensitivity.py finalize   # CSVs + MANIFEST.json from complete runs only

Question: do the per-profile comparisons keep their sign when the reward weights change?
Regimes (one weight changed at a time; everything else as registered):
  base   = step -1, goal +100, detection -50 (Rigaki et al. 2024), taken from the registered 615 rows, not re-run;
  det25  = detection -25;  det100 = detection -100;  step5 = step -5.
Identities: the 15 runs of the learning-repro sample (first task of each profile x 3 manifests x Q seed 101).

How the weights are changed without editing locked code (job process only):
  reward_grounded_v2.transition_reward reads PROFILE at call time (used by the environment, hence by training, the exact
  DP and the policy evaluator); grounded_exact_eval_v2 reads the module attributes R_STEP / R_GOAL_STEP / R_DETECTED at
  call time. The job sets PROFILE['step'/'goal'/'detection'] for its regime and recomputes the three R_* attributes from
  the patched transition_reward. pf/pd, horizon, seeds, C5 config, episodes, evaluator and comparators are untouched.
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

OUT = ROOT / 'outputs/review3/v4_full_rerun_20261114/reward'  # re-run 2026-11-14; original evidence only read
RUNS = OUT / 'runs'
LR_PLAN = ROOT / 'outputs/review3/rl_goal_a_v4_learning_repro_v1/PLAN.json'
BASE_WEIGHTS = {'step': -1.0, 'goal': 100.0, 'detection': -50.0}  # registered rows
REGIMES = {'det25': {'detection': -25.0}, 'det100': {'detection': -100.0}, 'step5': {'step': -5.0}}
TOL = 1e-9
SOURCES = lr.SOURCES + ('scripts/r3_probes/v4_reward_sensitivity.py', 'src/rladpath/env/reward_grounded_v2.py',
                       'src/rladpath/env/grounded_transition_v2.py', 'src/rladpath/env/grounded_exact_eval_v2.py',
                       'src/rladpath/env/goal_a_v3/model.py', 'src/rladpath/env/goal_a_v3/exact.py')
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
        'schema': 'goal-a-v4-reward-sensitivity-plan-v1', 'created_utc': now(),
        'status_statement': 'Supplementary sensitivity check planned after the 615 registered results existed; not a '
                            'pre-registration of the 615; its runs are not added to the 615.',
        'label': 'reward-weight sensitivity — supplementary, not part of the 615 registered runs',
        'question': 'Do per-profile comparisons keep their sign when the reward weights change (one at a time)?',
        'regimes': {'base': {**BASE_WEIGHTS, 'source': 'registered 615 rows (not re-run); Rigaki et al. ICAART 2024'},
                    **{k: {**BASE_WEIGHTS, **v, 'source': 'new runs'} for k, v in REGIMES.items()}},
        'regime_mechanism': 'reward_grounded_v2.PROFILE weights patched in the job process; R_STEP/R_GOAL_STEP/R_DETECTED recomputed; pf/pd unchanged',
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
            'scale_note': 'returns are in each regime own reward units: signs and Q/DP are compared across regimes, raw values are not',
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


# ---------------------------------------------------------------- reward hook (job process only)
def install_regime(weights):
    from rladpath.env import reward_grounded_v2 as rw
    original = (dict(rw.PROFILE), rw.R_STEP, rw.R_GOAL_STEP, rw.R_DETECTED)
    rw.PROFILE.update(weights)
    rw.R_STEP = rw.transition_reward(True)['total']
    rw.R_GOAL_STEP = rw.transition_reward(True, reached_goal=True)['total']
    rw.R_DETECTED = rw.transition_reward(True, detected=True)['total']

    def undo():
        rw.PROFILE.clear()
        rw.PROFILE.update(original[0])
        rw.R_STEP, rw.R_GOAL_STEP, rw.R_DETECTED = original[1:]
    return undo


def reward_summary():
    from rladpath.env import reward_grounded_v2 as rw
    return {'step': rw.PROFILE['step'], 'goal': rw.PROFILE['goal'], 'detection': rw.PROFILE['detection'],
            'R_STEP': rw.R_STEP, 'R_GOAL_STEP': rw.R_GOAL_STEP, 'R_DETECTED': rw.R_DETECTED}


# ---------------------------------------------------------------- job
def cmd_job(regime, run_id):
    plan, plan_sha = plan_checked()
    run = next(r for r in plan['runs'] if r['run_id'] == run_id)
    weights = REGIMES[regime]
    staging = RUNS / regime / f'.staging_{run_id}_{os.getpid()}'
    task, hp, facts = lr.load_inputs(plan, run)
    undo = install_regime(weights)
    t0 = time.perf_counter()
    try:
        summary = reward_summary()
        result = lr.research_result(facts, task, hp, run, plan['training']['episodes'], plan)
    finally:
        undo()
    if any(summary[k] != v for k, v in weights.items()):
        raise SystemExit('regime not applied')
    staging.mkdir(parents=True)
    write_json(staging / 'result.json', result)
    write_json(staging / 'reward_summary.json', {'regime': regime, **summary})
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
               q_minus_greedy=m['q']['return'] - m['greedy']['return'], dp_minus_q=m['dp']['return'] - m['q']['return'],
               q_over_dp=(m['q']['return'] / m['dp']['return']) if m['dp']['return'] > TOL else None)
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
    write_json(OUT / 'MANIFEST.json', {'schema': 'goal-a-v4-reward-sensitivity-manifest-v1', 'plan_sha256': plan_sha,
                                       'label': plan['label'], 'files': files, 'created_utc': now()})
    print(json.dumps(stability, indent=1), sha(OUT / 'MANIFEST.json'))


# ---------------------------------------------------------------- gate
def cmd_gate():
    """(1) the job path with NO weight change reproduces the registered row exactly; (2) every regime patches PROFILE and
    the three R_* values as declared; (3) undo restores the module state exactly."""
    from rladpath.env import reward_grounded_v2 as rw
    plan, _ = plan_checked()
    run = plan['runs'][0]
    task, hp, facts = lr.load_inputs(plan, run)
    original = (dict(rw.PROFILE), rw.R_STEP, rw.R_GOAL_STEP, rw.R_DETECTED)
    base_result = lr.research_result(facts, task, hp, run, plan['training']['episodes'], plan)
    registered = load_json(ROOT / run['original_row'])
    report = {'run': run['run_id'],
              'base_path_reproduces_registered_row': json.dumps(base_result, sort_keys=True) == json.dumps(registered, sort_keys=True),
              'base_q_sha256': base_result['q_sha256'], 'registered_q_sha256': registered['q_sha256'],
              'base_rewards': reward_summary()}
    ok = True
    for regime, weights in REGIMES.items():
        undo = install_regime(weights)
        try:
            got = reward_summary()
        finally:
            undo()
        w = {**BASE_WEIGHTS, **weights}
        expect = {'R_STEP': w['step'], 'R_GOAL_STEP': w['step'] + w['goal'], 'R_DETECTED': w['step'] + w['detection']}
        report[regime] = {**got, 'expected': expect, 'as_declared': all(abs(got[k] - v) < 1e-12 for k, v in expect.items())}
        ok = ok and report[regime]['as_declared']
    report['undo_restored'] = (dict(rw.PROFILE), rw.R_STEP, rw.R_GOAL_STEP, rw.R_DETECTED) == original
    report['passed'] = report['base_path_reproduces_registered_row'] and report['undo_restored'] and ok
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
