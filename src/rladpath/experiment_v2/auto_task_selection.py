"""Deterministic, structural auto task selection for the RL_ADPATH_V2_2_UNIFIED workflow.

The selector answers one question: on this graph, which (entry, target, goal_mode, horizon) is worth analysing?
It answers it from structure only --- the locked entry/target semantics, a cheap lower-bound distance used purely
for ordering, exact minimal-path enumeration, and exact counterfactual choke-point ground truth. An adaptive-gate
verdict may be injected by the caller; that verdict is itself exact (DP/occupancy), never a learned outcome.

What this module must never read, by contract:
  * a Q-table or any trained policy,
  * a Q-learning result, expected return, Q/DP ratio or win/tie/loss table,
  * a stored ground-truth test label, holdout split or official benchmark artifact.

Nothing here is a new algorithm: eligibility comes from `evaluation.choke_point_targets`, distances from
`evaluation.adsynth_discovery`, and enumeration/counterfactual from `evaluation.choke_point_ground_truth`.
"""
from __future__ import annotations

from collections import Counter
from inspect import signature
from time import perf_counter

from rladpath.env.attack_path_env import AttackPathEnv
from rladpath.evaluation import choke_point_ground_truth as gt
from rladpath.experiment_v2 import analysis_profiles
from rladpath.experiment_v2 import candidate_classes as classes
from rladpath.experiment_v2.choke_reporting import summarize_candidates
from rladpath.experiment_v2.verified_route import replay_route, verified_route_record
from rladpath.evaluation.adsynth_discovery import (bounded_action_paths, lower_bound_action_distances,
                                                   relevant_action_slice, stable_digest)
from rladpath.evaluation.choke_point_targets import entry_eligibility, target_eligibility

SELECTOR_VERSION = 'auto-task-selection-v3'
ACTION_MODEL_VERSION = 'a3-capabilities-v2'

DEFAULT_BUDGETS = {
    'max_pairs': 12,              # pairs taken all the way through exact verification (Tier B)
    'max_targets': 18,            # eligible targets carried into the structural prescreen (Tier A)
    'max_entries_per_target': 6,  # entries paired with each kept target
    'target_screen_entries': 2,   # nearest entries used to score each eligible target before the 18 are kept
    'max_prescreen_pairs': 120,   # pairs of the kept targets the cheap prescreen scores
    'min_candidates_per_class': 4,  # every target class that has candidates gets at least this many slots
    'prescreen_states_per_pair': 600,
    # A cut-off probe only scores lower; it is an ordering hint, so a tight cap that lets all ~190 eligible
    # targets of a real ADSynth graph be scored within prescreen_seconds is worth more than a precise few.
    'prescreen_seconds_per_pair': 0.15,
    'prescreen_seconds': 90.0,    # Tier A as a whole
    'verification_seconds': 300.0,  # Tier B as a whole
    'max_states_per_pair': 20000,
    'max_seconds_per_pair': 8.0,
    # Only the leading candidate needs the (expensive) counterfactual pass here: the authoritative labelling of
    # the selected task happens again in unified_v22.analyze. Keeping this at 1 leaves budget for surveying.
    'max_labelled_pairs': 1,
    'max_total_seconds': 360.0,   # one hard deadline over both tiers
    'max_distance': 10,
}

# Goal mode and horizon follow the target's security class, never a tuning loop and never a learned outcome.
GOAL_BY_CLASS = {'tier0_group': 'OBJECT_CONTROL', 'high_privilege_group': 'OBJECT_CONTROL',
                 'domain_object': 'REPLICATION_REACHED', 'source_highvalue_object': 'OBJECT_CONTROL'}
HORIZON_BY_CLASS = {'tier0_group': 8, 'high_privilege_group': 8, 'domain_object': 10,
                    'source_highvalue_object': 8}
CLASS_RANK = {'tier0_group': 4, 'domain_object': 3, 'high_privilege_group': 2, 'source_highvalue_object': 1}

# The shortlist is stratified over these groups, not over the finer security classes: the point of the quota is
# that a graph full of Tier-0 groups cannot push the other kinds of objective out of the examined set entirely.
CLASS_GROUP = {'tier0_group': 'tier0_high_privilege', 'high_privilege_group': 'tier0_high_privilege',
               'domain_object': 'domain_replication', 'source_highvalue_object': 'source_highvalue'}
CLASS_GROUP_ORDER = ('tier0_high_privilege', 'domain_replication', 'source_highvalue')

# Fixed structural weights for the Tier A score. They order candidates; they never decide reachability, never
# admit or reject one on their own, and nothing downstream of training can influence them.
WEIGHT_BRANCHING, WEIGHT_MULTIPLICITY, WEIGHT_PROXIMITY, WEIGHT_SLICE = 4, 3, 1, 1

MIN_HORIZON, MAX_HORIZON = 1, 12
ROASTABLE_GOAL, ROASTABLE_HORIZON = 'TGS_ACQUIRED', 8


def _highvalue(data):
    # Only a real boolean True is evidence. Missing and invalid values (the graph records which) are neither True nor False.
    return (data or {}).get('highvalue') is True


def _check_budgets(budgets):
    for key in ('max_pairs', 'max_targets', 'max_entries_per_target', 'max_states_per_pair', 'max_labelled_pairs',
                'max_prescreen_pairs', 'min_candidates_per_class', 'prescreen_states_per_pair',
                'target_screen_entries'):
        if int(budgets[key]) < 1:
            raise ValueError(f'auto-selection budget {key} must be positive')
    for key in ('max_seconds_per_pair', 'max_total_seconds', 'prescreen_seconds', 'verification_seconds',
                'prescreen_seconds_per_pair'):
        if float(budgets[key]) <= 0:
            raise ValueError(f'auto-selection budget {key} must be positive')
    return budgets


def class_group(security_class):
    return CLASS_GROUP.get(security_class, 'source_highvalue')


def goal_and_horizon(graph, actions, target, meta):
    """Pick the objective from the target's identity/metadata, with a roastable-account special case."""
    security_class = meta['target_security_class']
    data = graph.nodes[target]
    roastable = (data.get('type') == 'User' and bool(data.get('hasspn'))
                 and any(a.get('type') == 'KERBEROAST' and a.get('target') == target for a in actions.values()))
    if roastable:
        return ROASTABLE_GOAL, ROASTABLE_HORIZON
    goal = GOAL_BY_CLASS.get(security_class, 'OBJECT_CONTROL')
    horizon = HORIZON_BY_CLASS.get(security_class, 8)
    return goal, max(MIN_HORIZON, min(MAX_HORIZON, horizon))


def eligible_targets(graph, actions, rejected):
    """Every node the locked target gate admits, with its security class. Display names are never consulted.

    Having no inbound action only pushes a target down the order; it never rejects it, so the reachable/unreachable
    verdict always comes from exact enumeration rather than from this cheap structural hint.
    """
    kept = []
    incoming = {a.get('target') for a in actions.values()}
    for node, data in graph.nodes(data=True):
        meta = target_eligibility(node, data, source_highvalue=_highvalue(data))
        if not meta['eligible']:
            rejected[f"target:{meta['target_eligibility_reason']}"] += 1
            continue
        kept.append((node, meta))
    return sorted(kept, key=lambda row: (0 if row[0] in incoming else 1,
                                         -CLASS_RANK.get(row[1]['target_security_class'], 0), row[0]))


def eligible_entries(graph, actions, target, rejected):
    """Low-privilege User/Computer principals that actually have an action to start with."""
    sources = {a.get('actor', a.get('source')) if a.get('type') == 'ADD_MEMBER' else a.get('source')
               for a in actions.values()}
    kept = []
    for node, data in graph.nodes(data=True):
        if data.get('type') not in ('User', 'Computer'):
            continue
        meta = entry_eligibility(graph, node, _highvalue(data), target)
        if not meta['eligible']:
            rejected[f"entry:{meta['entry_reason']}"] += 1
            continue
        if node not in sources:
            rejected['entry:no outgoing action'] += 1
            continue
        kept.append((node, meta))
    return sorted(kept, key=lambda row: row[0])


def stratified_targets(per_target, *, budgets):
    """Keep at most `max_targets` targets, round-robin over the class groups, best target score first in each.

    Taking the globally highest-ranked targets is what caused the defect this replaces: a graph with many Tier-0
    groups filled every slot before a single `source_highvalue_object` was looked at. `per_target` must already
    be ordered best-first within each class group.
    """
    by_group = {}
    for rows in per_target:
        by_group.setdefault(rows[0]['target_class_group'], []).append(rows)
    groups = [by_group[name] for name in CLASS_GROUP_ORDER if by_group.get(name)]
    kept, lap, limit = [], 0, int(budgets['max_targets'])
    while len(kept) < limit and any(lap < len(rows) for rows in groups):
        for rows in groups:
            if lap < len(rows) and len(kept) < limit:
                kept.append(rows[lap])
        lap += 1
    return kept


def _spread_by_distance(entries, reach, target):
    """Entries ordered across lower-bound distance strata: nearest, farthest, next nearest, next farthest, ...

    Nearest-only ordering hides exactly the tasks worth finding: a shared prefix followed by diverging routes
    needs depth, so the closest entries can never show it. Unreachable-by-bound entries come last.
    """
    tie = lambda row: stable_digest({'entry': row[0], 'target': target})  # noqa: E731
    strata = {}
    for row in entries:
        strata.setdefault(reach.get(row[0]), []).append(row)
    for rows in strata.values():
        rows.sort(key=tie)
    distances = sorted(d for d in strata if d is not None)
    order, low, high = [], 0, len(distances) - 1
    while low <= high:
        order.append(distances[low])
        if high != low:
            order.append(distances[high])
        low, high = low + 1, high - 1
    if None in strata:
        order.append(None)
    lists = [strata[d] for d in order]
    out, lap = [], 0
    while any(lap < len(rows) for rows in lists):
        out.extend(rows[lap] for rows in lists if lap < len(rows))
        lap += 1
    return out


def _pair_rows(graph, actions, targets, rejected, *, budgets):
    """Eligible (entry, target) pairs per target, entries ordered by the cheap lower bound only."""
    distances = lower_bound_action_distances(graph, actions, [node for node, _ in targets],
                                            horizon=int(budgets['max_distance']))
    # Entry eligibility depends on the target only through "not the target itself", so it is decided once.
    pool = eligible_entries(graph, actions, None, rejected)
    per_target, pairs_generated = [], 0
    for target, meta in targets:
        goal_mode, horizon = goal_and_horizon(graph, actions, target, meta)
        reach = distances.get(target, {})
        entries = [row for row in pool if row[0] != target]
        pairs_generated += len(entries)
        ordered = _spread_by_distance(entries, reach, target)
        rows = []
        for entry, entry_meta in ordered[:int(budgets['max_entries_per_target'])]:
            rows.append({
                'entry': entry, 'entry_name': graph.nodes[entry].get('name', entry),
                'target': target, 'target_name': graph.nodes[target].get('name', target),
                'goal_mode': goal_mode, 'horizon': horizon,
                'target_security_class': meta['target_security_class'],
                'target_class_group': class_group(meta['target_security_class']),
                'target_eligibility_reason': meta['target_eligibility_reason'],
                'target_sid': meta['target_sid'], 'source_highvalue_property': meta['source_highvalue_property'],
                'entry_security_class': entry_meta['entry_security_class'],
                'entry_reason': entry_meta['entry_reason'],
                'lower_bound_distance': reach.get(entry),
                'digest': stable_digest({'entry': entry, 'target': target, 'goal_mode': goal_mode,
                                         'horizon': horizon}),
            })
        if rows:
            per_target.append(rows)
    return per_target, pairs_generated


def _round_robin(per_target, limit, *, start_lap=0, taken=None, accept=None):
    """One candidate per target per lap, in the order the lists are already in. `accept` filters candidates."""
    picked, lap = [], start_lap
    taken = set() if taken is None else taken  # the caller's set is shared on purpose: `or` would copy an empty one
    while len(picked) < limit and any(lap < len(rows) for rows in per_target):
        for rows in per_target:
            if (lap < len(rows) and len(picked) < limit and rows[lap]['digest'] not in taken
                    and (accept is None or accept(rows[lap]))):
                picked.append(rows[lap])
                taken.add(rows[lap]['digest'])
        lap += 1
    return picked


def prescreen(graph, actions, candidate, *, budgets, slice_cache=None, remaining_seconds=None):
    """Tier A: cheap, label-free topology features for one pair, and the score that orders it.

    Uses nothing but the graph, the action catalogue and a tightly bounded forward search: no edge-removal
    re-enumeration, no choke-point labelling, no DP, no gate. A low score never rejects a candidate on its own --- it
    only decides who gets a slot in the exact verification that follows.
    """
    key = (candidate['target'], candidate['goal_mode'])
    if slice_cache is None:
        slice_cache = {}
    if key not in slice_cache:
        slice_cache[key] = relevant_action_slice(graph, actions, candidate['target'], candidate['goal_mode'])
    sliced = slice_cache[key] or actions
    seconds = float(budgets['prescreen_seconds_per_pair'])
    if remaining_seconds is not None:
        seconds = min(seconds, float(remaining_seconds))
    features = {'dependency_slice_size': len(slice_cache[key]), 'bounded_path_count': 0,
                'shared_branching_actions': 0, 'shortest_path_length': None, 'prescreen_status': 'skipped_deadline',
                '_witness_paths': []}
    if seconds > 0:
        env = AttackPathEnv(graph, sliced, candidate['entry'], candidate['target'], candidate['horizon'],
                            candidate['goal_mode'], action_model_version=ACTION_MODEL_VERSION)
        found = bounded_action_paths(env, max_states=int(budgets['prescreen_states_per_pair']),
                                     max_seconds=seconds, min_paths_required=1, max_paths_to_collect=3)
        paths = [list(path) for path in found['paths']]
        per_path = [set(path) for path in paths]
        features['bounded_path_count'] = len(paths)
        features['_witness_paths'] = paths  # private: replayed later; a bounded path is a witness, not a proof
        features['shortest_path_length'] = min((len(path) for path in paths), default=None)
        features['prescreen_status'] = found['status']
        if len(per_path) >= 2:
            everywhere = set.intersection(*per_path)
            features['shared_branching_actions'] = len(set.union(*per_path) - everywhere)
    distance = candidate.get('lower_bound_distance')
    horizon_cap = int(budgets['max_distance'])
    proximity = horizon_cap - (horizon_cap if distance is None else min(int(distance), horizon_cap))
    features['topology_score'] = (WEIGHT_BRANCHING * min(features['shared_branching_actions'], 4)
                                  + WEIGHT_MULTIPLICITY * min(features['bounded_path_count'], 3)
                                  + WEIGHT_PROXIMITY * proximity
                                  + WEIGHT_SLICE * (1 if features['dependency_slice_size'] else 0))
    return {**candidate, **features}


# Selector v3 diversity: (entry cap, target cap) per round. A fresh entry on a fresh target comes first, then a fresh
# entry, then a second use of an entry (on a fresh target first), and only the last round places no cap, so a graph
# with few entries or targets still fills the shortlist by topology score alone.
SHORTLIST_ROUNDS = ((1, 1), (1, None), (2, 1), (2, None), (None, 1), (None, None))
ENTRY_CAPS = (1, 2, None)


def _diverse_pick(group_lists, scored, limit, quota):
    """Pick up to `limit` candidates: class-group quota first, then the best remaining scores, each in rounds that
    allow 1, then 2, then any number of candidates per entry. Deterministic: every order is by score then digest."""
    taken, picked = set(), []
    per_group = {name: 0 for name, _ in group_lists}
    per_entry, per_target = Counter(), Counter()

    def take(row):
        picked.append(row)
        taken.add(row['digest'])
        per_entry[row['entry']] += 1
        per_target[row['target']] += 1

    def room(caps):
        entry_cap, target_cap = caps
        return lambda row: ((entry_cap is None or per_entry[row['entry']] < entry_cap)
                            and (target_cap is None or per_target[row['target']] < target_cap))

    for cap in SHORTLIST_ROUNDS:  # the quota: one candidate per class group per lap, so a crowded group cannot spend another's minimum
        progressed = True
        while progressed and len(picked) < limit:
            progressed = False
            for name, lists in group_lists:
                if per_group[name] >= quota or len(picked) >= limit:
                    continue
                nxt = _round_robin(lists, 1, taken=taken, accept=room(cap))
                if nxt:
                    take(nxt[0])
                    per_group[name] += 1
                    progressed = True
    leftovers = sorted((row for row in scored if row['digest'] not in taken),
                       key=lambda row: (-row['topology_score'],
                                        CLASS_GROUP_ORDER.index(row['target_class_group']),
                                        -CLASS_RANK.get(row['target_security_class'], 0), row['digest']))
    for cap in SHORTLIST_ROUNDS:  # whatever is left goes to the best remaining scores, still spreading over entries
        for row in leftovers:
            if len(picked) >= limit:
                break
            if row['digest'] not in taken and room(cap)(row):
                take(row)
    return picked


def structural_shortlist(graph, actions, *, budgets=None, clock=perf_counter, deadline=None):
    """Tier A end to end: eligibility, cheap prescreen, then a class-stratified shortlist.

    Returns (shortlisted candidates, every prescreened row with its accept/reject reason, counts).
    """
    budgets = _check_budgets({**DEFAULT_BUDGETS, **(budgets or {})})
    started = clock()
    stop_at = started + float(budgets['prescreen_seconds'])
    if deadline is not None:
        stop_at = min(stop_at, deadline)
    rejected = Counter()
    eligible = eligible_targets(graph, actions, rejected)
    counts = {'eligible_target_count': len(eligible), 'target_count': 0, 'pairs_generated': 0,
              'prescreen_truncated': False, 'prescreen_seconds': 0.0, 'rejected': rejected}
    if not eligible:
        counts['prescreen_seconds'] = round(clock() - started, 3)
        return [], [], counts

    per_target, counts['pairs_generated'] = _pair_rows(graph, actions, eligible, rejected, budgets=budgets)
    slice_cache, done = {}, {}

    def screen(candidate):
        """Prescreen one pair once; a deadline hit is recorded on the row, never silently dropped."""
        if candidate['digest'] in done:
            return done[candidate['digest']]
        remaining = stop_at - clock()
        if remaining <= 0:
            counts['prescreen_truncated'] = True
            row = {**candidate, 'topology_score': 0, 'bounded_path_count': 0, 'shared_branching_actions': 0,
                   'shortest_path_length': None, 'dependency_slice_size': None,
                   'prescreen_status': 'skipped_deadline', 'shortlisted': False,
                   'exclusion_reason': 'prescreen_deadline'}
        else:
            row = prescreen(graph, actions, candidate, budgets=budgets, slice_cache=slice_cache,
                            remaining_seconds=remaining)
        done[candidate['digest']] = row
        return row

    # Step 1, target screen: every eligible target is scored on its nearest entries, in round-robin order over
    # the class groups so a deadline here still leaves every group scored. Which targets reach the exact tier is
    # then a structural choice rather than an accident of node order.
    per_target.sort(key=lambda rows: (CLASS_GROUP_ORDER.index(rows[0]['target_class_group']),
                                      -CLASS_RANK.get(rows[0]['target_security_class'], 0), rows[0]['target']))
    probes = int(budgets['target_screen_entries'])
    for candidate in _round_robin([rows[:probes] for rows in per_target], len(per_target) * probes):
        screen(candidate)
    target_score = {rows[0]['target']: max((done[r['digest']]['topology_score'] for r in rows[:probes]
                                            if r['digest'] in done), default=-1)
                    for rows in per_target}
    per_target.sort(key=lambda rows: (CLASS_GROUP_ORDER.index(rows[0]['target_class_group']),
                                      -target_score[rows[0]['target']],
                                      -CLASS_RANK.get(rows[0]['target_security_class'], 0), rows[0]['target']))
    kept = stratified_targets(per_target, budgets=budgets)
    counts['target_count'] = len(kept)
    kept_targets = {rows[0]['target'] for rows in kept}

    # Step 2, pair prescreen on the kept targets only.
    for candidate in _round_robin(kept, int(budgets['max_prescreen_pairs'])):
        screen(candidate)
    screened = []
    for row in done.values():
        if row['target'] not in kept_targets and not row.get('exclusion_reason'):
            row = {**row, 'shortlisted': False, 'exclusion_reason': 'target_below_class_quota'}
        screened.append(row)

    scored = [row for row in screened if row.get('exclusion_reason') is None]
    by_group = {}
    for row in scored:
        by_group.setdefault(row['target_class_group'], {}).setdefault(row['target'], []).append(row)
    group_lists = []
    for name in CLASS_GROUP_ORDER:
        targets_in_group = by_group.get(name)
        if not targets_in_group:
            continue
        lists = []
        for rows in targets_in_group.values():
            rows.sort(key=lambda row: (-row['topology_score'], row['digest']))
            lists.append(rows)
        lists.sort(key=lambda rows: (-rows[0]['topology_score'],
                                     -CLASS_RANK.get(rows[0]['target_security_class'], 0), rows[0]['target']))
        group_lists.append((name, lists))

    limit = int(budgets['max_pairs'])
    quota = min(int(budgets['min_candidates_per_class']), limit)
    picked = _diverse_pick(group_lists, scored, limit, quota)
    per_group = {name: sum(1 for row in picked if row['target_class_group'] == name) for name, _ in group_lists}

    chosen = {row['digest'] for row in picked}
    for row in screened:
        if row.get('exclusion_reason'):
            continue
        row['shortlisted'] = row['digest'] in chosen
        if not row['shortlisted']:
            row['exclusion_reason'] = 'below_class_quota_and_topology_cut'
    counts['prescreen_seconds'] = round(clock() - started, 3)
    counts['shortlisted_per_class'] = per_group
    per_entry = Counter(row['entry'] for row in picked)
    counts['shortlist_diversity'] = {'entry_caps': list(ENTRY_CAPS), 'distinct_entries': len(per_entry),
                                     'max_per_entry': max(per_entry.values(), default=0),
                                     'distinct_targets': len({row['target'] for row in picked})}
    return picked, screened, counts


def shortlist(graph, actions, *, budgets=None):
    """Backwards-compatible shape: (candidates, rejected-reason counter, counts)."""
    candidates, _, counts = structural_shortlist(graph, actions, budgets=budgets)
    return candidates, counts['rejected'], counts


def _limits(budgets):
    """Never exceed the module-level search limits that every other exact consumer honours."""
    return {'max_states': min(int(budgets['max_states_per_pair']), int(gt.DEFAULT_LIMITS['max_states'])),
            'max_seconds': min(float(budgets['max_seconds_per_pair']), float(gt.DEFAULT_LIMITS['max_seconds']))}


def _effective_limits(budgets, limits):
    """The standard capped limits, or the caller's explicit ones (deep rounds). Explicit limits are never merged with
    or clamped by `gt.DEFAULT_LIMITS`; they carry their own `max_raw_paths` so the module default cannot starve them."""
    if limits is None:
        return _limits(budgets)
    return {'max_states': int(limits['max_states']), 'max_seconds': float(limits['max_seconds']),
            'max_raw_paths': int(limits.get('max_raw_paths', limits['max_states']))}


def _search_limits(limits):
    """What goes to the enumerator: exactly the keys present (standard has no max_raw_paths and keeps the default)."""
    return {k: limits[k] for k in ('max_states', 'max_seconds', 'max_raw_paths') if k in limits}


def _call_gate(gate, candidate, remaining_seconds, enumeration=None, limits=None):
    """Offer the gate the time it has left, when it is willing to accept one.

    The gate's exact enumeration/DP has to be able to run out of budget *inside* the selector's deadline and say
    so, rather than overrun it. A caller that passes a one-argument gate still works unchanged.
    """
    try:
        params = signature(gate).parameters
    except (TypeError, ValueError):
        params = {}
    kwargs = {}
    if 'deadline' in params:
        kwargs['deadline'] = remaining_seconds
    if 'enumeration' in params and enumeration is not None:
        kwargs['enumeration'] = enumeration  # the gate re-checks its identity before reusing it
    if 'limits' in params and limits is not None:
        kwargs['limits'] = limits  # deep rounds only; the standard call is byte-for-byte what it was
    return gate(candidate, **kwargs) or {}


def _shared_branching_states(label):
    """How many dependencies more than one minimal route shares a decision over.

    A purely structural proxy for "this task has a real choice to make": it counts dependency steps that appear
    on some routes but not all of them, which is where a state-dependent policy could differ from a fixed plan.
    """
    paths = label.get('paths') or []
    if len(paths) < 2:
        return 0
    per_path = []
    for path in paths:
        keys = set()
        for step in path.get('dependency_steps', []):
            keys.update(step)
        per_path.append(keys)
    everywhere = set.intersection(*per_path)
    anywhere = set.union(*per_path)
    return len(anywhere - everywhere)


def survey(graph, actions, candidate, *, budgets, gate=None, remaining_seconds=None, limits=None):
    """Cheap first pass: exact enumeration + the gate, WITHOUT the counterfactual labelling.

    Counterfactual removal re-enumerates once per high-coverage dependency, so a single rich target can cost
    many times one enumeration. Doing that for every shortlisted pair is what let one candidate eat the whole
    deadline and hide every other target. The verdicts produced here (reachable, route count, branching, gate)
    are still exact; the choke-point labels are added afterwards, for the candidate that actually wins.
    """
    explicit = limits is not None
    limits = _effective_limits(budgets, limits)
    if remaining_seconds is not None:
        limits['max_seconds'] = max(0.0, min(limits['max_seconds'], float(remaining_seconds)))
    if limits['max_seconds'] <= 0:
        return {**candidate, 'search_status': 'inconclusive_deadline', 'ground_truth_status': 'inconclusive',
                'search_complete': False, 'reachable': None, 'route_count': 0, 'choke_point_count': None,
                'hard_choke_point_count': None, 'has_hard_choke_point': False, 'shared_branching_states': 0,
                'adaptive_gate_pass': None, 'adaptive_gate_reasons': [], 'budget_exhausted_stage': 'enumeration',
                'choke_points_labelled': False}
    started = perf_counter()
    # One absolute deadline for the whole exact enumeration of this pair: min(selector deadline, pair start + the
    # per-pair budget), since limits['max_seconds'] is already capped by what the selector has left. `max_seconds`
    # alone bounds only the raw search; the deadline also bounds canonicalisation and the subsequence-minimality
    # replay, which otherwise ran unbounded on route-rich pairs. Same perf_counter clock as the callee.
    pair_deadline = started + limits['max_seconds']
    env = AttackPathEnv(graph, actions, candidate['entry'], candidate['target'], candidate['horizon'],
                        candidate['goal_mode'], action_model_version=ACTION_MODEL_VERSION)
    found = gt.enumerate_minimal_paths(env, _search_limits(limits), use_slice=True, deadline=pair_deadline)
    complete = found['status'] in ('complete_reachable', 'complete_unreachable')
    surveyed = {
        **candidate,
        'search_status': found['status'],
        'ground_truth_status': 'complete' if complete else 'inconclusive',
        'search_complete': complete,
        'reachable': True if found['status'] == 'complete_reachable' else False if complete else None,
        'route_count': len(found['paths']),
        'choke_point_count': None, 'hard_choke_point_count': None, 'has_hard_choke_point': False,
        'choke_points_labelled': False,
        'shared_branching_states': _shared_branching_states(found),
        'adaptive_gate_pass': None, 'adaptive_gate_reasons': [],
    }
    if not complete:
        surveyed['budget_exhausted_stage'] = 'enumeration'
    if explicit:
        surveyed['_limits'] = dict(limits)  # recorded for the receipt; the standard path keeps its old row shape
    # Private (underscore) keys never reach the receipt; they let analyze reuse this exact work for the winner.
    found['identity'] = {'graph_fingerprint': gt.graph_fingerprint(env.G),
                         'catalog_fingerprint': gt.catalog_fingerprint(env.actions_dict),
                         'entry': candidate['entry'], 'target': candidate['target'],
                         'horizon': int(candidate['horizon']), 'goal_mode': candidate['goal_mode']}
    surveyed['_enumeration'] = found
    surveyed['_timing'] = {'enumeration_seconds': round(perf_counter() - started, 3),
                           'enumeration_budget_seconds': round(limits['max_seconds'], 3),
                           'enumeration_status': found['status'],
                           'raw_path_count': found.get('raw_path_count'),
                           'timed_out_in': found.get('timed_out_in')}
    if gate is not None and surveyed['reachable'] is True:
        gate_started = perf_counter()
        # The gate gets what is left of the selector's single deadline (never the per-pair search cap, which cut
        # Tier-0 gates off mid-DP and turned complete verdicts into inconclusive ones).
        gate_seconds = limits['max_seconds'] if remaining_seconds is None else max(0.001, remaining_seconds - (perf_counter() - started))
        verdict = _call_gate(gate, candidate, gate_seconds, enumeration=found, limits=limits if explicit else None)
        surveyed['_timing']['gate_seconds'] = round(perf_counter() - gate_started, 3)
        # Tri-state: True completed and eligible, False completed and not eligible, None did not finish.
        # `_rank` reads this by truthiness, so an unfinished gate never outranks a completed adaptive one and
        # the candidate order, quota and ranking are unchanged.
        surveyed['adaptive_gate_pass'] = verdict.get('pass')
        surveyed['adaptive_gate_complete'] = verdict.get('pass') is not None
        surveyed['adaptive_gate_reasons'] = list(verdict.get('reasons') or [])
        surveyed['_audit'] = verdict.get('audit')
    return surveyed


def label_choke_points(graph, actions, row, *, budgets, remaining_seconds=None, limits=None):
    """Second pass for one candidate: the exact counterfactual ground truth behind its choke points."""
    limits = _effective_limits(budgets, limits)
    if remaining_seconds is not None:
        limits['max_seconds'] = max(0.0, min(limits['max_seconds'], float(remaining_seconds)))
    if limits['max_seconds'] <= 0:
        return {**row, 'budget_exhausted_stage': 'counterfactual'}
    env = AttackPathEnv(graph, actions, row['entry'], row['target'], row['horizon'], row['goal_mode'],
                        action_model_version=ACTION_MODEL_VERSION)
    # label_task accepts the selector's absolute deadline (amendment A1_reliability_v1): it is shared by the base
    # search and every counterfactual removal, and a removal not finished in time makes the whole ground truth
    # inconclusive instead of recording a reduction from an unfinished search. The per-enumeration cap is kept.
    started = perf_counter()
    timed = {} if remaining_seconds is None else {'deadline': started + float(remaining_seconds)}
    label = gt.label_task(env, **_search_limits(limits), use_slice=True, **timed)
    choke_counts = summarize_candidates(label['candidates'], row['entry'])
    return {**row, '_label': label, '_limits': limits,
            '_timing': {**row.get('_timing', {}), 'label_seconds': round(perf_counter() - started, 3)},
            'search_status': label['search_status'],
            'ground_truth_status': label['ground_truth_status'],
            'search_complete': label['ground_truth_status'] == 'complete',
            'reachable': label['reachable_before'],
            'route_count': label['successful_path_count'],
            'choke_point_count': choke_counts['candidate_count'], **choke_counts,
            'has_hard_choke_point': bool(choke_counts['hard_choke_point_count']), 'choke_points_labelled': True}


def verify(graph, actions, candidate, *, budgets, gate=None, remaining_seconds=None):
    """Exact verification of one candidate: enumeration + counterfactual ground truth, then the optional gate.

    `remaining_seconds` is the selector's absolute deadline translated into this candidate's share, so a search
    can run out of budget *inside* a candidate and still be reported honestly as inconclusive.
    """
    limits = _limits(budgets)
    if remaining_seconds is not None:
        limits['max_seconds'] = max(0.0, min(limits['max_seconds'], float(remaining_seconds)))
    if limits['max_seconds'] <= 0:
        return {**candidate, 'search_status': 'inconclusive_deadline', 'ground_truth_status': 'inconclusive',
                'search_complete': False, 'reachable': None, 'route_count': 0, 'choke_point_count': 0,
                'hard_choke_point_count': 0, 'has_hard_choke_point': False, 'shared_branching_states': 0,
                'adaptive_gate_pass': None, 'adaptive_gate_reasons': [], 'budget_exhausted_stage': 'enumeration'}
    env = AttackPathEnv(graph, actions, candidate['entry'], candidate['target'], candidate['horizon'],
                        candidate['goal_mode'], action_model_version=ACTION_MODEL_VERSION)
    label = gt.label_task(env, max_states=limits['max_states'], max_seconds=limits['max_seconds'], use_slice=True)
    choke_counts = summarize_candidates(label['candidates'], candidate['entry'])
    verified = {
        **candidate,
        'search_status': label['search_status'],
        'ground_truth_status': label['ground_truth_status'],
        'search_complete': label['ground_truth_status'] == 'complete',
        'reachable': label['reachable_before'],
        'route_count': label['successful_path_count'],
        'choke_point_count': choke_counts['candidate_count'],
        **choke_counts,
        'has_hard_choke_point': bool(choke_counts['hard_choke_point_count']),
        'shared_branching_states': _shared_branching_states(label),
        'adaptive_gate_pass': None,
        'adaptive_gate_reasons': [],
    }
    if not verified['search_complete']:
        verified['budget_exhausted_stage'] = ('counterfactual' if label['search_status'] == 'replay_failed'
                                              else 'enumeration')
    if gate is not None and verified['reachable'] is True:
        verdict = _call_gate(gate, candidate, limits['max_seconds'])
        verified['adaptive_gate_pass'] = verdict.get('pass')
        verified['adaptive_gate_complete'] = verdict.get('pass') is not None
        verified['adaptive_gate_reasons'] = list(verdict.get('reasons') or [])
    return verified


RANK_COMPONENTS = ('search_complete', 'reachable', 'adaptive_gate_pass', 'has_hard_choke_point', 'route_count',
                   'shared_branching_states', 'target_security_class')


def _rank(row):
    """Priority order, highest first. Every component is structural; none can see a learned quantity.

    The adaptive gate outranks the choke point, so a task the system can actually *learn something from* wins
    over a higher-class target that offers no decision -- but a task with both still ranks above either alone.
    """
    return (1 if row['search_complete'] else 0,
            1 if row['reachable'] is True else 0,
            2 if row.get('adaptive_gate_pass') is True else 1 if row.get('adaptive_gate_pass') is False else 0,
            1 if row['has_hard_choke_point'] else 0,
            min(row.get('route_count', 0), 8),
            min(row.get('shared_branching_states', 0), 8),
            CLASS_RANK.get(row['target_security_class'], 0))


WITNESS_REPLAY_CANDIDATES = 5  # how many prescreened pairs may be replayed to find one verifiable witness


def verify_witness(graph, actions, screened, verified):
    """Replay the bounded paths the prescreen found; return (verified witness or None, replay report).

    Called only when exact verification produced no task. The witness is for display and for deeper retries: it
    never makes a pair reachable-by-exact-search, never decides unreachability, and carries `minimality_proven=False`.
    """
    status_of = {(row['entry'], row['target']): row.get('search_status') for row in verified}
    pool = sorted((row for row in screened if row.get('_witness_paths')),
                  key=lambda row: (-row.get('topology_score', 0), row['digest']))
    report = {'attempted': 0, 'verified': False, 'failures': []}
    for row in pool[:WITNESS_REPLAY_CANDIDATES]:
        env = AttackPathEnv(graph, actions, row['entry'], row['target'], row['horizon'], row['goal_mode'],
                            action_model_version=ACTION_MODEL_VERSION)
        for path in sorted(row['_witness_paths'], key=lambda p: (len(p), list(p))):
            report['attempted'] += 1
            replayed = replay_route(graph, env, path)
            if replayed['verified']:
                report['verified'] = True
                return verified_route_record(
                    row, replayed, enumeration_status=status_of.get((row['entry'], row['target']),
                                                                    'not_surveyed')), report
            report['failures'].append({'entry': row['entry'], 'target': row['target'],
                                       **replayed['failure']})
    return None, report


def _limit_counts(rows):
    """Count pairs affected anywhere in exact search, including a counterfactual after base enumeration."""
    timeout = state_limit = 0
    for row in rows:
        statuses = [str(row.get('search_status', ''))]
        statuses.extend(str((candidate.get('counterfactual') or {}).get('status', ''))
                        for candidate in (row.get('_label') or {}).get('candidates', []))
        timeout += any('timeout' in status or 'deadline' in status for status in statuses)
        state_limit += any('max_states' in status for status in statuses)
    return timeout, state_limit


def select_task(graph, actions, *, budgets=None, gate=None, progress=None, clock=perf_counter,
                retry_capable=False, retry_runner=None, analysis_profile=None):
    """Return (task, receipt). `task` is None when no eligible task could be verified as reachable.

    `gate(candidate) -> {'pass': bool, 'reasons': [...]}` is injected by the caller so this module never imports
    the gate (or anything downstream of training) itself.
    """
    budgets = _check_budgets({**DEFAULT_BUDGETS, **(budgets or {})})
    started = clock()
    deadline = started + float(budgets['max_total_seconds'])  # one absolute deadline for the whole selection
    # Tier A: cheap structural prescreen and a class-stratified shortlist.
    candidates, screened, counts = structural_shortlist(graph, actions, budgets=budgets, clock=clock,
                                                        deadline=deadline)
    rejected = counts['rejected']
    # Tier B: exact enumeration, the gate, and counterfactual labelling only where it decides the outcome.
    deadline = min(deadline, clock() + float(budgets['verification_seconds']))
    verified, stopped_early = [], None
    if not candidates and counts['prescreen_truncated']:
        stopped_early = 'deadline_before_first_candidate'
    # Pass 1: survey every shortlisted pair cheaply (enumeration + gate), so one rich target cannot consume the
    # whole deadline and hide the rest. Choke-point labelling happens afterwards, only where it matters.
    for index, candidate in enumerate(candidates):
        remaining = deadline - clock()
        if remaining <= 0:
            stopped_early = 'max_total_seconds' if verified else 'deadline_before_first_candidate'
            break
        if progress is not None:
            progress(index, len(candidates), candidate)
        verified.append(survey(graph, actions, candidate, budgets=budgets, gate=gate, remaining_seconds=remaining))
        best = max(verified, key=_rank)
        if best['search_complete'] and best['reachable'] is True and best['adaptive_gate_pass']:
            # An adaptive, reachable task is the best outcome this selector can report; scanning further cannot
            # improve on it, and stopping here leaves budget for the counterfactual pass.
            stopped_early = 'adaptive_task_found'
            break

    # Retry stage (v3). Only candidates whose verdict more exact work could still change are retried (budget-limited
    # search, a gate that did not finish, adaptive potential), and only by a profile that can: the standard profile
    # keeps its budgets and just persists the queue. The runner is called once with the pending list in queue order and
    # returns replacement survey rows (same digests) produced under deeper explicit limits. It owns its own deadline
    # and cancel handling, so this stage is deliberately not bound by the standard Tier-B deadline above.
    profile = analysis_profile or analysis_profiles.resolve('standard')
    retry_ran, retry_report = False, None
    if retry_capable and retry_runner is not None:
        order = {q['digest']: index for index, q in enumerate(classes.retry_queue(verified, actions))
                 if q['needs_retry']}
        pending = sorted((row for row in verified if row['digest'] in order), key=lambda row: order[row['digest']])
        if pending:
            replaced = {row['digest']: row for row in (retry_runner([dict(row) for row in pending]) or [])}
            verified = [replaced.get(row['digest'], row) for row in verified]
            retry_ran, retry_report = True, getattr(retry_runner, 'report', None)

    # Pass 2: exact counterfactual ground truth for the leading candidates, best first, within what is left.
    # After a deep retry the winner's counterfactual labelling belongs to the final analysis, which has its own
    # reserved budget; running it here would spend whatever the survey left over.
    ordered = [] if retry_ran else sorted(
        (row for row in verified if row['search_complete'] and row['reachable'] is True), key=_rank, reverse=True)
    for row in ordered[:int(budgets['max_labelled_pairs'])]:
        remaining = deadline - clock()
        if remaining <= 0:
            stopped_early = stopped_early or 'max_total_seconds'
            break
        labelled = label_choke_points(graph, actions, row, budgets=budgets, remaining_seconds=remaining)
        verified[verified.index(row)] = labelled

    complete = [row for row in verified if row['search_complete']]
    reachable = [row for row in complete if row['reachable'] is True]
    adaptive = [row for row in reachable if row['adaptive_gate_pass']]
    # Counted apart from completed negatives: an unfinished gate is unknown, not "not eligible".
    gate_inconclusive = [row for row in reachable if row.get('adaptive_gate_pass') is None
                         and row.get('adaptive_gate_reasons')]
    inconclusive = [row for row in verified if not row['search_complete']]
    best = max(reachable, key=_rank) if reachable else None

    if best is not None:
        outcome = 'selected'
    elif not candidates and counts['target_count'] == 0:
        outcome = 'no_eligible_target'
    elif not candidates and counts['prescreen_truncated']:
        # Tier A itself ran out of budget: nothing was examined, so nothing may be called unreachable.
        outcome = 'inconclusive'
    elif not candidates:
        # Eligible targets exist but no eligible low-privilege entry has an action: still nothing to analyse.
        outcome = 'no_eligible_target'
        stopped_early = 'no_eligible_entry'
    elif inconclusive:
        # A budget-exhausted search is never reported as "no path".
        outcome = 'inconclusive'
    elif complete:
        outcome = 'unreachable'
    else:
        outcome = 'inconclusive'

    queue = classes.retry_queue(verified, actions)
    pending_potential = [q for q in queue if q['candidate_class'] == 'adaptive_potential']
    # Never settle on a fallback while adaptive potential is still waiting and the profile could retry it. Having an
    # adaptive-verified task already is the top class, so nothing is left to wait for.
    best_is_adaptive = best is not None and best.get('adaptive_gate_pass') is True
    ladder_done = retry_ran and bool((retry_report or {}).get('completed_ladder'))  # nothing deeper left to try
    selection_final = not (retry_capable and pending_potential and not best_is_adaptive and not ladder_done)
    if not selection_final and stopped_early is None:
        stopped_early = 'pending_adaptive_potential_retry'
    witness, witness_report = (verify_witness(graph, actions, screened, verified) if outcome == 'inconclusive'
                               else (None, {'attempted': 0, 'verified': False, 'failures': []}))
    elapsed = round(clock() - started, 3)
    timeout_pairs, state_limit_pairs = _limit_counts(verified)
    not_evaluated_pairs = max(0, counts['pairs_generated'] - len(verified))
    selection_scope = ('complete' if not counts['prescreen_truncated'] and not_evaluated_pairs == 0
                       and not inconclusive and stopped_early is None else 'partial')
    if best is None:
        selection_classification, selection_purpose = 'no_verified_task', None
    elif best.get('adaptive_gate_pass') is True:
        selection_classification, selection_purpose = 'adaptive_verified', 'adaptive_comparison'
    elif best.get('adaptive_gate_pass') is False:
        selection_classification, selection_purpose = 'path_verified_non_adaptive', 'path_and_choke_point'
    else:
        selection_classification, selection_purpose = 'path_verified_gate_inconclusive', 'path_and_choke_point'
    receipt = {
        'selector_version': SELECTOR_VERSION,
        'uses_q_table_or_outcomes': False,
        'target_count': counts['target_count'],
        'pairs_generated': counts['pairs_generated'],
        'candidate_pairs_considered': len(verified),
        'shortlisted_pairs': len(candidates),
        # Shortlisted pairs never surveyed because the selector stopped first (deadline or an adaptive task found);
        # they are unknown, neither negative nor unreachable.
        'unvisited_pairs': len(candidates) - len(verified),
        'not_evaluated_pairs': not_evaluated_pairs,
        'prescreened_pairs': len(screened),
        'prescreen_seconds': counts['prescreen_seconds'],
        'prescreen_truncated': counts['prescreen_truncated'],
        'shortlisted_per_class': counts.get('shortlisted_per_class', {}),
        # The diagnostic table: every candidate Tier A looked at, its structural score, and why it was or was
        # not carried into exact verification.
        'prescreened_candidates': [{k: row.get(k) for k in (
            'entry', 'target', 'target_security_class', 'target_class_group', 'goal_mode', 'horizon',
            'lower_bound_distance', 'dependency_slice_size', 'bounded_path_count', 'shared_branching_actions',
            'shortest_path_length', 'prescreen_status', 'topology_score', 'shortlisted', 'exclusion_reason')}
            for row in screened],
        'retry_queue': queue,
        'analysis_profile': {**{k: profile[k] for k in ('depth', 'deep_retry', 'ladder', 'workflow_deadline_seconds',
                                                       'commit_margin_seconds', 'final_analysis_budget_seconds',
                                                       'final_analysis_limits')},
                             'watchdog_seconds': analysis_profiles.watchdog_seconds(profile)},
        'retry_policy': {'retry_capable': bool(retry_capable), 'profile': profile['depth'],
                         'deep_execution': retry_ran},
        'retry_rounds': retry_report,
        'labelling_deferred_to_final_analysis': retry_ran,
        'retry_pending_count': sum(q['needs_retry'] for q in queue),
        'selection_final': selection_final,
        'shortlist_diversity': counts.get('shortlist_diversity'),
        'verified_witness': witness,
        'witness_replay': witness_report,
        # Three separate questions, three separate denominators: how far the shortlist got, and how much of the
        # generated universe it stands for. (The selected task's own evidence level lives on the result.)
        'coverage': {
            'shortlist': {'shortlisted': len(candidates), 'considered': len(verified), 'complete': len(complete),
                          'inconclusive': len(inconclusive), 'unvisited': len(candidates) - len(verified)},
            'universe': {'eligible_targets': counts['eligible_target_count'], 'targets_kept': counts['target_count'],
                         'pairs_generated': counts['pairs_generated'], 'prescreened': len(screened),
                         'evaluated_exact': len(verified), 'not_evaluated': not_evaluated_pairs,
                         'scope': 'shortlist_only'}},
        'complete_pairs': len(complete),
        'reachable_pairs': len(reachable),
        'adaptive_pairs': len(adaptive),
        'gate_inconclusive_pairs': len(gate_inconclusive),
        'inconclusive_pairs': len(inconclusive),
        'timeout_pairs': timeout_pairs,
        'state_limit_pairs': state_limit_pairs,
        'selection_scope': selection_scope,
        'selection_classification': selection_classification,
        'selection_purpose': selection_purpose,
        'outcome': outcome,
        'stop_reason': stopped_early or 'all_candidates_verified',
        'stopped_early': stopped_early,
        'elapsed_seconds': elapsed,
        'selected': None if best is None else {k: best[k] for k in (
            'entry', 'entry_name', 'target', 'target_name', 'goal_mode', 'horizon', 'target_security_class',
            'entry_security_class', 'route_count', 'choke_point_count', 'hard_choke_point_count',
            'adaptive_gate_pass', 'ground_truth_status')},
        'selected_rank_components': None if best is None else {k: best.get(k) for k in RANK_COMPONENTS},
        'selection_reasons': [] if best is None else _reasons(best),
        'rejected_reason_counts': dict(sorted(rejected.items())),
        'search_budgets': dict(budgets),
        'effective_search_limits': _limits(budgets),
        'considered_pairs': [{k: row.get(k) for k in ('entry', 'target', 'goal_mode', 'horizon', 'search_status',
                                                      'target_security_class', 'target_class_group',
                                                      'topology_score', 'reachable', 'route_count',
                                                      'hard_choke_point_count', 'shared_branching_states',
                                                      'adaptive_gate_pass', 'adaptive_gate_complete',
                                                      'adaptive_gate_reasons',
                                                      'budget_exhausted_stage', 'candidate_class',
                                                      'adaptive_signals')}
                             for row in (classes.annotate(r, actions) for r in verified)],
        'tie_break_digest': stable_digest([row['digest'] for row in candidates]),
        'selection_seconds': elapsed,
        # Inclusive wall-clock per surveyed pair. enumeration/gate/label spans do not nest in each other, but the
        # gate span INCLUDES the gate's own exact enumeration (inside v22.audit_task22, protected code).
        'timing': {
            'prescreen_seconds': counts['prescreen_seconds'],
            'per_pair': [{'entry': row['entry'], 'target': row['target'], **row.get('_timing', {})} for row in verified],
            'calls': {'selector_enumerations': sum('enumeration_seconds' in row.get('_timing', {}) for row in verified),
                      'gate_audits': sum('gate_seconds' in row.get('_timing', {}) for row in verified),
                      'label_tasks': sum('label_seconds' in row.get('_timing', {}) for row in verified)},
            'gate_includes_its_own_enumeration': True,
        },
    }
    if best is not None:
        best['_parts'] = {'enumeration': best.get('_enumeration'), 'label': best.get('_label'),
                          'audit': best.get('_audit'), 'limits': best.get('_limits') or _limits(budgets)}
    return best, receipt


def _reasons(best):
    reasons = [f"exact enumeration completed ({best['search_status']})",
               f"entry {best['entry_security_class']} reaches a {best['target_security_class']} target",
               f"{best['route_count']} minimal route(s) replayed"]
    if best['has_hard_choke_point']:
        reasons.append(f"{best['hard_choke_point_count']} hard choke point(s) confirmed by counterfactual removal")
    if best['adaptive_gate_pass']:
        reasons.append('adaptive-opportunity gate passed')
    elif best['adaptive_gate_pass'] is False:
        reasons.append('adaptive-opportunity gate did not pass: route and choke-point analysis only')
    return reasons
