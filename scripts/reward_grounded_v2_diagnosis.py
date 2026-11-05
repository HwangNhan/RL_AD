"""Diagnosis v2 of the grounded-v2 pilot (plan_pilot_v1.yaml, f89febdf...). Read-only on the locked pilot artifacts.

    python scripts/reward_grounded_v2_diagnosis.py compute <manifest_seed> <scratch>   # exact recomputation, one manifest
    python scripts/reward_grounded_v2_diagnosis.py report <scratch>                    # CSVs + numbers for the report

No training, no episode, no tuning. Everything recomputed here is EXACT and deterministic from the locked graph + manifest:
* DP_full with per-action values (checked equal to the pilot's DP value within 1e-9 for every task / manifest);
* DP_stop: same MDP but a policy may also stop at any decision state (value max(0, best)) - a different policy class;
* DP_filtered: the optimum among policies restricted to the goal-aware filter's offer (FastGoalFilter, unchanged);
* forward state distribution of the DP policy and of the Dijkstra static path (reach probabilities, per-step detection).
Q-tables were not stored by the pilot (hashed in memory only), so Q's choices are known only at the initial state
(`first_action` of every run); anything deeper is MISSING_TELEMETRY and is not reconstructed by retraining.
"""
from __future__ import annotations

import csv
import hashlib
import json
import math
import statistics as st
import sys
import time
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
sys.path.insert(0, str(ROOT / 'src'))

import reward_grounded_v2_pilot as pilot  # noqa: E402

PILOT = ROOT / 'outputs/reward_reference_v2_grounded/pilot_v1'
OUT = ROOT / 'outputs/reward_reference_v2_grounded/diagnosis_v2'
TOL = 1e-9
MISSING = 'MISSING_TELEMETRY'


def read_jsonl(path):
    return [json.loads(line) for line in Path(path).read_text(encoding='utf-8').splitlines() if line.strip()]


# ---- exact DP with values -------------------------------------------------------------------------------------------------
class ValueDP:
    """V(state) / Q(state, a) of the grounded MDP. offered=None -> every legal action (DP_full); allow_stop -> V >= 0."""

    def __init__(self, env, offered=None, allow_stop=False):
        from rladpath.env import grounded_exact_eval_v2 as ev
        from rladpath.env import reward_grounded_v2 as rw
        self.env, self.ev, self.rw = env, ev, rw
        self.offered = offered
        self.allow_stop = allow_stop
        self.memo, self.top = {}, {}

    def actions(self, state):
        return self.env.legal_actions(state) if self.offered is None else self.offered(state)

    def q(self, state, action_id):
        env, rw = self.env, self.rw
        total = 0.0
        for p, kind in env.outcome_distribution(state, action_id):
            if p == 0.0:
                continue
            if kind == 'detected':
                total += p * (rw.R_DETECTED + 0.0)
                continue
            nxt = env.next_state(state, action_id, kind)
            goal = kind == 'success' and env.base_env.is_goal(nxt.ad_state)
            total += p * ((rw.R_GOAL_STEP if goal else rw.R_STEP) + (0.0 if goal else self.v(nxt)))
        return total

    def _top_last(self, ad):
        cached = self.top.get(ad)
        if cached is None:
            import heapq
            cached = self.top[ad] = tuple(heapq.nsmallest(self.env.max_steps, (
                (-self.ev.last_step_q(self.env, ad, a), a) for a in self.env.available(ad))))
        return cached

    def best(self, state):
        """(value, action) with smallest-id ties; action None = no action (or STOP when allow_stop and value <= 0)."""
        if state.detected or state.ad_state.remaining_steps <= 0 or self.env.is_goal(state):
            return 0.0, None
        if self.offered is None and state.ad_state.remaining_steps == 1:
            value, action = 0.0, None
            for negative, a in self._top_last(state.ad_state):
                if a not in state.failed_actions:
                    value, action = -negative + 0.0, a
                    break
        else:
            value, action = None, None
            for a in sorted(self.actions(state)):
                qa = self.q(state, a)
                if value is None or qa > value:
                    value, action = qa, a
            if value is None:
                value = 0.0
        if self.allow_stop and value < 0.0:
            return 0.0, 'STOP'
        return value, action

    def v(self, state):
        key = self.env.decision_key(state)
        cached = self.memo.get(key)
        if cached is None:
            cached = self.memo[key] = self.best(state)[0]
        return cached


def forward(env, choose, start=None):
    """Reach distribution of a memoryless policy: list of (state, reach probability, depth) for every decision state."""
    out = []
    layer = {env.decision_key(start or env.initial_state()): (start or env.initial_state(), 1.0)}
    depth = 0
    while layer:
        nxt_layer = {}
        for state, prob in layer.values():
            action = choose(state)
            out.append((state, prob, depth, action))
            if action is None or action == 'STOP' or action not in env.legal_actions(state):
                continue
            for p, kind in env.outcome_distribution(state, action):
                if p == 0.0:
                    continue
                nxt, _, done, _ = env.outcome(state, action, kind)
                if done:
                    continue
                key = env.decision_key(nxt)
                prev = nxt_layer.get(key)
                nxt_layer[key] = (nxt, (prev[1] if prev else 0.0) + prob * p)
        layer = nxt_layer
        depth += 1
    return out


def action_info(env, a):
    if a is None or a == 'STOP':
        return {'id': a}
    p = env.get_action_params(a)
    act = env.actions_dict[a]
    return {'id': a, 'type': act['type'], 'capability': act['capability'], 'ps': p.success_probability,
            'pf': p.failure_probability, 'pd': p.detection_probability}


def filter_edge_set(env, filt):
    """Actions passing the goal-reachability test in some AD state reachable from the start through offered successes."""
    from rladpath.env.grounded_transition_v2 import GroundedState
    from rladpath.env.reward_reference_exact import successor_ad
    seen, frontier, edges = set(), [env.initial_state().ad_state], set()
    while frontier:
        ad = frontier.pop()
        if ad in seen or ad.remaining_steps <= 0 or env.base_env.is_goal(ad):
            continue
        seen.add(ad)
        filt.legal_actions(GroundedState(ad))
        useful = filt._useful.get(ad, frozenset())
        edges |= set(useful)
        frontier += [successor_ad(env.base_env, ad, a) for a in useful]
    return edges, len(seen)


def compute(manifest_seed, scratch):
    from rladpath.env import grounded_transition_v2 as gt2
    from rladpath.env import membership_index
    from rladpath.experiment_v2 import grounded_static_baselines as gsb
    from r3_tuning import horizon_of
    sys.setrecursionlimit(10_000)
    plan, plan_sha = pilot.load_plan()
    runs = [r for r in read_jsonl(PILOT / 'runs.jsonl') if r['manifest_seed'] == manifest_seed]
    bases = {r['entry']: r for r in read_jsonl(PILOT / 'baselines.jsonl') if r['manifest_seed'] == manifest_seed}
    folder = Path(scratch) / 'tasks'
    folder.mkdir(parents=True, exist_ok=True)
    with membership_index.fast_membership():
        r3, graph, sliced = pilot.build_slice()
        sha = plan['manifests'][manifest_seed]['sha256']
        manifest = gt2.load_manifest((ROOT / plan['manifests'][manifest_seed]['path']).read_bytes(), sha)
        for tail in plan['entries']:
            t0 = time.perf_counter()
            entry = pilot.full_entry(tail)
            env = gt2.GroundedEnv(graph, sliced, entry, r3['target'], horizon_of(r3, entry) + 1, manifest, r3['goal_mode'])
            base = bases[tail]
            s0 = env.initial_state()
            full = ValueDP(env)
            v_full, a_full = full.best(s0)
            row = {'manifest_seed': manifest_seed, 'entry': tail, 'dp_value_recomputed': v_full,
                   'dp_value_pilot': base['dp']['value'], 'dp_match': abs(v_full - base['dp']['value']) <= TOL,
                   'dp_start_action': action_info(env, a_full), 'pilot_dp_start_action': base['dp']['start_action']}
            # DP policy forward distribution, per-step detection, filter keeps DP action?
            filt = gsb.goal_filter(env)
            dp_states = forward(env, lambda s: full.best(s)[1])
            det_by_type, det_by_step, dp_edges, filter_misses = defaultdict(float), defaultdict(float), set(), []
            for state, prob, depth, a in dp_states:
                if a is None:
                    continue
                info = action_info(env, a)
                dp_edges.add(a)
                det_by_type[f"{info['type']}/{info['capability']}"] += prob * info['pd']
                det_by_step[depth] += prob * info['pd']
                offered = filt.legal_actions(state)
                if a not in offered:
                    filter_misses.append({'reach': prob, 'depth': depth, 'remaining': state.ad_state.remaining_steps,
                                          'dp_action': info, 'offered': len(offered),
                                          'dp_value': full.v(state), 'best_offered_value': max(full.q(state, b) for b in offered)})
            row['dp_policy'] = {'states': len(dp_states), 'edges': sorted(dp_edges), 'detection_by_type': dict(det_by_type),
                                'detection_by_step': {str(k): v for k, v in det_by_step.items()}, 'filter_misses': filter_misses}
            # Q first actions (pilot artifact) valued under DP continuation
            q_rows = sorted([r for r in runs if r['entry'] == tail], key=lambda r: (r['variant'], r['seed']))
            row['q_first'] = [{'variant': r['variant'], 'seed': r['seed'], 'action': action_info(env, r['first_action']),
                               'q_dp_value': full.q(s0, r['first_action']), 'return': r['return'], 'p_goal': r['p_goal'],
                               'p_detected': r['p_detected'], 'expected_actions': r['expected_actions'],
                               'filter': r.get('filter'), 'telemetry': r.get('telemetry')} for r in q_rows]
            # Dijkstra static path: per-step exact quantities
            path = base['dijkstra_stop']['path'] or []
            reach, steps = 1.0, []
            for i, a in enumerate(path):
                info = action_info(env, a)
                steps.append({'step': i, 'reach': reach, **info, 'detect': reach * info['pd'], 'break': reach * info['pf']})
                reach *= info['ps']
            row['dijkstra'] = {'path': path, 'steps': steps, 'p_break': sum(s['break'] for s in steps),
                               'p_detect': sum(s['detect'] for s in steps), 'p_goal': reach,
                               'first_q_dp_value': full.q(s0, path[0]) if path else None}
            # Dijkstra fallback continuation states: what the fallback does after a break (smallest legal id)
            greedy_first = gsb.greedy_chooser(env, sha)(s0)
            row['greedy_first'] = action_info(env, greedy_first)
            row['greedy_first_q_dp_value'] = full.q(s0, greedy_first)
            row['start'] = {'legal': len(env.legal_actions(s0)), 'offered': len(filt.legal_actions(s0)),
                            'dp_action_offered': a_full in filt.legal_actions(s0),
                            'action_values_top5': sorted(((full.q(s0, a), a) for a in env.legal_actions(s0)), reverse=True)[:5]}
            del full
            stop = ValueDP(env, allow_stop=True)
            row['dp_stop_value'] = stop.v(s0)
            stop_states = forward(env, lambda s: stop.best(s)[1])
            row['dp_stop_p_stop'] = sum(p for s, p, d, a in stop_states if a == 'STOP')
            del stop
            filtered = ValueDP(env, offered=filt.legal_actions)
            row['dp_filtered_value'] = filtered.v(s0)
            del filtered
            edges, ad_states = filter_edge_set(env, gsb.goal_filter(env))
            row['filter_edge_set'] = sorted(edges)
            row['filter_ad_states'] = ad_states
            row['seconds'] = time.perf_counter() - t0
            row['plan_sha256'] = plan_sha
            (folder / f'{manifest_seed}_{tail}.json').write_text(json.dumps(row, default=str), encoding='utf-8')
            print(manifest_seed, tail, round(row['seconds'], 1), 'dp_match', row['dp_match'], flush=True)


# ---- report ---------------------------------------------------------------------------------------------------------------
def decomp(a, b):
    """a - b = 100*dPg - 50*dPd - dE; returns components and the recovery error against the stored returns."""
    g = 100.0 * (a['p_goal'] - b['p_goal'])
    d = -50.0 * (a['p_detected'] - b['p_detected'])
    e = -(a['expected_actions'] - b['expected_actions'])
    total = a['return'] - b['return']
    return {'contribution_goal': g, 'contribution_detection': d, 'contribution_actions': e, 'total': total,
            'recovery_error': total - (g + d + e)}


def mean_metrics(items):
    return {k: st.mean(i[k] for i in items) for k in ('return', 'p_goal', 'p_detected', 'expected_actions')}


def describe(values):
    return {'n': len(values), 'mean': st.mean(values), 'median': st.median(values), 'min': min(values), 'max': max(values)} if values else {'n': 0}


def write_csv(path, rows):
    keys = list(dict.fromkeys(k for r in rows for k in r))
    with open(path, 'w', encoding='utf-8', newline='') as handle:
        w = csv.DictWriter(handle, fieldnames=keys)
        w.writeheader()
        for r in rows:
            w.writerow({k: (f'{v:.10g}' if isinstance(v, float) else v) for k, v in r.items()})


def report(scratch):
    plan, plan_sha = pilot.load_plan()
    groups = {str(g): ts for g, ts in plan['groups'].items()}
    group_of = {t: g for g, ts in groups.items() for t in ts}
    mseeds = plan['manifest_seeds']
    runs = read_jsonl(PILOT / 'runs.jsonl')
    bases = {(r['manifest_seed'], r['entry']): r for r in read_jsonl(PILOT / 'baselines.jsonl')}
    tasks = {(int(p.stem.split('_')[0]), p.stem.split('_')[1]): json.loads(p.read_text(encoding='utf-8'))
             for p in (Path(scratch) / 'tasks').glob('*.json')}
    assert len(tasks) == 45, len(tasks)
    manifests = {m: json.loads((ROOT / plan['manifests'][m]['path']).read_bytes())['edges'] for m in mseeds}
    OUT.mkdir(parents=True, exist_ok=True)
    numbers = {'dp_recomputed_matches_pilot': all(t['dp_match'] for t in tasks.values()),
               'dp_start_action_matches_pilot': all(t['dp_start_action']['id'] == t['pilot_dp_start_action'] for t in tasks.values())}

    # ---- A. decomposition (task / group / manifest / overall) -----------------------------------------------------------
    cell = {}
    for (m, t), info in tasks.items():
        b = bases[(m, t)]
        q = mean_metrics([r for r in runs if r['variant'] == 'q_goal_aware_filtered' and r['manifest_seed'] == m and r['entry'] == t])
        cell[(m, t)] = {'Q': q, 'DP': {k: b['dp'][k] for k in q}, 'STOP': {k: b['dijkstra_stop'][k] for k in q},
                        'FALLBACK': {k: b['dijkstra_fallback'][k] for k in q}, 'GREEDY': {k: b['greedy'][k] for k in q}}
    pairs = [('Q', 'STOP'), ('DP', 'STOP'), ('DP', 'FALLBACK'), ('DP', 'Q'), ('Q', 'GREEDY')]

    def avg(cells):
        return {p: {k: st.mean(c[p][k] for c in cells) for k in cells[0][p]} for p in cells[0]}

    levels = []
    for (m, t), c in sorted(cell.items()):
        levels.append(('task', str(m), group_of[t], t, c))
    for m in mseeds:
        for g, ts in groups.items():
            levels.append(('group', str(m), g, '*', avg([cell[(m, t)] for t in ts])))
    group_all = {g: avg([avg([cell[(m, t)] for t in ts]) for m in mseeds]) for g, ts in groups.items()}
    for g, c in group_all.items():
        levels.append(('group', 'all', g, '*', c))
    for m in mseeds:
        levels.append(('overall', str(m), '*', '*', avg([avg([cell[(m, t)] for t in ts]) for ts in groups.values()])))
    overall = avg(list(group_all.values()))
    levels.append(('overall', 'all', '*', '*', overall))
    rows = []
    for level, m, g, t, c in levels:
        for a, b in pairs:
            rows.append({'level': level, 'manifest_seed': m, 'group': g, 'entry': t, 'comparison': f'{a}-{b}', **decomp(c[a], c[b])})
    write_csv(OUT / 'decomposition.csv', rows)
    numbers['decomposition_overall'] = {f'{a}-{b}': decomp(overall[a], overall[b]) for a, b in pairs}
    numbers['decomposition_by_manifest'] = {r['manifest_seed']: {} for r in rows if r['level'] == 'overall'}
    for r in rows:
        if r['level'] == 'overall':
            numbers['decomposition_by_manifest'][r['manifest_seed']][r['comparison']] = {k: r[k] for k in r if k.startswith('contribution') or k in ('total', 'recovery_error')}
    numbers['max_recovery_error'] = max(abs(r['recovery_error']) for r in rows)
    swing = {}
    for g, ts in groups.items():
        def gm(m, p):
            return st.mean(cell[(m, t)][p]['return'] for t in ts)
        swing[g] = {'q_minus_stop_05': gm(20261105, 'Q') - gm(20261105, 'STOP'), 'q_minus_stop_06': gm(20261106, 'Q') - gm(20261106, 'STOP'),
                    'q_change_05_to_06': gm(20261106, 'Q') - gm(20261105, 'Q'), 'stop_change_05_to_06': gm(20261106, 'STOP') - gm(20261105, 'STOP'),
                    'dp_change_05_to_06': gm(20261106, 'DP') - gm(20261105, 'DP'),
                    'dp_minus_q': {m: gm(m, 'DP') - gm(m, 'Q') for m in mseeds}, 'dp_minus_stop': {m: gm(m, 'DP') - gm(m, 'STOP') for m in mseeds}}
    numbers['manifest_swing_by_group'] = swing

    # ---- B. manifest comparison -----------------------------------------------------------------------------------------
    sliced_ids = sorted(manifests[mseeds[0]])
    numbers['identity'] = {
        'same_action_ids': all(set(manifests[m]) == set(sliced_ids) for m in mseeds),
        'same_edge_keys': all(manifests[m][a]['edge_key'] == manifests[mseeds[0]][a]['edge_key'] for m in mseeds for a in sliced_ids),
        'unique_edge_keys': all(len({e['edge_key'] for e in manifests[m].values()}) == len(sliced_ids) for m in mseeds),
        'edge_count': len(sliced_ids), 'one_record_per_edge': True}
    types = {}
    from rladpath.env import membership_index
    with membership_index.fast_membership():
        _, _, sliced = pilot.build_slice()
    for a in sliced_ids:
        types[a] = f"{sliced[a]['type']}/{sliced[a]['capability']}"

    def pearson(x, y):
        mx, my = st.mean(x), st.mean(y)
        sx = math.sqrt(sum((v - mx) ** 2 for v in x))
        sy = math.sqrt(sum((v - my) ** 2 for v in y))
        return sum((a - mx) * (b - my) for a, b in zip(x, y)) / (sx * sy)

    rank = list(range(len(sliced_ids)))
    corr = {}
    for m in mseeds:
        pf = [manifests[m][a]['pf'] for a in sliced_ids]
        pd = [manifests[m][a]['pd'] for a in sliced_ids]
        corr[m] = {'pf_vs_action_id_rank': pearson(pf, rank), 'pd_vs_action_id_rank': pearson(pd, rank), 'pf_vs_pd': pearson(pf, pd)}
        by_type = defaultdict(list)
        for a in sliced_ids:
            by_type[types[a]].append(manifests[m][a]['pf'])
        sd_mean = 0.2 / math.sqrt(12)
        corr[m]['max_abs_z_type_mean_pf'] = max(abs(st.mean(v) - 0.1) / (sd_mean / math.sqrt(len(v))) for v in by_type.values())
    corr['pf_between_manifests'] = {f'{a}-{b}': pearson([manifests[a][e]['pf'] for e in sliced_ids], [manifests[b][e]['pf'] for e in sliced_ids])
                                    for a, b in ((20261104, 20261105), (20261104, 20261106), (20261105, 20261106))}
    numbers['rng_checks'] = corr
    filter_edges = {t: set(tasks[(mseeds[0], t)]['filter_edge_set']) for t in plan['entries']}
    numbers['filter_edge_set_same_across_manifests'] = all(set(tasks[(m, t)]['filter_edge_set']) == filter_edges[t] for m in mseeds for t in plan['entries'])
    union_filter = set().union(*filter_edges.values())
    mrows = []

    def add(subset, m, ids, group_by_type=False):
        ids = list(ids)
        for key in ('pf', 'pd', 'ps'):
            d = describe([manifests[m][a][key] for a in ids])
            mrows.append({'subset': subset, 'manifest_seed': m, 'type': '*', 'metric': key, **d})
        if group_by_type:
            by = defaultdict(list)
            for a in ids:
                by[types[a]].append(a)
            for ty, members in sorted(by.items()):
                for key in ('pf', 'pd', 'ps'):
                    mrows.append({'subset': subset, 'manifest_seed': m, 'type': ty, 'metric': key, **describe([manifests[m][a][key] for a in members])})

    for m in mseeds:
        add('all_graph', m, sliced_ids, group_by_type=True)
        add('goal_aware_filter_edges', m, union_filter, group_by_type=True)
        q_first = [qf['action']['id'] for t in plan['entries'] for qf in tasks[(m, t)]['q_first'] if qf['variant'] == 'q_goal_aware_filtered']
        add('q_chosen_first_actions_only', m, q_first)
        add('dp_policy_edges', m, set().union(*[tasks[(m, t)]['dp_policy']['edges'] for t in plan['entries']]))
        add('dijkstra_path_edges', m, set().union(*[tasks[(m, t)]['dijkstra']['path'] for t in plan['entries']]))
    write_csv(OUT / 'manifest_comparison.csv', mrows)
    numbers['filter_edge_set_size'] = {t: len(v) for t, v in filter_edges.items()}
    numbers['filter_edge_union'] = len(union_filter)
    numbers['dp_start_action_changes_across_manifests'] = {t: len({tasks[(m, t)]['dp_start_action']['id'] for m in mseeds}) for t in plan['entries']}
    numbers['dijkstra_path_changes_across_manifests'] = {t: len({tuple(tasks[(m, t)]['dijkstra']['path']) for m in mseeds}) for t in plan['entries']}
    numbers['dp_edges_changes'] = {t: len({tuple(tasks[(m, t)]['dp_policy']['edges']) for m in mseeds}) for t in plan['entries']}

    # ---- C. divergence at the only state with Q telemetry (start, reach 1) ------------------------------------------------
    div, first_stats = [], []
    for (m, t), info in tasks.items():
        b = bases[(m, t)]
        dp_v = info['dp_value_recomputed']
        for qf in info['q_first']:
            if qf['variant'] != 'q_goal_aware_filtered':
                continue
            first_loss = dp_v - qf['q_dp_value']
            later_loss = qf['q_dp_value'] - qf['return']
            first_stats.append({'m': m, 't': t, 'seed': qf['seed'], 'agree_dp': qf['action']['id'] == info['dp_start_action']['id'],
                                'agree_dijkstra': qf['action']['id'] == (info['dijkstra']['path'] or [None])[0],
                                'first_loss': first_loss, 'later_loss': later_loss, 'dp_minus_q': dp_v - qf['return'],
                                'q_minus_stop': qf['return'] - b['dijkstra_stop']['return']})
            div.append({'manifest_seed': m, 'group': group_of[t], 'entry': t, 'seed': qf['seed'], 'state': 'initial', 'reach_probability': 1.0,
                        'remaining_steps': plan['tasks'][t]['horizon'], 'legal_before_filter': info['start']['legal'],
                        'legal_after_filter': info['start']['offered'], 'q_action': qf['action']['id'],
                        'q_action_type': f"{qf['action']['type']}/{qf['action']['capability']}", 'q_ps': qf['action']['ps'],
                        'q_pf': qf['action']['pf'], 'q_pd': qf['action']['pd'], 'dp_action': info['dp_start_action']['id'],
                        'dp_ps': info['dp_start_action']['ps'], 'dp_pf': info['dp_start_action']['pf'], 'dp_pd': info['dp_start_action']['pd'],
                        'dijkstra_action': (info['dijkstra']['path'] or [None])[0],
                        'dijkstra_ps': info['dijkstra']['steps'][0]['ps'] if info['dijkstra']['steps'] else None,
                        'dijkstra_pd': info['dijkstra']['steps'][0]['pd'] if info['dijkstra']['steps'] else None,
                        'q_estimate': MISSING, 'action_trials': MISSING, 'dp_value_state': dp_v, 'dp_value_q_action': qf['q_dp_value'],
                        'dp_value_dijkstra_action': info['dijkstra']['first_q_dp_value'],
                        'loss_at_state_dp_minus_q': first_loss, 'loss_after_state': later_loss, 'q_return': qf['return'],
                        'dijkstra_stop_return': b['dijkstra_stop']['return']})
    div.sort(key=lambda r: -(r['loss_at_state_dp_minus_q']))
    write_csv(OUT / 'divergence_top20.csv', div[:20])
    total_dp_q = sum(s['dp_minus_q'] for s in first_stats)
    numbers['first_decision'] = {
        'runs': len(first_stats), 'agree_dp': sum(s['agree_dp'] for s in first_stats), 'agree_dijkstra': sum(s['agree_dijkstra'] for s in first_stats),
        'share_of_dp_minus_q_at_first_decision': sum(s['first_loss'] for s in first_stats) / total_dp_q,
        'share_after_first_decision': sum(s['later_loss'] for s in first_stats) / total_dp_q,
        'mean_first_loss': st.mean(s['first_loss'] for s in first_stats), 'mean_later_loss': st.mean(s['later_loss'] for s in first_stats),
        'by_manifest': {m: {'agree_dp': sum(s['agree_dp'] for s in first_stats if s['m'] == m),
                            'mean_first_loss': st.mean(s['first_loss'] for s in first_stats if s['m'] == m),
                            'mean_later_loss': st.mean(s['later_loss'] for s in first_stats if s['m'] == m)} for m in mseeds},
        'later_loss_when_first_agrees_dp': describe([s['later_loss'] for s in first_stats if s['agree_dp']]),
        'later_loss_when_first_differs': describe([s['later_loss'] for s in first_stats if not s['agree_dp']])}

    # ---- D. detection: exposure / selection / interaction ---------------------------------------------------------------
    def det_split(a, b):
        pa, pb = a['p_detected'] / a['expected_actions'], b['p_detected'] / b['expected_actions']
        de, dp = a['expected_actions'] - b['expected_actions'], pa - pb
        return {'delta_p_detected': a['p_detected'] - b['p_detected'], 'exposure': de * pb, 'selection': b['expected_actions'] * dp,
                'interaction': de * dp, 'mean_pd_per_action_a': pa, 'mean_pd_per_action_b': pb}
    numbers['detection_split'] = {'Q-STOP overall': det_split(overall['Q'], overall['STOP']),
                                  'Q-FALLBACK overall': det_split(overall['Q'], overall['FALLBACK']),
                                  'DP-STOP overall': det_split(overall['DP'], overall['STOP']),
                                  **{f'Q-STOP {m}': det_split(*[avg([avg([cell[(m, t)] for t in ts]) for ts in groups.values()])[p] for p in ('Q', 'STOP')]) for m in mseeds}}
    by_type_dp, by_step_dp, by_step_dij, first_pd = defaultdict(float), defaultdict(float), defaultdict(float), defaultdict(list)
    for (m, t), info in tasks.items():
        for k, v in info['dp_policy']['detection_by_type'].items():
            by_type_dp[k] += v / len(tasks)
        for k, v in info['dp_policy']['detection_by_step'].items():
            by_step_dp[k] += v / len(tasks)
        for s in info['dijkstra']['steps']:
            by_step_dij[str(s['step'])] += s['detect'] / len(tasks)
        for qf in info['q_first']:
            if qf['variant'] == 'q_goal_aware_filtered':
                first_pd['q'].append(qf['action']['pd'])
                first_pd['q_type_' + qf['action']['type'] + '/' + qf['action']['capability']].append(qf['action']['pd'])
        first_pd['dp'].append(info['dp_start_action']['pd'])
        if info['dijkstra']['steps']:
            first_pd['dijkstra'].append(info['dijkstra']['steps'][0]['pd'])
    numbers['detection_dp_by_type'] = dict(by_type_dp)
    numbers['detection_by_step'] = {'dp': dict(by_step_dp), 'dijkstra_stop': dict(by_step_dij)}
    numbers['first_action_pd'] = {k: describe(v) for k, v in first_pd.items()}

    # ---- E. abort audit -------------------------------------------------------------------------------------------------
    arows = []
    for (m, t), info in sorted(tasks.items()):
        b = bases[(m, t)]
        s, f = b['dijkstra_stop'], b['dijkstra_fallback']
        arows.append({'manifest_seed': m, 'group': group_of[t], 'entry': t, 'path_length': len(info['dijkstra']['path']),
                      'p_abort_path_broken': info['dijkstra']['p_break'], 'p_goal': s['p_goal'],
                      'p_detected_abort': s['p_detected'], 'p_detected_fallback': f['p_detected'],
                      'detection_avoided_by_abort': f['p_detected'] - s['p_detected'],
                      'expected_actions_abort': s['expected_actions'], 'expected_actions_fallback': f['expected_actions'],
                      'actions_avoided_by_abort': f['expected_actions'] - s['expected_actions'],
                      'return_abort': s['return'], 'return_fallback': f['return'], 'abort_minus_fallback': s['return'] - f['return'],
                      'dp_value_no_stop': info['dp_value_recomputed'], 'dp_value_with_stop': info['dp_stop_value'],
                      'dp_with_stop_p_stop': info['dp_stop_p_stop'], 'q_mean_return': cell[(m, t)]['Q']['return'],
                      'q_has_stop_action': False, 'dp_has_stop_action': False})
    write_csv(OUT / 'abort_audit.csv', arows)
    numbers['abort'] = {'p_abort_mean': st.mean(r['p_abort_path_broken'] for r in arows),
                        'actions_avoided_mean': st.mean(r['actions_avoided_by_abort'] for r in arows),
                        'detection_avoided_mean': st.mean(r['detection_avoided_by_abort'] for r in arows),
                        'abort_minus_fallback_mean': st.mean(r['abort_minus_fallback'] for r in arows),
                        'abort_minus_fallback_min': min(r['abort_minus_fallback'] for r in arows),
                        'dp_stop_minus_dp_mean': st.mean(r['dp_value_with_stop'] - r['dp_value_no_stop'] for r in arows),
                        'dp_stop_minus_dp_max': max(r['dp_value_with_stop'] - r['dp_value_no_stop'] for r in arows),
                        'dp_stop_p_stop_mean': st.mean(r['dp_with_stop_p_stop'] for r in arows)}

    # ---- F. filter --------------------------------------------------------------------------------------------------------
    misses = [(m, t, x) for (m, t), info in tasks.items() for x in info['dp_policy']['filter_misses']]
    numbers['filter'] = {
        'dp_optimal_action_removed_count': len(misses),
        'dp_optimal_action_removed_examples': [{'m': m, 't': t, **x} for m, t, x in misses[:10]],
        'dp_full_minus_dp_filtered': describe([info['dp_value_recomputed'] - info['dp_filtered_value'] for info in tasks.values()]),
        'dp_start_action_offered': sum(info['start']['dp_action_offered'] for info in tasks.values()),
        'start_legal_offered': {t: (tasks[(mseeds[0], t)]['start']['legal'], tasks[(mseeds[0], t)]['start']['offered']) for t in plan['entries']},
        'filter_ad_states': {t: tasks[(mseeds[0], t)]['filter_ad_states'] for t in plan['entries']}}

    # ---- G. learning ------------------------------------------------------------------------------------------------------
    prim = [r for r in runs if r['variant'] == 'q_goal_aware_filtered']
    numbers['learning'] = {
        'distinct_states_visited': describe([r['telemetry']['distinct_states_visited'] for r in prim]),
        'filter_distinct_decision_states': describe([r['filter']['distinct_states'] for r in prim]),
        'training_goal_rate': describe([r['telemetry']['successful_episodes'] / 50000 for r in prim]),
        'training_detected_rate': describe([r['telemetry']['sampled_outcomes']['detected'] / r['telemetry']['environment_steps'] for r in prim]),
        'seed_sd_by_manifest': {m: st.mean(st.pstdev([r['return'] for r in prim if r['manifest_seed'] == m and r['entry'] == t]) for t in plan['entries']) for m in mseeds},
        'per_action_visit_counts': MISSING, 'learning_curves': MISSING, 'q_table_values': MISSING,
        'epsilon_min': plan['q_learning']['hyper_parameters']['epsilon_min']}
    (Path(scratch) / 'numbers.json').write_text(json.dumps(numbers, indent=1, default=str), encoding='utf-8')
    print(json.dumps({k: numbers[k] for k in ('dp_recomputed_matches_pilot', 'dp_start_action_matches_pilot', 'max_recovery_error')}))


if __name__ == '__main__':
    if sys.argv[1] == 'compute':
        compute(int(sys.argv[2]), sys.argv[3])
    elif sys.argv[1] == 'report':
        report(sys.argv[2])
    else:
        raise SystemExit('unknown command')
