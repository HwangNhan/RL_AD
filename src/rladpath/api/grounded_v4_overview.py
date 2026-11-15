"""Automatic dataset overview for Goal A V4 uploads (contract goal-a-v4-dataset-overview-v1).

Automatic used to pick ONE entry -> target pair by topology and analyse it, which read as a verdict on the whole dataset.
This module replaces that with: scope -> survey + structural verification of every in-scope pair (bounded, resumable)
-> a scoped dataset-level aggregate. It never trains, never runs DP and never chooses pairs by an outcome; T2 training
stays a per-pair action the user starts explicitly (existing job API).

Scope (published with every overview):
* entries: accounts accepted by the locked model (`entry_problem`: enabled User or Computer). No account is excluded by
  its name or role (collector, admin, service ...). The user may restrict entries / targets by id or entry type; that
  restriction is recorded as a user-chosen scope.
* targets: Domain Admins groups accepted by the model (`target_problem`: RID 512 with a matching domain SID).
* pairs: same-domain pairs only (the model's rule). Cross-domain pairs are counted as not analysed.
* processing order: round-robin over targets, entries of each target in a fixed hash order of (dataset, entry SID).
  Deterministic, independent of any outcome, and spread over the SID space, so a budget cut does not silently cover only
  the low SIDs; the order rule and the processed / pending pairs are reported.

Dataset-level statements are scoped: a "common blocker" is only claimed when every in-scope pair was concluded and the
action is a verified single-edge choke of every pair that needs escalation; otherwise at most "blocks every checked pair".
"""
from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path

from rladpath.env.goal_a_v3.model import entry_problem, target_problem
from rladpath.env.goal_a_v4.model import MODEL_VERSION
from rladpath.env.goal_a_v4.task_profiles import FULL_PROFILE

from . import grounded_v4_structural as st

OVERVIEW_CONTRACT = 'goal-a-v4-dataset-overview-v1'
AGGREGATION_CONTRACT = 'goal-a-v4-overview-aggregation-v1'
ORDER_RULE = 'round_robin_over_targets; entries per target in sha256(dataset_sha256|entry_sid) order'
HORIZON = st.HORIZON
DEFAULT_RUN_BUDGET = {'maxPairs': 500, 'maxSeconds': 1500.0}
ENTRY_TYPES = ('User', 'Computer')
# overall run states
QUEUED, RUNNING, COMPLETED, PARTIAL, CANCELLED, FAILED = 'queued', 'running', 'completed', 'partial', 'cancelled', 'failed'
CONCLUSIVE = (st.VERIFIED, st.NO_PATH, st.GOAL_SATISFIED)
PAIR_FAILED = 'FAILED'          # unexpected error while processing one pair (isolated; retried on resume)


def _digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':'), default=str).encode('utf8')).hexdigest()


def _domain(sid):
    return sid.rsplit('-', 1)[0] if isinstance(sid, str) and '-' in sid else None


def implementation_digest():
    """Code identity of the structural results: a change to the structural search, the locked verifier primitives it
    calls, or this aggregation gives new cache keys."""
    from . import goal_a_v4_verified_choke
    files = (Path(st.__file__), Path(goal_a_v4_verified_choke.__file__), Path(__file__))
    return _digest({p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in files})


def model_digest():
    from rladpath.env.goal_a_v4.analysis import model_source_digest
    return model_source_digest()


# ---------------------------------------------------------------- scope

def normalize_scope(request=None):
    """User-chosen restriction of the analysis scope (all fields optional). Sorted and de-duplicated so that the same
    scope always has the same identity."""
    request = request or {}
    out = {}
    for key in ('entryIds', 'targetIds'):
        values = request.get(key)
        if values:
            if not isinstance(values, (list, tuple)) or not all(isinstance(v, str) and 0 < len(v) <= 256 for v in values):
                raise ValueError(f'invalid {key}')
            out[key] = sorted(set(values))
    types = request.get('entryTypes')
    if types:
        if not isinstance(types, (list, tuple)) or any(t not in ENTRY_TYPES for t in types):
            raise ValueError('invalid entryTypes')
        out['entryTypes'] = sorted(set(types))
    return out


def build_scope(facts, *, dataset_sha256, user_scope=None):
    """Entries, targets and ordered same-domain pairs of the analysis, with every exclusion counted by reason."""
    user_scope = normalize_scope(user_scope)
    base = facts.base
    names = base.names
    entries, excluded_entries = [], {}
    for sid in sorted(base.types):
        if base.types[sid] not in ENTRY_TYPES:
            continue
        problem = entry_problem(base, sid)
        if problem is None and 'entryIds' in user_scope and sid not in user_scope['entryIds']:
            problem = 'outside_user_scope'
        if problem is None and 'entryTypes' in user_scope and base.types[sid] not in user_scope['entryTypes']:
            problem = 'outside_user_scope'
        if problem:
            excluded_entries[problem] = excluded_entries.get(problem, 0) + 1
        else:
            entries.append(sid)
    targets = [sid for sid in sorted(base.types) if target_problem(base, sid) is None]
    if 'targetIds' in user_scope:
        targets = [t for t in targets if t in user_scope['targetIds']]
    unknown_ids = sorted({x for x in user_scope.get('entryIds', []) + user_scope.get('targetIds', []) if x not in base.types})
    by_target, cross_domain, entries_with_domain = {}, 0, {}
    for t in targets:
        rows = [e for e in entries if _domain(e) == _domain(t)]
        cross_domain += len(entries) - len(rows)
        rows.sort(key=lambda e: hashlib.sha256(f'{dataset_sha256}|{e}'.encode('utf8')).hexdigest())
        by_target[t] = rows
    ordered = []
    depth = max((len(v) for v in by_target.values()), default=0)
    for i in range(depth):                      # round robin over targets
        for t in targets:
            if i < len(by_target[t]):
                ordered.append((by_target[t][i], t))
    domains = sorted({_domain(t) for t in targets})
    return {'overviewContract': OVERVIEW_CONTRACT, 'profile': FULL_PROFILE, 'horizon': HORIZON, 'modelVersion': MODEL_VERSION,
            'userScope': user_scope, 'userScopeApplied': bool(user_scope), 'unknownScopeIds': unknown_ids,
            'entryRule': 'enabled User or Computer accepted by the locked model; no exclusion by name or role',
            'targetRule': 'Domain Admins group (RID 512) with a matching domain SID',
            'pairRule': 'same-domain pairs only; cross-domain pairs are not analysed by this model',
            'orderRule': ORDER_RULE,
            'entries': len(entries), 'targets': len(targets), 'domains': domains,
            'excludedEntriesByReason': excluded_entries, 'crossDomainPairsNotAnalyzed': cross_domain,
            'eligiblePairs': len(ordered),
            'targetList': [{'sid': t, 'name': names.get(t) or t, 'domain': _domain(t), 'entries': len(by_target[t])} for t in targets],
            'pairs': [{'entry': e, 'entryName': names.get(e) or e, 'entryType': base.types.get(e), 'target': t,
                       'targetName': names.get(t) or t} for e, t in ordered]}


def overview_key(*, dataset_sha256, scope, budget, run_budget):
    return _digest({'contract': OVERVIEW_CONTRACT, 'aggregation': AGGREGATION_CONTRACT, 'dataset_sha256': dataset_sha256,
                    'user_scope': scope['userScope'], 'profile': scope['profile'], 'horizon': scope['horizon'],
                    'model_version': MODEL_VERSION, 'model_digest': model_digest(), 'structural_contract': st.STRUCTURAL_CONTRACT,
                    'implementation': implementation_digest(), 'pair_budget': budget, 'run_budget': run_budget})


def pair_key(dataset_sha256, entry, target, profile=FULL_PROFILE):
    return st.pair_identity(dataset_sha256=dataset_sha256, entry=entry, target=target, profile=profile, horizon=HORIZON,
                            model_digest=_digest({'model': model_digest(), 'implementation': implementation_digest()}))


# ---------------------------------------------------------------- run

class PairStore:
    """Per-pair results, shared between overview runs of the same dataset. `write` must be atomic."""

    def __init__(self, root, write):
        self.root, self.write = Path(root), write

    def path(self, key):
        return self.root / f'{key[:40]}.json'     # short name (MAX_PATH); the full key is checked on read

    def get(self, key):
        try:
            value = json.loads(self.path(key).read_text(encoding='utf8'))
        except (OSError, ValueError):
            return None
        return value if value.get('pairKey') == key else None

    def put(self, key, record):
        self.write(self.path(key), {**record, 'pairKey': key})


def run_overview(facts, scope, *, dataset_sha256, store, pair_budget=None, run_budget=None, cancel=None,
                 progress=None, clock=time.monotonic, verify=st.verify_pair):
    """Process the scope's pairs in order. Every pair result is stored before the next pair starts; a stored result is
    reused when `st.reusable` allows it. The run budget (maxPairs, maxSeconds) limits the pairs COMPUTED by this run, so a
    resume always makes progress. Returns the run statistics."""
    pair_budget = {**st.DEFAULT_BUDGET, **(pair_budget or {})}
    run_budget = {**DEFAULT_RUN_BUDGET, **(run_budget or {})}
    started = clock()
    processed = reused = computed = 0
    stop = None
    pairs = scope['pairs']
    for index, p in enumerate(pairs):
        if cancel is not None and cancel():
            stop = CANCELLED
            break
        key = pair_key(dataset_sha256, p['entry'], p['target'], scope['profile'])
        old = store.get(key)
        if old is not None and old.get('status') != PAIR_FAILED and st.reusable(old, pair_budget):
            reused += 1                        # stored results never count against the run budget
        else:
            if computed >= run_budget['maxPairs'] or clock() - started > run_budget['maxSeconds']:
                stop = 'run_budget_exhausted'
                break
            if progress:
                progress({'stage': 'pair', 'pairIndex': index, 'pairsTotal': len(pairs), 'entryName': p['entryName'],
                          'targetName': p['targetName'], 'processed': processed, 'reused': reused})
            try:
                record = verify(facts, p['entry'], p['target'], profile=scope['profile'], budget=pair_budget, clock=clock,
                                cancel=cancel)
            except Exception as error:         # isolate: one failing pair never loses the others
                record = {'structuralContract': st.STRUCTURAL_CONTRACT, 'entry': p['entry'], 'target': p['target'],
                          'entryName': p['entryName'], 'targetName': p['targetName'], 'status': PAIR_FAILED,
                          'reasonCode': f'pair_exception:{type(error).__name__}', 'message': str(error)[:200]}
            if record.get('reasonCode') == 'cancelled':
                stop = CANCELLED               # an interrupted pair is not stored as a result
                break
            store.put(key, record)
            computed += 1
        processed += 1
    if progress:
        progress({'stage': 'aggregating', 'processed': processed, 'pairsTotal': len(pairs), 'reused': reused})
    return {'stopReason': stop, 'processed': processed, 'reused': reused, 'computed': computed,
            'seconds': round(clock() - started, 3)}


# ---------------------------------------------------------------- aggregation

def _action_row(view):
    keep = ('actionType', 'sourceSid', 'sourceName', 'targetSid', 'targetName', 'relation', 'permissionHolder', 'member',
            'semanticIdentity', 'remediationGroup')
    return {k: view.get(k) for k in keep}


def aggregate(scope, records):
    """Scoped dataset-level summary from the stored per-pair records (`records`: pair key -> record or None)."""
    rows, status_counts = [], {s: 0 for s in (*st.PAIR_STATUSES, PAIR_FAILED, 'PENDING')}
    chokes, cut_count = {}, 0
    for p in scope['pairs']:
        r = records.get((p['entry'], p['target']))
        status = r.get('status') if r else 'PENDING'
        status_counts[status] = status_counts.get(status, 0) + 1
        cov = (r or {}).get('coverage') or {}
        rows.append({**p, 'status': status, 'reasonCode': (r or {}).get('reasonCode'), 'dStar': (r or {}).get('dStar'),
                     'chokeCount': len((r or {}).get('chokes') or []), 'cutSetCount': len((r or {}).get('minimalCutSets') or []),
                     'singleEdgeChokeStatus': (r or {}).get('singleEdgeChokeStatus'),
                     'singleEdgeSearch': cov.get('singleEdgeSearch'), 'twoEdgeCutSearch': cov.get('twoEdgeCutSearch'),
                     'candidateRegistry': (cov.get('candidateRegistry') or {}).get('eligibleCandidates'),
                     'structuralComplete': cov.get('complete')})
        if r and status in (st.VERIFIED, st.PARTIAL):
            cut_count += len(r.get('minimalCutSets') or [])
            for c in r.get('chokes') or []:
                g = chokes.setdefault(c['semanticIdentity'], {**_action_row(c), 'pairs': []})
                g['pairs'].append({'entry': p['entry'], 'entryName': p['entryName'], 'target': p['target'], 'targetName': p['targetName']})
    total = len(scope['pairs'])
    pending = status_counts['PENDING']
    reachable = status_counts[st.VERIFIED] + status_counts[st.PARTIAL]
    not_concluded = pending + status_counts[st.PARTIAL] + status_counts[st.INCONCLUSIVE] + status_counts[PAIR_FAILED]
    complete = total > 0 and not_concluded == 0
    escalation_pairs = [r for r in rows if r['status'] in (st.VERIFIED, st.PARTIAL)]
    verified_pairs = [r for r in rows if r['status'] == st.VERIFIED]
    for g in chokes.values():
        g['pairCount'] = len(g['pairs'])
        every_checked = len(verified_pairs) > 0 and g['pairCount'] == len(verified_pairs) and len(escalation_pairs) == len(verified_pairs)
        if complete and every_checked:
            g['scopeClaim'] = 'COMMON_BLOCKER_IN_SCOPE'
            g['scopeText'] = ('a verified single-edge choke of every in-scope pair that needs escalation; every in-scope pair '
                              'was concluded (coverage complete)')
        elif g['pairCount'] == len(verified_pairs) and verified_pairs:
            g['scopeClaim'] = 'BLOCKS_ALL_CHECKED_PAIRS'
            g['scopeText'] = ('a verified choke of every pair checked so far; coverage is incomplete, so no claim is made '
                              'about the pairs not concluded')
        else:
            g['scopeClaim'] = 'PER_PAIR_CHOKE'
            g['scopeText'] = f"a verified choke of {g['pairCount']} of {len(escalation_pairs)} pair(s) that need escalation"
    groups = {}
    for g in chokes.values():
        x = groups.setdefault(g['remediationGroup'], {'remediationGroup': g['remediationGroup'], 'identities': 0, 'pairs': set()})
        x['identities'] += 1
        x['pairs'] |= {(q['entry'], q['target']) for q in g['pairs']}
    remediation_groups = [{'remediationGroup': k, 'actions': v['identities'], 'pairCount': len(v['pairs']),
                           'note': ('steps on the same GPO in the simulator (control, then modify); not independent ACLs'
                                    if k.startswith('GPO:') else 'one modeled action')}
                          for k, v in sorted(groups.items())]
    no_choke = [r for r in verified_pairs if r['singleEdgeChokeStatus'] == 'NO_SINGLE_EDGE_CHOKE']
    return {'aggregationContract': AGGREGATION_CONTRACT, 'overviewContract': OVERVIEW_CONTRACT,
            'counts': {'entries': scope['entries'], 'targets': scope['targets'], 'eligiblePairs': total,
                       'surveyedPairs': total - pending, 'notSurveyedPairs': pending,
                       'goalAlreadySatisfied': status_counts[st.GOAL_SATISFIED], 'reachableWithinH': reachable,
                       'noPathWithinH': status_counts[st.NO_PATH], 'inconclusiveSurvey': status_counts[st.INCONCLUSIVE],
                       'structurallyVerified': status_counts[st.VERIFIED], 'partialVerification': status_counts[st.PARTIAL],
                       'failedPairs': status_counts[PAIR_FAILED], 'pendingOrOverBudget': pending + status_counts[st.PARTIAL],
                       'pairsWithSingleEdgeChoke': sum(1 for r in escalation_pairs if r['chokeCount']),
                       'verifiedPairsWithoutSingleEdgeChoke': len(no_choke), 'minimalTwoEdgeCutSets': cut_count,
                       'crossDomainPairsNotAnalyzed': scope['crossDomainPairsNotAnalyzed']},
            'coverage': {'complete': complete, 'concludedPairs': total - not_concluded, 'eligiblePairs': total,
                         'fraction': round((total - not_concluded) / total, 4) if total else None,
                         'statement': ('every in-scope pair was concluded' if complete else
                                       f'{not_concluded} of {total} in-scope pair(s) not concluded; dataset-wide statements are limited to the concluded pairs')},
            'statusCounts': status_counts,
            'chokes': sorted(chokes.values(), key=lambda g: (-g['pairCount'], g['actionType'] or '', g['semanticIdentity'])),
            'remediationGroups': remediation_groups,
            'pairsWithoutSingleEdgeChoke': [{k: r[k] for k in ('entry', 'entryName', 'target', 'targetName', 'dStar', 'cutSetCount')} for r in no_choke],
            'pairs': rows,
            'notes': ['A pair verdict never becomes a dataset verdict: each row is one entry -> target pair at H = 8, FULL_PROFILE.',
                      '"No single-edge choke" (verified pairs) differs from "not concluded" (pending, partial, inconclusive, failed).',
                      'Structural results only: no expected return, P(goal) or policy metric is computed here; they exist only for pairs trained explicitly.',
                      'Two-edge cut sets are minimal (not minimum) and per pair; they are not combined into a dataset-wide cut set.']}


def run_state(run, aggregate_value, *, cancelled=False):
    """completed only when nothing in scope was skipped or left unconcluded."""
    if cancelled or run.get('stopReason') == CANCELLED:
        return CANCELLED
    if aggregate_value['coverage']['complete']:
        return COMPLETED
    return PARTIAL
