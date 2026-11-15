"""Structural-only verification of one Goal A V4 entry -> target pair (contract goal-a-v4-structural-pair-v1).

Orchestration only. It lives outside ``env.goal_a_v4`` and does not modify the locked verifier
(``goal_a_v4_verified_choke``): it calls the same primitives (goal slice with a blocked set, task profile, bounded BFS,
witness replay on the unsliced full model, monotone fixed-point closure / bounded full-model BFS). It never trains, never
runs exact DP, never reads a reward, a probability, a Q table or a policy occupancy, and reports no expected return or
P(goal).

Definitions (same as goal-a-v4-verified-choke-v1, H = 8, FULL_PROFILE by default):
* single-edge choke of the pair: blocking that modeled action alone makes Goal A unreachable within H; every
  "unreachable" carries a full-model proof, every "reachable" a witness replayed on the full model with the block.
* minimal two-edge cut set: blocking both makes Goal A unreachable while each alone does not ("minimal", not "minimum").

Search scope (why testing only witness actions is complete):
* If an action is not on the shortest witness W, blocking it leaves W executable (blocking only removes that action), so
  every single-edge choke lies on W. Testing every eligible action of W is therefore an exhaustive single-edge search.
* A two-edge cut {a, b} must hit W, say a in W. After blocking a the search returns a bypass witness W_a that avoids a;
  the cut must hit W_a too, so b is in W_a. Testing {a, b} for every non-choke a in W and every b in W_a is therefore an
  exhaustive search of minimal two-edge cut sets. Larger cut sets are not searched (reported as such).
The completeness statements hold only when every counterfactual of the search was conclusive; otherwise the pair is
PARTIAL and lists what was not concluded. Budgets are operational limits, never scientific claims.
"""
from __future__ import annotations

import hashlib
import json
import time

from rladpath.env.goal_a_v3.adapter import v3_edge_key
from rladpath.env.goal_a_v3.model import SpaceExplosion, universe
from rladpath.env.goal_a_v4.mdp import shortest_witness
from rladpath.env.goal_a_v4.model import MODEL_VERSION
from rladpath.env.goal_a_v4.slice import build_goal_slice, replay_full_witness
from rladpath.env.goal_a_v4.task_profiles import FULL_PROFILE, apply_profile

from . import goal_a_v4_verified_choke as vc

STRUCTURAL_CONTRACT = 'goal-a-v4-structural-pair-v1'
HORIZON = 8
DEFAULT_BUDGET = {
    'budgetVersion': 'structural-pair-budget-v1',
    'searchStateLimit': 50_000,        # bounded BFS of one (blocked) goal slice
    'fullModelStateLimit': vc.FULL_MODEL_STATE_LIMIT,
    'maxCounterfactuals': 200,         # per pair
    'maxSeconds': 60.0,                # per pair, checked between counterfactuals
    'registryStateLimit': 20_000,      # informational candidate-registry count only
}
# pair status
GOAL_SATISFIED = 'GOAL_ALREADY_SATISFIED'
NO_PATH = 'NO_PATH_WITHIN_HORIZON'
INCONCLUSIVE = 'INCONCLUSIVE'          # the survey itself did not conclude (state limit, slice failure, replay failure)
VERIFIED = 'VERIFIED'                  # reachable and every search below concluded
PARTIAL = 'PARTIAL'                    # reachable, but part of the structural search did not conclude
PAIR_STATUSES = (GOAL_SATISFIED, NO_PATH, INCONCLUSIVE, VERIFIED, PARTIAL)
_GPO_TYPES = ('CONTROL_GPO', 'MODIFY_GPO', 'GPO_APPLY_HOST')


class _OutOfBudget(Exception):
    pass


def _digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':'), default=str).encode('utf8')).hexdigest()


def semantic_identity(action):
    """Cross-task identity of a modeled action: every field except the task-local id (type, source, target, capability,
    permission holder, member, GPO scope ...). A Kerberoast from two different entries has two different sources and is
    therefore two identities."""
    return _digest({k: v for k, v in action.items() if k != 'id'})


def remediation_group(action):
    """Simulator actions on the same GPO (taking control of it, then modifying it) are steps of one GPO, not two
    independent ACLs; they share this group. Other actions are their own group."""
    if action.get('type') in _GPO_TYPES:
        gpo = action.get('gpo') or (action.get('target') if action.get('type') in ('CONTROL_GPO', 'MODIFY_GPO') else action.get('source'))
        return 'GPO:' + str(gpo)
    return 'ACTION:' + semantic_identity(action)


class _Pair:
    def __init__(self, facts, entry, target, profile, budget, clock, cancel):
        self.facts, self.entry, self.target, self.profile = facts, entry, target, profile
        self.budget, self.clock, self.cancel = budget, clock, cancel
        self.started = clock()
        self.counterfactuals = 0
        self.cache = {}
        self.actions = {}
        # the locked verifier's context provides the full-model proof primitives (no environment, no DP)
        self.ctx = vc.VerificationContext(facts, entry, target, {'status': 'structural_only'}, None, profile=profile,
                                          full_model_state_limit=budget['fullModelStateLimit'])

    def check(self):
        if self.cancel is not None and self.cancel():
            raise _OutOfBudget('cancelled')
        if self.clock() - self.started > self.budget['maxSeconds']:
            raise _OutOfBudget('time_budget_exhausted')
        if self.counterfactuals >= self.budget['maxCounterfactuals']:
            raise _OutOfBudget('counterfactual_budget_exhausted')

    def base(self, blocked):
        sliced, _ = build_goal_slice(self.facts, self.entry, self.target, HORIZON, removed=frozenset(blocked))
        return apply_profile(sliced, self.profile)

    def learn(self, base):
        """Action records are generated during the search; keep every one seen (ids are stable across blocked sets)."""
        self.actions.update(base.actions_dict)

    def counterfactual(self, blocked):
        """Reachability within H after blocking exactly `blocked`, with a full-model proof either way. Raises
        vc.InconclusiveVerification (never fail-open) or _OutOfBudget."""
        blocked = frozenset(blocked)
        if blocked in self.cache:
            return self.cache[blocked]
        self.check()
        self.counterfactuals += 1
        try:
            base = self.base(blocked)
            witness, _ = shortest_witness(base, HORIZON, max_states=self.budget['searchStateLimit'])
            self.learn(base)
        except SpaceExplosion as error:
            raise vc.InconclusiveVerification('reachability_state_limit') from error
        except (RuntimeError, ValueError) as error:
            raise vc.InconclusiveVerification('slice_build_failed') from error
        if witness is not None:
            if set(witness) & blocked:
                raise vc.InconclusiveVerification('witness_uses_blocked_edge')
            if not vc._replay(self.ctx, witness, blocked):
                raise vc.InconclusiveVerification('witness_replay_failed')
            out = {'reachableAfter': True, 'witnessAfter': list(witness), 'dStarAfter': len(witness),
                   'proof': vc.FULL_MODEL_WITNESS_REPLAYED}
        else:
            check = vc._full_model_check(self.ctx, blocked)
            if check['fullModelCheck'] == vc.FULL_MODEL_PATH_FOUND:
                raise vc.InconclusiveVerification('slice_and_full_model_disagree')
            if check['fullModelCheck'] != vc.FULL_MODEL_UNREACHABLE:
                raise vc.InconclusiveVerification(f"{vc.INCONCLUSIVE_FULL}:{check['fullModelCheck']}")
            out = {'reachableAfter': False, 'witnessAfter': None, 'dStarAfter': None, 'proof': vc.FULL_MODEL_UNREACHABLE,
                   'proofMethod': check.get('proofMethod')}
        self.cache[blocked] = out
        return out

    def view(self, action_id):
        a = self.actions[action_id]
        names, types = self.facts.base.names, self.facts.base.types
        src, tgt = a.get('source'), a.get('target')
        return {'actionId': action_id, 'edgeKey': v3_edge_key(action_id, a), 'actionType': a.get('type'),
                'sourceSid': src, 'sourceName': names.get(src) or src, 'sourceType': types.get(src, 'Unknown'),
                'targetSid': tgt, 'targetName': names.get(tgt) or tgt, 'targetType': types.get(tgt, 'Unknown'),
                'relation': a.get('capability'), 'permissionHolder': a.get('permission_holder'),
                'member': a.get('member'), 'semanticIdentity': semantic_identity(a), 'remediationGroup': remediation_group(a)}


def _registry(pair, base):
    """Informational: size of the task's action registry (the locked verifier's candidate universe) when it is small
    enough to enumerate. Not needed for the structural search (see module docstring)."""
    try:
        actions, states = universe(base, HORIZON, max_states=pair.budget['registryStateLimit'])
    except SpaceExplosion:
        return {'status': 'not_enumerated_over_budget', 'stateLimit': pair.budget['registryStateLimit']}
    registry = {a: base.actions_dict[a] for a in actions if a in base.actions_dict}
    eligible, excluded, counts = vc.enumerate_candidates(pair.facts, registry, entry=pair.entry, target=pair.target,
                                                         profile=pair.profile)
    return {'status': 'enumerated', 'registryActions': len(registry), 'eligibleCandidates': len(eligible),
            'excludedByReason': counts, 'universeStates': states}


def pair_identity(*, dataset_sha256, entry, target, profile=FULL_PROFILE, horizon=HORIZON, model_digest=None):
    """Identity of a per-pair structural result (budget excluded: see `reusable`)."""
    return _digest({'contract': STRUCTURAL_CONTRACT, 'dataset_sha256': dataset_sha256, 'entry': entry, 'target': target,
                    'profile': profile, 'horizon': horizon, 'model_version': MODEL_VERSION, 'model_digest': model_digest})


def reusable(record, budget):
    """A stored per-pair result may be reused for a run with `budget` when it is conclusive (budget-independent) or when
    it was computed with a budget at least as large in every dimension. A timeout / state limit is never taken as an
    unreachability result, and a low-budget run never blocks a later higher-budget run."""
    if record.get('structuralContract') != STRUCTURAL_CONTRACT:
        return False
    if record.get('status') in (VERIFIED, GOAL_SATISFIED, NO_PATH):
        return True
    used = record.get('budget') or {}
    keys = ('searchStateLimit', 'fullModelStateLimit', 'maxCounterfactuals', 'maxSeconds')
    return all(isinstance(used.get(k), (int, float)) and used[k] >= budget[k] for k in keys)


def verify_pair(facts, entry, target, *, profile=FULL_PROFILE, budget=None, clock=time.monotonic, cancel=None):
    """Survey + structural verification of one pair. Never raises for data / budget problems: they become statuses."""
    budget = {**DEFAULT_BUDGET, **(budget or {})}
    names = facts.base.names
    record = {'structuralContract': STRUCTURAL_CONTRACT, 'modelVersion': MODEL_VERSION, 'horizon': HORIZON, 'profile': profile,
              'entry': entry, 'entryName': names.get(entry) or entry, 'target': target, 'targetName': names.get(target) or target,
              'budget': budget, 'usesPolicyOrOutcomes': False, 'expectedReturnComputed': False,
              'witness': None, 'dStar': None, 'chokes': [], 'bypassWitnesses': [], 'minimalCutSets': [], 'inconclusive': []}
    pair = _Pair(facts, entry, target, profile, budget, clock, cancel)

    def finish(status, reason, **extra):
        record.update(extra, status=status, reasonCode=reason, counterfactuals=pair.counterfactuals,
                      seconds=round(max(0.0, clock() - pair.started), 3))
        return record

    # 1. survey: shortest witness within H on the profiled goal slice
    try:
        base = pair.base(frozenset())
        witness, searched = shortest_witness(base, HORIZON, max_states=budget['searchStateLimit'])
        pair.learn(base)
    except SpaceExplosion:
        return finish(INCONCLUSIVE, 'state_limit_exceeded', searchedStates=budget['searchStateLimit'])
    except (RuntimeError, ValueError) as error:
        return finish(INCONCLUSIVE, 'slice_build_failed', message=str(error)[:200])
    if witness is None:
        return finish(NO_PATH, 'search_completed_without_witness', searchedStates=searched)
    if len(witness) == 0:
        return finish(GOAL_SATISFIED, 'goal_holds_in_initial_state', dStar=0, searchedStates=searched)
    try:
        replay_full_witness(facts, entry, target, HORIZON, witness)
    except ValueError:
        return finish(INCONCLUSIVE, 'witness_replay_failed', searchedStates=searched)
    record.update(witness=[pair.view(a) for a in witness], dStar=len(witness), searchedStates=searched)

    # 2. single-edge search on the eligible witness actions (exhaustive, see module docstring)
    eligible, excluded, _ = vc.enumerate_candidates(facts, {a: base.actions_dict[a] for a in witness}, entry=entry,
                                                    target=target, profile=profile)
    single = 'COMPLETE'
    non_choke, stop_reason = [], None
    for a in eligible:
        try:
            res = pair.counterfactual({a})
        except vc.InconclusiveVerification as error:
            record['inconclusive'].append({'blocked': [a], 'reason': str(error)})
            single = 'INCOMPLETE'
            continue
        except _OutOfBudget as error:
            stop_reason, single = str(error), 'INCOMPLETE'
            break
        if res['reachableAfter']:
            non_choke.append(a)
            record['bypassWitnesses'].append({'blocked': pair.view(a),
                                              'bypassWitness': [pair.view(x) for x in res['witnessAfter']],
                                              'dStarAfter': res['dStarAfter'], 'proof': res['proof']})
        else:
            record['chokes'].append({**pair.view(a), 'proof': res['proof'], 'proofMethod': res.get('proofMethod')})

    # 3. minimal two-edge cut sets: a in W (non-choke), b in W_a
    pairs_status = 'NOT_RUN' if stop_reason else 'COMPLETE'
    cuts = {}
    if not stop_reason:
        eligible_set = set(eligible)
        for a in non_choke:
            if stop_reason:
                break
            bypass = pair.cache[frozenset({a})]['witnessAfter']
            more, _, _ = vc.enumerate_candidates(facts, {b: pair.actions[b] for b in bypass}, entry=entry, target=target,
                                                 profile=profile)
            for b in more:
                if b == a or b in eligible_set and b not in non_choke:      # b is a single-edge choke: not minimal
                    continue
                key = frozenset({a, b})
                if key in cuts:
                    continue
                try:
                    both = pair.counterfactual(key)
                    if both['reachableAfter']:
                        continue
                    alone = pair.counterfactual({b})
                except vc.InconclusiveVerification as error:
                    record['inconclusive'].append({'blocked': sorted(key), 'reason': str(error)})
                    pairs_status = 'INCOMPLETE'
                    continue
                except _OutOfBudget as error:
                    stop_reason, pairs_status = str(error), 'INCOMPLETE'
                    break
                if alone['reachableAfter']:      # {a} is reachable by construction (a is not a choke)
                    cuts[key] = {'edges': sorted((pair.view(x) for x in key), key=lambda v: v['edgeKey']), 'size': 2,
                                 'minimal': True, 'proof': both['proof'], 'proofMethod': both.get('proofMethod')}
    record['minimalCutSets'] = sorted(cuts.values(), key=lambda c: [e['edgeKey'] for e in c['edges']])
    complete = single == 'COMPLETE' and pairs_status == 'COMPLETE' and not stop_reason
    record['coverage'] = {
        'method': 'witness_restricted_exact_counterfactuals', 'witnessActions': len(witness),
        'eligibleWitnessActions': len(eligible), 'excludedWitnessActions': [{'actionId': x['actionId'], 'reason': x['reason']} for x in excluded],
        'singleEdgeSearch': single, 'twoEdgeCutSearch': pairs_status, 'largerCutSets': 'not searched',
        'stopReason': stop_reason, 'complete': complete,
        'candidateRegistry': _registry(pair, base),
        'scopeNote': ('single-edge chokes must lie on the shortest witness and every minimal two-edge cut has one edge on the '
                      'witness and the other on the bypass witness found after blocking it; both searches are exhaustive '
                      'when complete is true')}
    record['singleEdgeChokeStatus'] = ('FOUND' if record['chokes'] else
                                       'NO_SINGLE_EDGE_CHOKE' if single == 'COMPLETE' else 'NOT_CONCLUDED')
    return finish(VERIFIED if complete else PARTIAL, 'structural_search_complete' if complete else (stop_reason or 'inconclusive_counterfactuals'))
