"""Verified-choke contract on the 41 registered Goal A V4 tasks (one verification per task, not 615; no training).

Locked inputs only: dataset V2, TASK_PLAN_V4, the current model (digest checked), H = 8, manifest seed 20261104 for the
exact P(goal)/value deltas (reachability is manifest independent). Q-learning occupancy cannot be recomputed because the
registered rows keep only the Q-table SHA; the five registered Q remediation sets (q_seed 101..105) are taken from the
rows and verified as sets. DP / Dijkstra / Topology Greedy occupancy is recomputed and its top-3 must equal the
registered rows' proposals. MyopicGreedyV1 is supplementary (it is not one of the 615 methods).

Each task result is written atomically to <out>/task_results/task_XX.json with its own SHA marker; a rerun resumes and
skips verified files. Usage: python scripts/r3_probes/v4_verified_choke_run.py --out DIR [--tasks 0-40]
"""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import sys
import tempfile
import time

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'src'))

R3 = ROOT / 'outputs/review3'
PLAN = R3 / 'rl_goal_a_v4_completion_v1/codex_patch/TASK_PLAN_V4.json'
PLAN_SHA = 'c6024a4b4a852dab1c13f9786db28aa88a327a3099600f04d7e820b113bf9211'
DATASET = ROOT / 'datasets/ad_final_adsynth_v2.jsonl'
DATASET_SHA = '5859eabef9403d5a201e91fcb2fadd5a06e70e4170daf357fc470aac076898b7'
CONFIG_SHA = 'e499e2b525221b64d4374c99c19793fa8ed195f07aa28b7fefd2667b0496a0af'
MODEL_SHA = '158786681eb81c207be86d6f253c6cc3d3ec76311634f4015c89c3a85ff2f719'
ROWS = R3 / 'rl_goal_a_v4_completion_v1/full_runs_v4/rows'
MANIFEST_SEED = 20261104
Q_SEEDS = (101, 102, 103, 104, 105)


def _sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False).encode('utf8')).hexdigest()


def write_atomic(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    body = json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False)
    for target, text in ((path, body), (path.with_suffix('.sha256.json'), json.dumps({'sha256': _digest(value)}))):
        fd, tmp = tempfile.mkstemp(dir=target.parent, prefix='.' + target.name, suffix='.tmp')
        with os.fdopen(fd, 'w', encoding='utf8', newline='\n') as f:
            f.write(text + '\n')
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, target)


def read_verified(path):
    """The stored result if it and its SHA marker agree, else None (an interrupted write is redone)."""
    path = Path(path)
    try:
        value = json.loads(path.read_text(encoding='utf8'))
        marker = json.loads(path.with_suffix('.sha256.json').read_text(encoding='utf8'))
        return value if marker['sha256'] == _digest(value) else None
    except (OSError, ValueError, KeyError):
        return None


def run_tasks(indices, out_dir, verify_one):
    """Resumable loop: verified task files are skipped; each new result is written atomically."""
    done, ran = [], []
    for index in indices:
        target = Path(out_dir) / 'task_results' / f'task_{index:02d}.json'
        if read_verified(target) is not None:
            done.append(index)
            continue
        write_atomic(target, verify_one(index))
        ran.append(index)
    return {'skipped_verified': done, 'ran': ran}


def _finite(value):
    if isinstance(value, float):
        return math.isfinite(value)
    if isinstance(value, dict):
        return all(_finite(v) for v in value.values())
    if isinstance(value, list):
        return all(_finite(v) for v in value)
    return True


def task_gates(payload, row_dp_return):
    from rladpath.api import goal_a_v4_verified_choke as vc
    from rladpath.env.goal_a_v3.model import STOP_ACTION_ID
    edges = payload.get('edges', [])
    keys = [r['edgeKey'] for r in edges]
    witnesses_ok = all(r.get('witnessReplay') is True for r in edges if r.get('reachableAfter'))
    sets_ok = all(s.get('bypassWitnessReplay') is True for s in payload.get('remediationSets', []) if s.get('setReachableAfter'))
    from rladpath.api.goal_a_v4_verified_choke import FULL_MODEL_PROVEN
    reported = payload['verifiedStructuralChokes'] + payload['verifiedMinimalCutSets']
    text = json.dumps(payload)
    return {'reported_results_full_model_proven': all(r.get('verificationLevel') == FULL_MODEL_PROVEN for r in reported),
            'no_state_limit_or_unrun_probe': 'STATE_LIMIT_NOT_CHECKED' not in text and 'NOT_RUN_FOR_REACHABILITY_PROBE' not in text,
            'verified_chokes_unreachable_after': all(r['reachableAfter'] is False for r in payload['verifiedStructuralChokes']),
            'witness_after_replayed': witnesses_ok and sets_ok,
            'no_stop_as_edge': all(r['actionId'] != STOP_ACTION_ID for r in edges),
            'no_memberof_as_action': all(r['actionType'] not in ('MEMBER_OF', 'MemberOf') and r['isAction'] for r in edges),
            'finite_numbers': _finite(payload),
            'no_duplicate_edge_identity': len(keys) == len(set(keys)),
            'baseline_dp_equals_registered_row': abs(payload['baseline']['value'] - row_dp_return) <= 1e-9,
            'classification_values_known': all(r['classification'] in vc.CLASSIFICATIONS for r in edges)}


def fixed_point_sample_check(ctx, blocked, limit=5000):
    """Empirical check of the full-model proof on the real ADSynth graph: enumerate reachable states within H = 8 on the
    unsliced full model (same profile, same blocked set) up to `limit` states and confirm that each lies inside the
    monotone fixed point and that none satisfies Goal A."""
    from dataclasses import replace
    from rladpath.api import goal_a_v4_verified_choke as vc
    base = ctx.full_base(blocked)
    reached, _, top = vc.monotone_closure(base)
    start = replace(base.initial_state(), remaining_steps=8)
    seen, frontier, complete = {start.key()}, [start], True
    for _ in range(9):
        nxt = []
        for state in frontier:
            if base.is_goal(state):
                return {'covered': False, 'goal_state_found': True, 'states': len(seen)}
            if any(not v <= getattr(top, f) for f, v in vc._fields(state).items()):
                return {'covered': False, 'goal_state_found': False, 'states': len(seen)}
            if state.remaining_steps <= 0:
                continue
            for a in base.get_available_actions(state):
                t = base.successor(state, a)
                if t.key() not in seen:
                    if len(seen) >= limit:
                        complete = False
                        continue
                    seen.add(t.key())
                    nxt.append(t)
        frontier = nxt
    return {'covered': not reached, 'goal_state_found': False, 'states': len(seen), 'enumeration_complete_within_h8': complete}


def verify_registered_task(index, facts, plan):
    import psutil
    from rladpath.api import goal_a_v4_verified_choke as vc
    from rladpath.env.goal_a_v3 import exact
    task = plan['tasks'][index]
    started = time.perf_counter()
    rows = {q: json.loads((ROWS / f'task_{index}_m{MANIFEST_SEED}_q{q}.json').read_text(encoding='utf8')) for q in Q_SEEDS}
    ctx = vc.build_context(facts, task['entry'], task['target'], dataset_sha256=DATASET_SHA, profile=task['profile'],
                           manifest_seed=MANIFEST_SEED, model_digest=MODEL_SHA, config_sha256=CONFIG_SHA,
                           budget_seconds=1800, per_check_seconds=900)
    if ctx.env is None:
        payload = vc.verify_task(ctx, occupancy={}, remediation_sets={})
        return {'task_index': index, 'profile': task['profile'], 'entry': task['entry'], 'target': task['target'],
                'verification': payload, 'gates': {}, 'runtime_seconds': round(time.perf_counter() - started, 3)}
    dp = exact.solve(ctx.env)
    occupancy = vc.policy_occupancy(ctx.env, vc.deterministic_policies(ctx.env, dp['choose']))
    recomputed = vc.top_k_sets(ctx.env, occupancy)
    registered = rows[Q_SEEDS[0]]['remediation']
    consistency = {m: recomputed[m] == registered[r]['removed'] for m, r in (('dp', 'dp'), ('dijkstra', 'dijkstra'), ('topology_greedy', 'greedy'))}
    if rows[Q_SEEDS[0]]['manifest_sha256'] != ctx.task['manifest']['sha256']:
        raise RuntimeError('task manifest differs from the registered row')
    sets = {'dp': recomputed['dp'], 'dijkstra': recomputed['dijkstra'], 'topology_greedy': recomputed['topology_greedy'],
            'greedy': recomputed['greedy']}
    for q in Q_SEEDS:
        sets[f'q_seed_{q}'] = list(rows[q]['remediation']['q']['removed'])
    payload = vc.verify_task(ctx, occupancy=occupancy, remediation_sets=sets)
    payload['policyHotspotsByMethod']['q'] = []
    payload['qOccupancyNote'] = ('Q-learning occupancy is not recomputed: the registered rows keep only the Q-table SHA. '
                                 'The five registered Q remediation sets (q_seed 101..105, manifest 20261104) are verified as sets.')
    samples = []
    for r in payload['verifiedStructuralChokes']:
        samples.append({'blocked': [r['actionId']], **fixed_point_sample_check(ctx, {r['actionId']})})
    for c in payload['verifiedMinimalCutSets'][:10]:
        samples.append({'blocked': c['edgeIds'], **fixed_point_sample_check(ctx, set(c['edgeIds']))})
    proc = psutil.Process()
    mem = proc.memory_info()
    return {'task_index': index, 'profile': task['profile'], 'entry': task['entry'], 'target': task['target'],
            'manifest_seed': MANIFEST_SEED, 'verification': payload,
            'registered_proposal_consistency': consistency,
            'gates': {**task_gates(payload, rows[Q_SEEDS[0]]['metrics']['dp']['return']),
                      'fixed_point_covers_sampled_full_model_states': all(x['covered'] and not x['goal_state_found'] for x in samples)},
            'fixed_point_samples': samples,
            'runtime_seconds': round(time.perf_counter() - started, 3),
            'rss_bytes': mem.rss, 'peak_working_set_bytes': getattr(mem, 'peak_wset', None)}


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument('--out', required=True)
    p.add_argument('--tasks', default='0-40')
    args = p.parse_args(argv)
    from rladpath.env.goal_a_v4.analysis import model_source_digest
    from rladpath.env.goal_a_v4.facts import facts_from_adsynth
    if _sha(PLAN) != PLAN_SHA or _sha(DATASET) != DATASET_SHA or model_source_digest() != MODEL_SHA:
        raise SystemExit('locked input digest mismatch')
    lo, hi = (int(x) for x in args.tasks.split('-'))
    plan = json.loads(PLAN.read_text(encoding='utf8'))
    facts, _ = facts_from_adsynth(DATASET)
    summary = run_tasks(range(lo, hi + 1), args.out, lambda i: verify_registered_task(i, facts, plan))
    print(json.dumps(summary))


if __name__ == '__main__':
    main()
