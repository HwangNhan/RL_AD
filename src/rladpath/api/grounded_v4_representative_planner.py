"""Automatic deep-analysis plan from a dataset overview (contract goal-a-v4-structural-planner-v3).

Input: the per-pair structural records of one dataset overview (grounded_v4_structural), the overview scope, topology
features of the verified pairs (grounded_v4_task_profile: routes, branch points, technique types, resource estimate) and a
resource-gate function. Output: an `automatic_deep_analysis_plan` naming at most a few representative pairs for the
per-pair deep analysis (T2 training + exact evaluation, unchanged job API).

What the plan is NOT: a dataset verdict. Each representative is one entry -> target pair; dataset-wide structural claims
come only from the overview aggregate. The planner never reads a Q table, a return, P(goal), a DP value, a reward, a T2
result, an account / domain name or a specific SID. Only verified structural results (single-edge chokes, minimal 2-edge
cut sets) and pre-training topology counts are used; ties are broken by SHA-256 of
`dataset_sha256|entry_sid|target_sid|profile|horizon`, never by display or dictionary order.

Roles
* PRIMARY_CHOKE: when any concluded pair has a verified single-edge choke, the primary is such a pair.
* ADDITIONAL_CHOKE: deterministic greedy set cover of the verified choke remediation groups (CONTROL_GPO and MODIFY_GPO on
  one GPO form one group; their two action proofs stay separate), up to `maxChokeRepresentatives` in total.
* BYPASS_CONTROL: at most one verified pair without a single-edge choke (control case: bypass routes exist). It becomes the
  primary only when no concluded pair has a verified single-edge choke.
* LONGEST_PATH (v3): at most `maxLongestPathRepresentatives` verified pairs whose shortest witness d* is strictly longer than
  that of every representative chosen above, ranked by d*, then by the pre-training topology counts (actions, branch points,
  routes), then the tie-break key. It adds the hardest verified route to the plan once every choke remediation group is
  represented; like the other roles it uses structural evidence only and passes the resource gate.
"""
from __future__ import annotations

import hashlib
import json

PLANNER_CONTRACT = 'goal-a-v4-structural-planner-v3'   # v3: + longest-path representative; v2: rank by DISTINCT affected pairs
PLAN_VERSION = 3
HISTORICAL_PLANNER_CONTRACTS = ('goal-a-v4-structural-planner-v1', 'goal-a-v4-structural-planner-v2')   # stored plans stay readable
DEFAULT_CONFIG = {'maxChokeRepresentatives': 3, 'maxBypassRepresentatives': 1, 'maxLongestPathRepresentatives': 1, 'maxGateChecks': 12}

# pair categories (exactly one per in-scope pair)
GOAL_ALREADY_SATISFIED = 'GOAL_ALREADY_SATISFIED'
WITH_CHOKE = 'VERIFIED_WITH_SINGLE_EDGE_CHOKE'
NO_CHOKE = 'VERIFIED_NO_SINGLE_EDGE_CHOKE'
NO_PATH = 'NO_PATH_WITHIN_H'
INCONCLUSIVE = 'INCONCLUSIVE'
FAILED = 'FAILED'
PENDING = 'PENDING'
CATEGORIES = (GOAL_ALREADY_SATISFIED, WITH_CHOKE, NO_CHOKE, NO_PATH, INCONCLUSIVE, FAILED, PENDING)

PRIMARY_CHOKE, ADDITIONAL_CHOKE, BYPASS_CONTROL, LONGEST_PATH = 'PRIMARY_CHOKE', 'ADDITIONAL_CHOKE', 'BYPASS_CONTROL', 'LONGEST_PATH'
ROLE_LABEL = {PRIMARY_CHOKE: 'Primary choke representative', ADDITIONAL_CHOKE: 'Additional choke representative',
              BYPASS_CONTROL: 'Bypass control representative', LONGEST_PATH: 'Longest-path representative'}
BYPASS_NOTE = 'Control case: no verified single-edge choke; bypass routes exist'
COMPLETE_PLAN, PARTIAL_PLAN = 'COMPLETE_SCOPE_PLAN', 'PARTIAL_COVERAGE_PLAN'
NO_REPRESENTATIVE = 'NO_REPRESENTATIVE'
PAIR_SCOPE_NOTE = ('This deep-analysis result applies to this entry → target pair. '
                   'Dataset-wide structural claims come from the dataset overview.')
from .grounded_v4_resource_gate import OK as GATE_OK  # noqa: E402  'RESOURCE_OK'


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':'), default=str).encode('utf8')).hexdigest()


def tie_break_key(dataset_sha256, entry, target, profile, horizon):
    return hashlib.sha256(f'{dataset_sha256}|{entry}|{target}|{profile}|{horizon}'.encode('utf8')).hexdigest()


def categorize(record):
    """Category of one stored structural record (None = not processed yet). A PARTIAL record (verification stopped by a
    budget) is not concluded and is reported as INCONCLUSIVE; it is never merged with 'no single-edge choke'."""
    if not record:
        return PENDING
    status = record.get('status')
    if status == 'GOAL_ALREADY_SATISFIED':
        return GOAL_ALREADY_SATISFIED
    if status == 'NO_PATH_WITHIN_HORIZON':
        return NO_PATH
    if status == 'VERIFIED':
        return WITH_CHOKE if record.get('chokes') else NO_CHOKE
    if status in ('INCONCLUSIVE', 'PARTIAL'):
        return INCONCLUSIVE
    return FAILED


def _int(value):
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0


def topology_features(profile):
    """Pre-training topology counts of one pair from its task profile (None when unavailable)."""
    p = profile or {}
    available = p.get('status') == 'reachable'
    return {'available': available,
            'techniqueTypeCount': _int(p.get('techniqueTypeCount')) if available else 0,
            'branchPointCount': _int(p.get('branchPointCount', p.get('decisionPoints'))) if available else 0,
            'representativeRouteCount': _int(p.get('routeCount')) if available else 0,
            'bypassRouteCount': _int(p.get('bypassRoutes')) if available else 0,
            'distinctFirstActionCount': _int(p.get('distinctFirstActionCount')) if available else 0,
            'estimatedStateCount': _int(p.get('estimatedStateCount')) if available else 0,
            'estimatedActionCount': _int(p.get('estimatedActionCount')) if available else 0,
            'countsAreLowerBounds': bool(p.get('countsAreLowerBounds')) if available else False}


def _choke_view(c):
    keep = ('actionType', 'sourceSid', 'sourceName', 'targetSid', 'targetName', 'relation', 'semanticIdentity', 'remediationGroup', 'proof')
    return {k: c.get(k) for k in keep}


def _candidate(pair, record, features, aggregate_index, *, dataset_sha256, profile, horizon):
    chokes = [_choke_view(c) for c in record.get('chokes') or []]
    groups = sorted({c['remediationGroup'] for c in chokes})
    sets = [aggregate_index.get(c['semanticIdentity'], frozenset()) for c in chokes]
    distinct = len(frozenset().union(*sets)) if sets else 0      # pairs blocked by at least one of the pair's chokes
    incidences = sum(len(x) for x in sets)                        # choke proof x affected pair (provenance only)
    return {'entry': pair['entry'], 'entryName': pair.get('entryName'), 'target': pair['target'], 'targetName': pair.get('targetName'),
            'category': categorize(record), 'dStar': record.get('dStar'), 'chokes': chokes, 'remediationGroups': groups,
            'chokeIdentities': sorted(c['semanticIdentity'] for c in chokes), 'affectedDistinctPairCount': distinct,
            'chokePairProofIncidences': incidences,
            'minimalCutSetCount': len(record.get('minimalCutSets') or []),
            'bypassWitnessCount': len(record.get('bypassWitnesses') or []),
            'features': topology_features(features),
            'tieBreakKey': tie_break_key(dataset_sha256, pair['entry'], pair['target'], profile, horizon)}


def choke_rank(c, covered):
    """Rank key of a choke candidate (smaller = better). `covered` = remediation groups already represented."""
    f = c['features']
    new = len(set(c['remediationGroups']) - covered)
    return (-new, -c['affectedDistinctPairCount'], -f['techniqueTypeCount'], -f['branchPointCount'], -f['representativeRouteCount'],
            -f['bypassRouteCount'], -int((c['dStar'] or 0) > 1), f['estimatedStateCount'], f['estimatedActionCount'], c['tieBreakKey'])


def bypass_rank(c):
    f = c['features']
    return (-int(c['minimalCutSetCount'] > 0), -f['distinctFirstActionCount'], -f['bypassRouteCount'], -f['techniqueTypeCount'],
            -f['branchPointCount'], c['tieBreakKey'])


CHOKE_RANK_COMPONENTS = ('newRemediationGroups (more first)', 'affectedDistinctPairCount (more first)', 'techniqueTypeCount (more first)',
                         'branchPointCount (more first)', 'representativeRouteCount (more first)', 'bypassRouteCount (more first)',
                         'dStarGreaterThanOne (true first)', 'estimatedStateCount (fewer first)', 'estimatedActionCount (fewer first)',
                         'tieBreakKey (ascending)')
BYPASS_RANK_COMPONENTS = ('hasMinimalCutSet (true first)', 'distinctFirstActionCount (more first)', 'bypassRouteCount (more first)',
                          'techniqueTypeCount (more first)', 'branchPointCount (more first)', 'tieBreakKey (ascending)')


def longest_rank(c):
    f = c['features']
    return (-(c['dStar'] or 0), -f['estimatedActionCount'], -f['branchPointCount'], -f['representativeRouteCount'], c['tieBreakKey'])


LONGEST_RANK_COMPONENTS = ('dStar (more first)', 'estimatedActionCount (more first)', 'branchPointCount (more first)',
                           'representativeRouteCount (more first)', 'tieBreakKey (ascending)')


def _components(names, key):
    flip = ('(more first)', '(true first)')
    return [{'criterion': n, 'value': -v if isinstance(v, int) and any(s in n for s in flip) else v}
            for n, v in zip(names, key)]


def _reasons(c, role, new_groups, covered_before):
    f = c['features']
    out = []
    if role == LONGEST_PATH:
        out.append(f"longest verified route among the concluded pairs: d* = {c['dStar']}, longer than every other representative "
                   f"(d* ≤ {covered_before})")
        out.append(f"{len(c['chokes'])} verified single-edge choke(s); {c['minimalCutSetCount']} verified minimal two-edge cut set(s)")
    elif role == BYPASS_CONTROL:
        out.append(BYPASS_NOTE)
        out.append(f"{c['minimalCutSetCount']} verified minimal two-edge cut set(s); {c['bypassWitnessCount']} verified bypass witness(es)")
        out.append(f"{f['distinctFirstActionCount']} distinct first action(s), {f['bypassRouteCount']} bypass route(s)")
    else:
        out.append(f"{len(c['chokes'])} verified single-edge choke(s) in {len(c['remediationGroups'])} remediation group(s); "
                   f"{len(new_groups)} newly represented remediation group(s)" + (' (others already represented by earlier representatives)' if covered_before and len(new_groups) < len(c['remediationGroups']) else ''))
        out.append(f"{c['affectedDistinctPairCount']} distinct pairs affected; {c['chokePairProofIncidences']} choke–pair proof incidences "
                   f"across {len(c['chokes'])} separate action proof(s)")
    out.append(f"{f['techniqueTypeCount']} technique type(s), {f['branchPointCount']} branch point(s), "
               f"{f['representativeRouteCount']} representative route(s), d* = {c['dStar']}")
    if not f['available']:
        out.append('topology profile unavailable: topology counts are 0 for ranking')
    elif f['countsAreLowerBounds']:
        out.append('topology counts are lower bounds (exploration budget reached)')
    return out


def _gate_view(g):
    if not g:
        return None
    keys = ('status', 'trainable', 'stage', 'observedStates', 'observedStatesLowerBound', 'observedActions', 'stateLimit', 'actionLimit')
    return {k: g.get(k) for k in keys if k in g}


def _passes(g):
    return bool(g) and g.get('status') == GATE_OK and bool(g.get('trainable'))


def _rep(c, role, rank_names, key, reasons, gate, order):
    return {'order': order, 'role': role, 'roleLabel': ROLE_LABEL[role], 'entry': c['entry'], 'entryName': c['entryName'],
            'target': c['target'], 'targetName': c['targetName'], 'category': c['category'], 'dStar': c['dStar'],
            'chokes': c['chokes'], 'remediationGroups': c['remediationGroups'], 'minimalCutSetCount': c['minimalCutSetCount'],
            'bypassWitnessCount': c['bypassWitnessCount'], 'features': c['features'], 'reasons': reasons,
            'affectedDistinctPairCount': c['affectedDistinctPairCount'], 'chokePairProofIncidences': c['chokePairProofIncidences'],
            'rankComponents': _components(rank_names, key), 'tieBreakKey': c['tieBreakKey'], 'resourceGate': _gate_view(gate),
            'note': BYPASS_NOTE if role == BYPASS_CONTROL else None, 'scopeNote': PAIR_SCOPE_NOTE}


def build_plan(*, dataset_sha256, overview_id, scope, records, aggregate, features, gate, config=None, created_at=None):
    """`records`: (entry, target) -> stored structural record or None. `features`: (entry, target) -> task profile (verified
    pairs). `gate(entry, target)` -> resource-gate decision. Deterministic: same inputs -> same plan (createdAt aside)."""
    config = {**DEFAULT_CONFIG, **(config or {})}
    profile, horizon = scope.get('profile'), scope.get('horizon')
    pairs = scope.get('pairs') or []
    counts = {k: 0 for k in CATEGORIES}
    # affected-pair SET of every verified choke identity, from the aggregate's real pair lists (not from pairCount)
    identity_pairs = {c['semanticIdentity']: frozenset((q['entry'], q['target']) for q in c.get('pairs') or [])
                      for c in aggregate.get('chokes') or []}
    choke_c, bypass_c = [], []
    for p in pairs:
        r = records.get((p['entry'], p['target']))
        cat = categorize(r)
        counts[cat] += 1
        if cat in (WITH_CHOKE, NO_CHOKE) and (r.get('dStar') or 0) >= 1:
            c = _candidate(p, r, features.get((p['entry'], p['target'])), identity_pairs,
                           dataset_sha256=dataset_sha256, profile=profile, horizon=horizon)
            (choke_c if cat == WITH_CHOKE else bypass_c).append(c)
    coverage = aggregate.get('coverage') or {}
    complete = bool(coverage.get('complete'))
    universe = sorted({g for c in choke_c for g in c['remediationGroups']})
    group_identities = {}
    for c in choke_c:
        for ch in c['chokes']:
            group_identities.setdefault(ch['remediationGroup'], {})[ch['semanticIdentity']] = ch
    checks, gates, rejected = [0], {}, []

    def check(c):
        k = (c['entry'], c['target'])
        if k not in gates:
            if checks[0] >= config['maxGateChecks']:
                return None
            checks[0] += 1
            gates[k] = gate(c['entry'], c['target'])
            if not _passes(gates[k]):
                rejected.append({'entry': c['entry'], 'entryName': c['entryName'], 'target': c['target'], 'targetName': c['targetName'],
                                 'category': c['category'], 'resourceGate': _gate_view(gates[k]),
                                 'reason': 'resource gate not passed (' + str(gates[k].get('status')) + ', ' + str(gates[k].get('stage')) + ')'})
        return gates[k]

    reps, covered, chosen, gate_budget_hit = [], set(), set(), False
    while len(reps) < config['maxChokeRepresentatives'] and set(universe) - covered:
        pool = sorted((c for c in choke_c if (c['entry'], c['target']) not in chosen and set(c['remediationGroups']) - covered
                       and not ((c['entry'], c['target']) in gates and not _passes(gates[(c['entry'], c['target'])]))),
                      key=lambda c: choke_rank(c, covered))
        pick = None
        for c in pool:
            g = check(c)
            if g is None:
                gate_budget_hit = True
                break
            if _passes(g):
                pick = (c, g)
                break
        if pick is None:
            break
        c, g = pick
        new = sorted(set(c['remediationGroups']) - covered)
        role = PRIMARY_CHOKE if not reps else ADDITIONAL_CHOKE
        reps.append(_rep(c, role, CHOKE_RANK_COMPONENTS, choke_rank(c, covered), _reasons(c, role, new, bool(covered)), g, len(reps) + 1))
        reps[-1]['newlyRepresentedGroups'] = new
        covered |= set(c['remediationGroups'])
        chosen.add((c['entry'], c['target']))
    bypass = []
    if config['maxBypassRepresentatives'] > 0:
        for c in sorted(bypass_c, key=bypass_rank):
            g = check(c)
            if g is None:
                gate_budget_hit = True
                break
            if _passes(g):
                role = BYPASS_CONTROL
                bypass.append(_rep(c, role, BYPASS_RANK_COMPONENTS, bypass_rank(c), _reasons(c, role, [], False), g, len(reps) + 1))
                if len(bypass) >= config['maxBypassRepresentatives']:
                    break
    longest = []
    if config.get('maxLongestPathRepresentatives', 0) > 0:
        taken = chosen | {(r['entry'], r['target']) for r in bypass}
        shortest_cover = max([r['dStar'] or 0 for r in reps + bypass] or [0])
        pool = sorted((c for c in choke_c + bypass_c if (c['entry'], c['target']) not in taken and (c['dStar'] or 0) > shortest_cover),
                      key=longest_rank)
        for c in pool:
            g = check(c)
            if g is None:
                gate_budget_hit = True
                break
            if _passes(g):
                role = LONGEST_PATH
                longest.append(_rep(c, role, LONGEST_RANK_COMPONENTS, longest_rank(c), _reasons(c, role, [], shortest_cover), g, 0))
                if len(longest) >= config['maxLongestPathRepresentatives']:
                    break
    representatives = reps + bypass + longest
    for i, r in enumerate(representatives, 1):
        r['order'] = i
    if reps:
        primary_kind = PRIMARY_CHOKE
    elif bypass:
        primary_kind = BYPASS_CONTROL
    else:
        primary_kind = None
    not_represented = [{'remediationGroup': g, 'identities': sorted(group_identities[g]),
                        'actions': [group_identities[g][i] for i in sorted(group_identities[g])],
                        'pairCount': len({(c['entry'], c['target']) for c in choke_c if g in c['remediationGroups']})}
                       for g in universe if g not in covered]
    # best-ranked candidate per group (for "Open representative" in the choke table; no gate check implied)
    group_best = {}
    for g in universe:
        holders = [c for c in choke_c if g in c['remediationGroups']]
        best = min(holders, key=lambda c: choke_rank(c, set()))
        rep = next((r for r in reps if g in r['remediationGroups']), None)
        group_best[g] = {'entry': (rep or best)['entry'], 'entryName': (rep or best)['entryName'], 'target': (rep or best)['target'],
                         'targetName': (rep or best)['targetName'], 'inPlan': rep is not None}
    if representatives:
        status = COMPLETE_PLAN if complete else PARTIAL_PLAN
    else:
        status = NO_REPRESENTATIVE
    explanation = []
    if not complete:
        explanation.append('Partial coverage: this is a provisional plan built from the concluded pairs only; it is not a complete '
                           'representation of the dataset and no dataset-wide statement is made about the pairs not concluded.')
    if primary_kind == BYPASS_CONTROL:
        explanation.append('No verified single-edge choke was found among the concluded pairs' +
                           (' of the scope' if complete else ' (coverage incomplete, so this does not mean the dataset has none)') +
                           '; the primary representative is a bypass control case.')
    if not representatives:
        if counts[WITH_CHOKE] + counts[NO_CHOKE] == 0:
            explanation.append('No concluded pair needs escalation within H: there is no pair to deep-analyse.' if complete else
                               'No concluded pair needs escalation yet; coverage is incomplete.')
        else:
            explanation.append('No verified pair passed the resource gate within the planner limits.')
    if not_represented:
        explanation.append(f'{len(not_represented)} choke remediation group(s) are not represented because of the limit of '
                           f"{config['maxChokeRepresentatives']} choke representative(s) or the resource gate.")
    body = {
        'planContract': PLANNER_CONTRACT, 'planVersion': PLAN_VERSION, 'datasetSha256': dataset_sha256, 'overviewId': overview_id,
        'overviewFingerprint': digest(aggregate), 'scopeFingerprint': digest(scope), 'profile': profile, 'horizon': horizon,
        'coverageComplete': complete, 'status': status, 'primaryKind': primary_kind,
        'counts': {'pairsInScope': len(pairs), 'concludedPairs': coverage.get('concludedPairs', 0),
                   'notConcluded': counts[PENDING] + counts[INCONCLUSIVE] + counts[FAILED], 'pending': counts[PENDING],
                   'inconclusive': counts[INCONCLUSIVE], 'failed': counts[FAILED], 'categories': counts,
                   'chokeCandidates': len(choke_c), 'bypassCandidates': len(bypass_c), 'candidateCount': len(choke_c) + len(bypass_c),
                   'chokeRemediationGroups': len(universe), 'estimatedDeepAnalysisRuns': len(representatives)},
        'representatives': representatives,
        'representedChokeIdentities': sorted({i for r in reps for i in (ch['semanticIdentity'] for ch in r['chokes'])}),
        'representedRemediationGroups': sorted(covered), 'notRepresentedGroups': not_represented,
        'groupRepresentatives': group_best, 'rejectedByResourceGate': rejected,
        'gateChecks': checks[0], 'gateCheckLimitReached': gate_budget_hit,
        'plannerConfiguration': config, 'chokeRankComponents': list(CHOKE_RANK_COMPONENTS),
        'bypassRankComponents': list(BYPASS_RANK_COMPONENTS), 'longestPathRankComponents': list(LONGEST_RANK_COMPONENTS),
        'tieBreakRule': 'sha256(dataset_sha256|entry_sid|target_sid|profile|horizon), ascending',
        'explanation': explanation, 'scopeNote': PAIR_SCOPE_NOTE,
        'usesQTableOrOutcomes': False, 'usesNames': False}
    body['planId'] = digest(body)[:32]
    body['createdAt'] = created_at
    return body
