"""Verified security choke points for Goal A V4 (contract goal-a-v4-verified-choke-v1).

Definition. A modeled action edge e is a VERIFIED_STRUCTURAL_ACTION_CHOKE of a task when the task is reachable within
H = 8 in its registered environment and, after blocking e alone in a fresh copy of that environment (rebuilt from the
original facts, never from an already-modified copy), Goal A is no longer reachable within H = 8.

Occupancy only describes a policy (POLICY_HOTSPOT) and only ranks candidates; it never decides a classification.

Environment. The registered task environment of the research code: facts -> conservative goal slice -> task profile
-> H = 8 (`env.goal_a_v4.mdp`). DP / P(goal) are exact within that registered slice. For every edge reported as a
choke, an independent search on the unsliced full model (same profile, same blocked set) is also run within a state
limit: if it finds a path, the edge is INCONCLUSIVE (never a choke); if it exceeds the limit this is recorded.
Every witness that survives a block is replayed on the unsliced full model with the same blocked set.

This module lives outside `env.goal_a_v4`, so the research model source digest is unchanged. It never trains, never
writes research evidence and never changes result.actions, the Q-table, d*, expected action counts or the 615 rows.
MemberOf is a supporting relation: it is reported separately and never becomes an action candidate. STOP is not an edge.
"""
from dataclasses import replace
import hashlib
import json
import time

from rladpath.env.goal_a_v3 import choke, exact
from rladpath.env.goal_a_v3.adapter import v3_edge_key
from rladpath.env.goal_a_v3.model import STOP_ACTION_ID, SpaceExplosion, d_star as _bounded_d_star
from rladpath.env.goal_a_v3.reachability import bounded_shortest_distance
from rladpath.env.goal_a_v3.witness import replay_witness_on_full_model
from rladpath.env.goal_a_v4.mdp import remove_edges, shortest_witness
from rladpath.env.goal_a_v4.model import MODEL_VERSION, V4Base
from rladpath.env.goal_a_v4.slice import build_goal_slice
from rladpath.env.goal_a_v4.task_profiles import action_allowed, apply_profile

VERIFICATION_CONTRACT = 'goal-a-v4-verified-choke-v1'
VERIFICATION_METHOD = 'independent_exact_counterfactual_h8'
HORIZON = 8
EPS = 1e-9
FULL_MODEL_STATE_LIMIT = 20_000     # supplementary cross-check; above it the result is recorded as not checked
PAIR_SEARCH_LIMIT = 60          # eligible non-choke candidates; above this the pair search is not run (recorded)

VERIFIED = 'VERIFIED_STRUCTURAL_ACTION_CHOKE'
HIGH_IMPACT = 'HIGH_IMPACT_REMEDIATION_EDGE'
HOTSPOT_ONLY = 'POLICY_HOTSPOT_ONLY'
NO_EFFECT = 'NO_MEASURED_EFFECT'
INCONCLUSIVE = 'INCONCLUSIVE_VERIFICATION'
INCONCLUSIVE_FULL = 'INCONCLUSIVE_FULL_MODEL_NOT_VERIFIED'
CLASSIFICATIONS = (VERIFIED, HIGH_IMPACT, HOTSPOT_ONLY, NO_EFFECT, INCONCLUSIVE, INCONCLUSIVE_FULL)
# Every unreachable result carries a full-model proof; every reachable result a full-model witness replay.
FULL_MODEL_UNREACHABLE = 'FULL_MODEL_UNREACHABLE'
FULL_MODEL_PATH_FOUND = 'FULL_MODEL_PATH_FOUND'
STATE_LIMIT_NOT_CHECKED = 'STATE_LIMIT_NOT_CHECKED'
FULL_MODEL_WITNESS_REPLAYED = 'FULL_MODEL_WITNESS_REPLAYED'
FULL_MODEL_PROVEN = 'FULL_MODEL_PROVEN'
_EFFECT_FIELDS = ('accounts', 'admin_hosts', 'members_added', 'granted', 'owned', 'controlled_gpos', 'modified_gpos')
METHOD_LABELS = {'q': 'Q-learning', 'dijkstra': 'Dijkstra', 'greedy': 'Myopic Greedy',
                 'topology_greedy': 'Topology Greedy', 'dp': 'DP'}
HOTSPOT_WARNING = ('Policy hotspots are frequently used policy edges. They are not security choke points unless exact '
                   'counterfactual verification confirms them.')
SET_EFFECTIVE_CRITERION = 'Goal A unreachable within H = 8 after blocking the whole set (exact reachability)'

_ACCOUNT_SID_PREFIX = 'S-1-5-21-'


def _domain(sid):
    if isinstance(sid, str) and sid.startswith(_ACCOUNT_SID_PREFIX) and sid.count('-') >= 7:
        return sid.rsplit('-', 1)[0]
    return None


def _digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':'), default=str).encode('utf8')).hexdigest()


def counterfactual_cache_key(*, dataset_sha256, task_identity, model_digest, horizon, contract, blocked, config_sha256):
    """Identity of one counterfactual. The blocked edge set, H and the verification contract are all part of it, so two
    different blocked sets, an H=4 result or a result of another contract can never collide with this one."""
    return _digest({'schema': 'goal-a-v4-verified-choke-cf-v1', 'dataset_sha256': dataset_sha256,
                    'task': task_identity, 'model_digest': model_digest, 'horizon': int(horizon), 'contract': contract,
                    'blocked': sorted(blocked), 'config_sha256': config_sha256})


class InconclusiveVerification(Exception):
    pass


class VerificationContext:
    """One task: original facts, endpoints, the registered task dict and its environment. Every counterfactual starts
    from `self.env` (whose blocked set is empty) and builds a fresh environment; nothing is mutated."""

    def __init__(self, facts, entry, target, task, env, *, profile, dataset_sha256=None, config_sha256=None,
                 model_digest=None, loaded=None, budget_seconds=None, per_check_seconds=None, clock=time.perf_counter,
                 full_model_state_limit=FULL_MODEL_STATE_LIMIT):
        if env is not None:      # an unreachable / already-at-goal task has no environment and is never verified
            if getattr(env.base_env, 'removed', frozenset()):
                raise ValueError('verification must start from the unmodified environment')
            if env.max_steps != HORIZON:
                raise ValueError('verified-choke contract requires H = 8')
        elif task.get('status') == 'valid':
            raise ValueError('a valid task needs its environment')
        self.facts, self.entry, self.target, self.task, self.env = facts, entry, target, task, env
        self.profile = profile
        self.dataset_sha256, self.config_sha256, self.model_digest = dataset_sha256, config_sha256, model_digest
        self.loaded = loaded or {}
        self.clock = clock
        self.started = clock()
        self.deadline = None if budget_seconds is None else self.started + budget_seconds
        self.per_check_seconds = per_check_seconds
        self.full_model_state_limit = full_model_state_limit
        self.cache = {}
        self.cache_hits = 0
        self.task_identity = {'entry': entry, 'target': target, 'profile': profile,
                              'manifest_sha256': task.get('manifest', {}).get('sha256'),
                              'model_version': MODEL_VERSION}

    def key(self, blocked):
        return counterfactual_cache_key(dataset_sha256=self.dataset_sha256, task_identity=self.task_identity,
                                        model_digest=self.model_digest, horizon=HORIZON, contract=VERIFICATION_CONTRACT,
                                        blocked=blocked, config_sha256=self.config_sha256)

    def check_deadline(self):
        if self.deadline is not None and self.clock() > self.deadline:
            raise InconclusiveVerification('time_budget_exhausted')

    def check_deadline_value(self):
        now = self.clock()
        limits = [x for x in (self.deadline, None if self.per_check_seconds is None else now + self.per_check_seconds) if x is not None]
        return min(limits) if limits else None

    def full_base(self, blocked):
        return apply_profile(V4Base(self.facts, self.entry, self.target, HORIZON, removed=frozenset(blocked)), self.profile)


# ---------------------------------------------------------------- edges and candidates

def edge_record(ctx, action_id):
    action = ctx.env.actions_dict[action_id]
    names, types = ctx.facts.base.names, ctx.facts.base.types
    src, tgt = action.get('source'), action.get('target')
    return {'edgeKey': v3_edge_key(action_id, action), 'actionId': action_id,
            'sourceSid': src, 'sourceName': names.get(src) or src, 'sourceType': types.get(src, 'Unknown'),
            'targetSid': tgt, 'targetName': names.get(tgt) or tgt, 'targetType': types.get(tgt, 'Unknown'),
            'actionType': action.get('type'), 'relation': action.get('capability'),
            'permissionHolder': action.get('permission_holder'), 'domain': _domain(ctx.target),
            'modelVersion': MODEL_VERSION, 'edgeClass': 'modeled_action', 'isAction': True}


def _semantic_identity(action):
    """Action identity without its id: type, endpoints, capability, permission holder, member, scope and extras."""
    return json.dumps({k: v for k, v in action.items() if k != 'id'}, sort_keys=True, default=str)


def enumerate_candidates(facts, actions, *, entry, target, profile):
    """Every modeled action edge of the task's action registry (the universe of actions legal within H = 8 in the
    registered environment). Returns (eligible action ids, excluded rows with a reason code, counts)."""
    base = facts.base
    goal_domain = _domain(target)
    eligible, excluded, seen = [], [], {}
    for action_id in sorted(actions):
        action = actions[action_id]
        kind = action.get('type') if isinstance(action, dict) else None
        src = action.get('source') if isinstance(action, dict) else None
        tgt = action.get('target') if isinstance(action, dict) else None
        reason = None
        if action_id == STOP_ACTION_ID or kind in (None, 'STOP', 'VOLUNTARY_STOP'):
            reason = 'STOP_NOT_AN_EDGE'
        elif kind in ('MEMBER_OF', 'MemberOf') or action.get('edgeClass') == 'supporting_relation':
            reason = 'SUPPORTING_RELATION_NOT_ACTION'
        elif action.get('display_only') or action.get('edgeClass') == 'display_only':
            reason = 'DISPLAY_ONLY_EDGE'
        elif src not in base.types or tgt not in base.types:
            reason = 'INVALID_ENDPOINT'
        elif base.types.get(tgt) in ('User', 'Computer') and base.enabled.get(tgt) is False:
            reason = 'DISABLED_ENDPOINT'
        elif goal_domain and any(_domain(x) not in (None, goal_domain) for x in (src, tgt)):
            reason = 'CROSS_DOMAIN_ENDPOINT'
        elif not action_allowed(profile, action, entry=entry, target=target):
            reason = 'PROFILE_DISALLOWED'
        else:
            key = _semantic_identity(action)       # same effect under another id = one intervention
            if key in seen:
                reason = 'DUPLICATE_ACTION_IDENTITY'
            else:
                seen[key] = action_id
        if reason:
            try:
                excluded_key = v3_edge_key(action_id, action)
            except (ValueError, KeyError, TypeError, AttributeError):
                excluded_key = None         # STOP and malformed entries have no edge identity
            excluded.append({'actionId': action_id, 'edgeKey': excluded_key,
                             'actionType': kind, 'sourceSid': src, 'targetSid': tgt, 'reason': reason})
        else:
            eligible.append(action_id)
    counts = {}
    for row in excluded:
        counts[row['reason']] = counts.get(row['reason'], 0) + 1
    return eligible, excluded, counts


# ---------------------------------------------------------------- counterfactual

def _replay(ctx, witness, blocked):
    state, reached = replay_witness_on_full_model(ctx.full_base(blocked), list(witness), horizon=HORIZON)
    return bool(reached)


def _fields(state):
    return {f: getattr(state, f) for f in _EFFECT_FIELDS if hasattr(state, f)}


def _redundant(base, state, action_id):
    """True when taking the action in `state` adds no modeled effect (its effect is already achieved)."""
    action = base.actions_dict[action_id]
    if action['type'] == 'ADD_MEMBER' and (action.get('member'), action['target']) in base.static_direct:
        return True                    # the membership is a snapshot fact already
    if action['type'] == 'TAKE_OWNERSHIP' and action['target'] in state.granted:
        return True                    # ownership only ever leads to the grant, which is already held
    after = base.successor(state, action_id)
    return all(getattr(after, f) <= v for f, v in _fields(state).items())


def monotone_closure(base, *, max_rounds=10_000):
    """Least fixed point of every modeled effect on the unsliced full model (unbounded steps).

    Soundness rests on two properties of the V3/V4 semantics:
    (1) successors only add effects (checked here at run time for every applied action);
    (2) availability is monotone up to redundancy: every negative guard in `V3Base._generate` / `V4Base._generate`
        is "effect not yet achieved" (obj not in accounts / admin_hosts / granted / owned / members_added /
        controlled_gpos / modified_gpos; TAKE_OWNERSHIP also disappears once the grant it leads to is held). This is
        a property of the code, argued in CHOKE_DEFINITION.md and exercised by a property test that compares the fixed
        point with every exhaustively enumerated reachable state.
    Then every state reachable with any number of steps is covered by the fixed point, so if the fixed point does not
    satisfy Goal A (a monotone predicate), Goal A is unreachable for every horizon, in particular H = 8.
    Returns (goal_reached_by_fixed_point, rounds, fixed_point_state)."""
    state = replace(base.initial_state(), remaining_steps=10 ** 9)
    for rounds in range(max_rounds):
        if base.is_goal(state):
            return True, rounds, state
        available = set(base.get_available_actions(state))
        union, changed = _fields(state), False
        for action_id in available:
            after = base.successor(state, action_id)
            for f in union:
                value = getattr(after, f)
                if not getattr(state, f) <= value:
                    raise InconclusiveVerification(f'{INCONCLUSIVE_FULL}:non_monotone_successor')
                if not value <= union[f]:
                    union[f] = union[f] | value
                    changed = True
        if not changed:
            return False, rounds, state
        state = replace(state, **union)
    raise InconclusiveVerification(f'{INCONCLUSIVE_FULL}:closure_round_limit')


def _full_model_check(ctx, blocked):
    """Full-model proof that Goal A is unreachable within H = 8 with `blocked` removed. First the monotone fixed point
    (any horizon); if that fixed point reaches the goal, an exact bounded BFS within H = 8 on the full model."""
    base = ctx.full_base(blocked)
    reached, rounds, _ = monotone_closure(base)
    if not reached:
        return {'fullModelCheck': FULL_MODEL_UNREACHABLE, 'proofMethod': 'monotone_fixed_point_closure_any_horizon',
                'closureRounds': rounds}
    try:
        distance, _ = _bounded_d_star(base, HORIZON, max_states=ctx.full_model_state_limit)
    except SpaceExplosion:
        return {'fullModelCheck': STATE_LIMIT_NOT_CHECKED, 'proofMethod': None, 'closureRounds': rounds}
    if distance is None:
        return {'fullModelCheck': FULL_MODEL_UNREACHABLE, 'proofMethod': 'bounded_full_model_bfs_h8', 'closureRounds': rounds}
    return {'fullModelCheck': FULL_MODEL_PATH_FOUND, 'proofMethod': None, 'dStarFullModel': distance}


def counterfactual(ctx, blocked, *, metrics=True):
    """Block exactly `blocked` in a fresh copy of the original environment and recompute everything. Raises
    InconclusiveVerification (never fail-open)."""
    blocked = frozenset(blocked)
    if STOP_ACTION_ID in blocked:
        raise ValueError('STOP is not an edge')
    key = (ctx.key(blocked), bool(metrics))
    hit = ctx.cache.get(key)
    if hit is not None:
        ctx.cache_hits += 1
        return hit
    ctx.check_deadline()
    after = remove_edges(ctx.env, blocked)
    if after.base_env.removed != blocked:
        raise InconclusiveVerification('blocked_set_not_applied')
    try:
        distance, _ = bounded_shortest_distance(after.base_env, HORIZON)
    except SpaceExplosion as error:
        raise InconclusiveVerification('reachability_state_limit') from error
    out = {'blocked': sorted(blocked), 'reachableAfter': distance is not None, 'dStarAfter': distance,
           'witnessAfter': None, 'witnessReplay': None, 'fullModelCheck': None}
    if distance is not None:
        witness, _ = shortest_witness(after.base_env, HORIZON)
        if witness is None or len(witness) != distance:
            raise InconclusiveVerification('witness_search_disagrees')
        if set(witness) & blocked:
            raise InconclusiveVerification('witness_uses_blocked_edge')
        if not _replay(ctx, witness, blocked):
            raise InconclusiveVerification('witness_replay_failed')
        out.update(witnessAfter=list(witness), witnessReplay=True, fullModelCheck=FULL_MODEL_WITNESS_REPLAYED,
                   proofMethod='witness_replayed_on_unsliced_full_model_with_blocked_set', verificationLevel=FULL_MODEL_PROVEN)
    else:              # every unreachable result, including minimality and pair-search probes, needs a full-model proof
        check = _full_model_check(ctx, blocked)
        if check['fullModelCheck'] == FULL_MODEL_PATH_FOUND:
            raise InconclusiveVerification('slice_and_full_model_disagree')
        if check['fullModelCheck'] != FULL_MODEL_UNREACHABLE:
            raise InconclusiveVerification(f"{INCONCLUSIVE_FULL}:{check['fullModelCheck']}")
        out.update(check, verificationLevel=FULL_MODEL_PROVEN)
    if metrics:
        ctx.check_deadline()
        try:
            post = exact.solve(after, deadline=ctx.check_deadline_value())
        except TimeoutError as error:
            raise InconclusiveVerification('exact_solve_timeout') from error
        except SpaceExplosion as error:
            raise InconclusiveVerification('exact_solve_state_limit') from error
        out.update(pGoalAfter=post['p_goal'], valueAfter=post['value'], pDetectedAfter=post['p_detected'])
        for v in (post['p_goal'], post['value'], post['p_detected']):
            if v != v or v in (float('inf'), float('-inf')):
                raise InconclusiveVerification('non_finite_metric')
        if distance is None and post['p_goal'] > EPS:
            raise InconclusiveVerification('unreachable_but_positive_p_goal')
    ctx.cache[key] = out
    return out


def _reachable(ctx, blocked):
    return counterfactual(ctx, blocked, metrics=False)['reachableAfter']


# ---------------------------------------------------------------- policies

def policy_occupancy(env, policies):
    """method -> {action id: exact attempt occupancy} (STOP is never an edge)."""
    out = {}
    for method, policy in policies.items():
        occupancy = choke.exact_policy_occupancy(env, policy)['edge_attempt_occupancy']
        if STOP_ACTION_ID in occupancy:
            raise ValueError('STOP in occupancy')
        out[method] = {a: float(v) for a, v in occupancy.items()}
    return out


# ---------------------------------------------------------------- task verification

def _classify(row, baseline, hotspot):
    if row.get('status') == 'INCONCLUSIVE':
        return INCONCLUSIVE_FULL if str(row.get('reason', '')).startswith(INCONCLUSIVE_FULL) else INCONCLUSIVE
    if not row['reachableAfter']:
        return VERIFIED
    if (row['deltaPGoal'] > EPS or row['deltaValue'] > EPS
            or (row['dStarAfter'] is not None and row['dStarAfter'] > baseline['dStar'])):
        return HIGH_IMPACT
    return HOTSPOT_ONLY if hotspot else NO_EFFECT


def _set_verification(ctx, method, edges, baseline, records):
    edges = [e for e in edges if e in ctx.env.actions_dict]
    row = {'method': method, 'methodLabel': METHOD_LABELS.get(method, method), 'blockedEdgeIds': list(edges),
           'blockedEdgeKeys': [records[e]['edgeKey'] if e in records else v3_edge_key(e, ctx.env.actions_dict[e]) for e in edges],
           'criterion': SET_EFFECTIVE_CRITERION}
    try:
        res = counterfactual(ctx, edges)
        row.update(status='VERIFIED', setReachableAfter=res['reachableAfter'], setDStarAfter=res['dStarAfter'],
                   setPGoalAfter=res['pGoalAfter'], setDeltaPGoal=baseline['pGoal'] - res['pGoalAfter'],
                   setValueAfter=res['valueAfter'], setDeltaValue=baseline['value'] - res['valueAfter'],
                   bypassWitness=res['witnessAfter'], bypassWitnessReplay=res['witnessReplay'],
                   fullModelCheck=res['fullModelCheck'], proofMethod=res.get('proofMethod'),
                   verificationLevel=res.get('verificationLevel'), setEffective=not res['reachableAfter'])
        if res['reachableAfter']:
            row.update(setMinimal=None, minimalSubset=None, redundantEdgeIds=None)
        else:
            minimal = all(_reachable(ctx, set(edges) - {e}) for e in edges)
            subset = list(edges)
            for e in sorted(edges, key=lambda a: records[a]['edgeKey'] if a in records else a):
                if not _reachable(ctx, set(subset) - {e}):
                    subset.remove(e)
            # every probe above raised or returned a full-model proven result (witness replay / closure / bounded BFS)
            row.update(setMinimal=minimal, minimalSubset=subset, redundantEdgeIds=[e for e in edges if e not in subset],
                       minimalityProofLevel=FULL_MODEL_PROVEN)
    except InconclusiveVerification as error:
        row.update(status='INCONCLUSIVE', reason=str(error), setEffective=None, setMinimal=None, setReachableAfter=None)
    except Exception as error:      # never fail open
        row.update(status='INCONCLUSIVE', reason=f'verifier_exception:{type(error).__name__}', setEffective=None,
                   setMinimal=None, setReachableAfter=None)
    return row


def _supporting_relations(ctx, witnesses, base_witness):
    from rladpath.api.grounded_v4_graph_membership import membership_provenance
    actions = {a: dict(v) for a, v in ctx.env.actions_dict.items()}
    seen_witness, relation_hits, relations, base_ids = [], {}, {}, set()
    for i, w in enumerate(witnesses):
        if not w or tuple(w) in seen_witness:
            continue
        seen_witness.append(tuple(w))
        block = membership_provenance(ctx.facts, ctx.loaded, {'horizon': HORIZON, 'actions': actions, 'witness': list(w)},
                                      ctx.entry, ctx.target, ctx.dataset_sha256)
        ids = {e['id'] for e in block['contextEdges']}
        if list(w) == list(base_witness):
            base_ids |= ids
        for e in block['contextEdges']:
            relations.setdefault(e['id'], e)
            relation_hits[e['id']] = relation_hits.get(e['id'], 0) + 1
    out = []
    for rid in sorted(relations):
        e = relations[rid]
        row = {'id': rid, 'sourceSid': e['source'], 'targetSid': e['target'],
               'sourceName': ctx.facts.base.names.get(e['source']) or e['source'],
               'targetName': ctx.facts.base.names.get(e['target']) or e['target'],
               'relation': 'MemberOf', 'source': e['origin'], 'producerActionId': e.get('producerActionId'),
               'evidenceSource': e.get('evidenceSource'), 'edgeClass': 'supporting_relation', 'isAction': False,
               'roles': e.get('roles', []), 'witnessesConsidered': len(seen_witness),
               'appearsOnWitnesses': relation_hits[rid],
               'appearsOnAllVerifiedWitnesses': relation_hits[rid] == len(seen_witness),
               'removingSourceRelationWouldBreakDisplayedChain': rid in base_ids}
        if e['origin'] == 'snapshot':
            row['reachableAfterRemovingSnapshotMembership'] = _membership_counterfactual(ctx, e['source'], e['target'])
        else:
            row['reachableAfterRemovingSnapshotMembership'] = None
            row['note'] = 'state_added membership: it exists only after its producer action; block the producer action instead'
        out.append(row)
    return out, len(seen_witness)


def _membership_counterfactual(ctx, member, group):
    """Supporting analysis only: remove one snapshot MemberOf fact from a copy of the facts and recheck reachability in
    the same profile/H. The relation stays a supporting relation; it is never an action candidate."""
    base = ctx.facts.base
    member_of = {k: tuple(g for g in v if not (k == member and g == group)) for k, v in base.member_of.items()}
    facts2 = replace(ctx.facts, base=replace(base, member_of=member_of))
    try:
        sliced, _ = build_goal_slice(facts2, ctx.entry, ctx.target, HORIZON)
        distance, _ = bounded_shortest_distance(apply_profile(sliced, ctx.profile), HORIZON)
    except (SpaceExplosion, ValueError, KeyError):
        return 'INCONCLUSIVE'
    return distance is not None


def verify_task(ctx, *, occupancy, remediation_sets, run_pair_search=True):
    """Full verified-choke payload for one task (see API_CONTRACT.json)."""
    started = ctx.clock()
    task = ctx.task
    payload = {'verificationContract': VERIFICATION_CONTRACT, 'verificationMethod': VERIFICATION_METHOD,
               'horizon': HORIZON, 'modelVersion': MODEL_VERSION, 'profile': ctx.profile,
               'environment': 'registered task environment (conservative goal slice + task profile, H = 8) for metrics; '
                              'every unreachable result is proven on the unsliced full model (monotone fixed-point closure, '
                              'or exact bounded BFS within H = 8) and every reachable result by a full-model witness replay',
               'hotspotWarning': HOTSPOT_WARNING, 'setEffectiveCriterion': SET_EFFECTIVE_CRITERION,
               'verifiedStructuralChokes': [], 'highImpactRemediationEdges': [], 'policyHotspotsByMethod': {},
               'verifiedMinimalCutSets': [], 'supportingBottleneckRelations': [], 'inconclusive': [],
               'edges': [], 'remediationSets': [], 'excludedCandidates': []}
    status = task.get('status')
    if status != 'valid':
        payload['baseline'] = {'status': 'ALREADY_GOAL' if status == 'goal_at_start' else 'BASELINE_UNREACHABLE',
                               'taskStatus': status, 'baselineReachable': status == 'goal_at_start'}
        payload['status'] = payload['baseline']['status']
        payload['coverage'] = {'complete': False, 'reason': 'no verification for a task that is not reachable-and-not-at-goal'}
        return payload
    dp = exact.solve(ctx.env)
    baseline = {'status': 'REACHABLE', 'baselineReachable': True, 'dStar': task['d_star'], 'pGoal': dp['p_goal'],
                'value': dp['value'], 'pDetected': dp['p_detected'], 'witness': list(task['witness']),
                'manifestSha256': task['manifest']['sha256']}
    payload['baseline'] = baseline
    eligible, excluded, excluded_counts = enumerate_candidates(ctx.facts, ctx.env.actions_dict, entry=ctx.entry,
                                                               target=ctx.target, profile=ctx.profile)
    payload['excludedCandidates'] = excluded
    hot = {a for occ in occupancy.values() for a, v in occ.items() if v > 0}
    records, rows = {}, []
    for action_id in sorted(eligible, key=lambda a: v3_edge_key(a, ctx.env.actions_dict[a])):
        rec = edge_record(ctx, action_id)
        rec.update(baselineReachable=True, baselineDStar=baseline['dStar'], baselinePGoal=baseline['pGoal'],
                   baselineValue=baseline['value'], verificationMethod=VERIFICATION_METHOD,
                   occupancyByMethod={m: occupancy[m].get(action_id, 0.0) for m in occupancy},
                   usedByPolicies=sorted(m for m in occupancy if occupancy[m].get(action_id, 0.0) > 0))
        try:
            res = counterfactual(ctx, {action_id})
            rec.update(status='VERIFIED', reachableAfter=res['reachableAfter'], dStarAfter=res['dStarAfter'],
                       pGoalAfter=res['pGoalAfter'], deltaPGoal=baseline['pGoal'] - res['pGoalAfter'],
                       valueAfter=res['valueAfter'], deltaValue=baseline['value'] - res['valueAfter'],
                       pDetectedAfter=res['pDetectedAfter'], witnessAfter=res['witnessAfter'],
                       witnessReplay=res['witnessReplay'], fullModelCheck=res['fullModelCheck'],
                       proofMethod=res.get('proofMethod'), verificationLevel=res.get('verificationLevel'))
        except InconclusiveVerification as error:
            rec.update(status='INCONCLUSIVE', reason=str(error), reachableAfter=None)
        except Exception as error:      # never fail open
            rec.update(status='INCONCLUSIVE', reason=f'verifier_exception:{type(error).__name__}', reachableAfter=None)
        rec['classification'] = _classify(rec, baseline, action_id in hot)
        records[action_id] = rec
        rows.append(rec)
    payload['edges'] = rows
    payload['verifiedStructuralChokes'] = [r for r in rows if r['classification'] == VERIFIED]
    payload['highImpactRemediationEdges'] = [r for r in rows if r['classification'] == HIGH_IMPACT]
    payload['inconclusive'] = [{'edgeKey': r['edgeKey'], 'actionId': r['actionId'], 'reason': r.get('reason')}
                               for r in rows if r['classification'] in (INCONCLUSIVE, INCONCLUSIVE_FULL)]
    # policy hotspots: occupancy ranks inside each method; the classification always comes from the verification
    for method, occ in occupancy.items():
        selected = remediation_sets.get(method, [])
        ranked = sorted((a for a, v in occ.items() if v > 0),
                        key=lambda a: (-occ[a], records[a]['edgeKey'] if a in records else a))
        payload['policyHotspotsByMethod'][method] = [
            {'method': METHOD_LABELS.get(method, method), 'methodKey': method, 'rank': i + 1, 'actionId': a,
             'edgeKey': records[a]['edgeKey'] if a in records else None, 'occupancy': occ[a],
             'inRemediationSet': a in selected,
             'verificationClassification': records[a]['classification'] if a in records else 'NOT_A_CANDIDATE',
             'reachableAfter': records[a].get('reachableAfter') if a in records else None,
             'deltaPGoal': records[a].get('deltaPGoal') if a in records else None,
             'deltaValue': records[a].get('deltaValue') if a in records else None}
            for i, a in enumerate(ranked)]
    payload['remediationSets'] = [_set_verification(ctx, m, s, baseline, records) for m, s in remediation_sets.items()]
    # minimal cut sets (size >= 2): from effective remediation sets + exhaustive pair search when affordable
    cuts, pair_scope = {}, 'NOT_RUN'
    for row in payload['remediationSets']:
        sub = row.get('minimalSubset')
        if row.get('setEffective') and sub and len(sub) >= 2:
            cuts.setdefault(frozenset(sub), set()).add('remediation_set:' + row['method'])
    non_choke = [r['actionId'] for r in rows if r['classification'] not in (VERIFIED, INCONCLUSIVE, INCONCLUSIVE_FULL)]
    inconclusive_pairs = []
    if run_pair_search and not payload['inconclusive']:
        if len(non_choke) <= PAIR_SEARCH_LIMIT:
            for i, a in enumerate(non_choke):
                for b in non_choke[i + 1:]:
                    try:
                        if not _reachable(ctx, {a, b}):
                            cuts.setdefault(frozenset((a, b)), set()).add('pair_search')
                    except InconclusiveVerification as error:
                        inconclusive_pairs.append({'edgeIds': sorted((a, b)), 'reason': str(error)})
            pair_scope = ('EXHAUSTIVE_PAIRS_OF_NON_CHOKE_CANDIDATES' if not inconclusive_pairs
                          else f'INCOMPLETE:{len(inconclusive_pairs)}_pairs_inconclusive')
        else:
            pair_scope = f'NOT_RUN_OVER_LIMIT:{len(non_choke)}>{PAIR_SEARCH_LIMIT}'
    cut_rows = []
    for edges, sources in sorted(cuts.items(), key=lambda kv: (len(kv[0]), sorted(records[a]['edgeKey'] for a in kv[0]))):
        try:
            res = counterfactual(ctx, edges)
            minimal = (not res['reachableAfter']) and all(_reachable(ctx, set(edges) - {e}) for e in edges)
            cut_rows.append({'edgeIds': sorted(edges), 'edgeKeys': sorted(records[a]['edgeKey'] for a in edges),
                             'size': len(edges), 'reachableAfter': res['reachableAfter'], 'minimal': minimal,
                             'pGoalAfter': res['pGoalAfter'], 'valueAfter': res['valueAfter'],
                             'deltaPGoal': baseline['pGoal'] - res['pGoalAfter'],
                             'deltaValue': baseline['value'] - res['valueAfter'], 'foundBy': sorted(sources),
                             'fullModelCheck': res['fullModelCheck'], 'proofMethod': res.get('proofMethod'),
                             'verificationLevel': res.get('verificationLevel'), 'minimalityProofLevel': FULL_MODEL_PROVEN,
                             'note': 'each edge alone does not cut the path unless listed as a single-edge choke'})
        except InconclusiveVerification as error:
            cut_rows.append({'edgeIds': sorted(edges), 'status': 'INCONCLUSIVE', 'reason': str(error)})
    payload['verifiedMinimalCutSets'] = [c for c in cut_rows if c.get('minimal') and c.get('reachableAfter') is False]
    payload['inconclusiveCutSets'] = [c for c in cut_rows if c.get('status') == 'INCONCLUSIVE'] + inconclusive_pairs
    # supporting relations over the baseline witness and every replayed bypass witness
    witnesses = [baseline['witness']] + [r['witnessAfter'] for r in rows if r.get('witnessAfter')] + \
                [s['bypassWitness'] for s in payload['remediationSets'] if s.get('bypassWitness')]
    payload['supportingBottleneckRelations'], considered = _supporting_relations(ctx, witnesses, baseline['witness'])
    complete = (not payload['inconclusive'] and not payload['inconclusiveCutSets']
                and all(s.get('status') == 'VERIFIED' for s in payload['remediationSets']))
    reported = payload['verifiedStructuralChokes'] + payload['verifiedMinimalCutSets'] +         [s for s in payload['remediationSets'] if s.get('status') == 'VERIFIED']
    check_counts = {}
    for r in reported + [r for r in rows if r.get('status') == 'VERIFIED' and r not in payload['verifiedStructuralChokes']]:
        check_counts[r.get('fullModelCheck')] = check_counts.get(r.get('fullModelCheck'), 0) + 1
    if any(r.get('verificationLevel') != FULL_MODEL_PROVEN for r in reported):
        raise RuntimeError('a reported result lacks a full-model proof')    # cannot happen: counterfactual raises first
    payload['coverage'] = {
        'candidateUniverse': 'task action registry: every modeled action legal within H = 8 in the registered task environment',
        'totalRegistryActions': len(ctx.env.actions_dict), 'eligible': len(eligible), 'excluded': len(excluded),
        'excludedByReason': excluded_counts, 'verified': sum(1 for r in rows if r['status'] == 'VERIFIED'),
        'inconclusive': len(payload['inconclusive']), 'stopExcluded': True,
        'supportingRelationsExcludedFromCandidates': sum(len(v) for v in ctx.facts.base.member_of.values()),
        'singleEdgeSearch': 'EXHAUSTIVE' if not payload['inconclusive'] else 'INCOMPLETE',
        'pairSearch': pair_scope, 'largerCutSets': 'only from effective remediation sets (not exhaustive)',
        'witnessesConsideredForSupportingRelations': considered, 'complete': complete,
        'counterfactualsRun': len(ctx.cache), 'cacheHits': ctx.cache_hits,
        'fullModelCheckCounts': check_counts,
        'verifiedChokesFullModelProven': sum(1 for r in payload['verifiedStructuralChokes'] if r.get('verificationLevel') == FULL_MODEL_PROVEN),
        'verifiedInCertifiedSliceOnly': 0, 'stateLimitNotChecked': sum(1 for r in payload['inconclusive'] if STATE_LIMIT_NOT_CHECKED in str(r.get('reason'))) +
        sum(1 for r in payload['inconclusiveCutSets'] if STATE_LIMIT_NOT_CHECKED in str(r.get('reason'))),
        'runtimeSeconds': round(ctx.clock() - started, 3)}
    payload['singleEdgeChokeStatus'] = ('INCONCLUSIVE' if payload['inconclusive'] else
                                        'FOUND' if payload['verifiedStructuralChokes'] else 'NO_SINGLE_EDGE_STRUCTURAL_CHOKE')
    payload['status'] = 'VERIFIED' if complete else 'INCONCLUSIVE_TASK'
    return payload


# ---------------------------------------------------------------- builders shared by the demo worker and the 41-task run

def build_context(facts, entry, target, *, dataset_sha256, profile, manifest_seed, **kw):
    """Registered research task (fixed H = 8 builder, unchanged) and its verification context."""
    from rladpath.env.goal_a_v4.mdp import build_research_task, make_env
    task = build_research_task(facts, entry, target, dataset_sha256=dataset_sha256, profile=profile, manifest_seed=manifest_seed)
    env = make_env(facts, entry, target, task) if task['status'] == 'valid' else None
    return VerificationContext(facts, entry, target, task, env, profile=profile, dataset_sha256=dataset_sha256, **kw)


def deterministic_policies(env, dp_choose):
    """DP, Dijkstra (fixed plan, stops at the first failure), Topology Greedy and MyopicGreedyV1, defined exactly as in
    the research analysis / demo modules (orchestration only)."""
    from rladpath.env.goal_a_v3 import baselines
    from rladpath.api.grounded_v4_demo_analysis import MyopicGreedyV1
    path = baselines.shortest_path(env)
    horizon = env.max_steps

    def dijkstra(state):
        if state.failed_actions or path is None:
            return None
        index = horizon - state.ad_state.remaining_steps
        return path[index] if index < len(path) else None
    return {'dp': dp_choose, 'dijkstra': dijkstra, 'topology_greedy': baselines.Greedy(env), 'greedy': MyopicGreedyV1(env)}


def q_policy_from_table(env, table):
    from rladpath.env.goal_a_v3 import training
    view = training.TrainView(env)

    def q_policy(state):
        legal = view.legal_actions(state)
        if not legal:
            return None
        row = table.get(env.decision_key(state), {})
        return min(legal, key=lambda a: (-row.get(a, 0.0), a))
    return q_policy


def top_k_sets(env, occupancy, k=3):
    """The historical remediation proposal of each method: its top-k edges by occupancy (choke.rank_edges, unchanged)."""
    return {m: list(choke.rank_edges(env, occ, k)[0]) for m, occ in occupancy.items()}
