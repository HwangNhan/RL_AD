"""R3: full candidate analysis (reachability -> representative routes -> choke points) of the assumed-breach universe of a large JSONL graph. Offline, read-only
on the dataset; writes one measured report. The adaptive gate is not requested here (it needs the V2.x risk tables, a later step).

    python scripts/r3_assumed_breach.py datasets/ad_hard.jsonl outputs/review3/ad_hard_assumed_breach.json [--budget-minutes 25] [--candidate-minutes 5]

A candidate that runs out of its own time budget is reported with every unfinished claim null (never unreachable, never zero).
"""
from __future__ import annotations

import argparse
import json
import random
import sys
import tempfile
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
sys.path.insert(0, str(ROOT / 'scripts'))

from r3_build_graph import peak_memory_mib, sha256  # noqa: E402
from rladpath.actions import scaled_catalog  # noqa: E402
from rladpath.data import neo4j_jsonl  # noqa: E402
from rladpath.env import legal_cache, membership_index  # noqa: E402
from rladpath.evaluation import choke_point_ground_truth as gt  # noqa: E402
from rladpath.experiment_v2 import candidate_analysis, scoped_universe  # noqa: E402
from rladpath.graph.capability_graph import build_multigraph  # noqa: E402

TASK = {'dataset_id': None, 'parser_version': 'neo4j-jsonl-v1', 'action_model_version': 'a3-capabilities-v2'}
SLICE_STATES, SLICE_SECONDS = 20000, 30.0
CATALOG = 'scaled_extended_v1'
PRUNE = {'prune_add_member': False}


def _analysis(graph, actions, pair, directory):
    return candidate_analysis.CandidateAnalysis(graph, actions, pair, directory, task=TASK, catalog=CATALOG,
                                                counterfactual=lambda env, identity: scaled_catalog.counterfactual(env, gt._change(identity), extended=True,
                                                                                                                   **PRUNE))


def analyse(graph, actions, pair, directory, seconds, slack=None, reach_only=False):
    """slack None: the pair's own horizon. slack k: reachability at the pair's horizon gives the exact shortest length d* (the shortest-depth witness), then routes and
    choke points are analysed at horizon min(original, d* + k), i.e. a length-bounded cut over the routes of length <= d* + k."""
    analysis = _analysis(graph, actions, pair, directory)
    started, stage_time, last = time.perf_counter(), Counter(), None
    out = analysis.summary()
    policy = {'horizon_policy': 'fixed' if slack is None else f'shortest_plus_{slack}', 'horizon_original': pair['horizon'], 'shortest_depth': None,
              'horizon_used': pair['horizon']}
    if slack is not None:
        while not out['terminal'] and analysis.stage() == 'reachability' and time.perf_counter() - started < seconds:
            t0 = time.perf_counter()
            out = analysis.run_slice(SLICE_STATES, SLICE_SECONDS)
            stage_time['reachability'] += time.perf_counter() - t0
            last = 'reachability'
        witness = (analysis.reach.head.get('witness') or {}).get('actions')
        if out.get('reachable') is True and isinstance(witness, list) and witness:
            policy['shortest_depth'] = len(witness)
            policy['horizon_used'] = min(pair['horizon'], len(witness) + slack)
            if policy['horizon_used'] < pair['horizon']:
                analysis = _analysis(graph, actions, {**pair, 'horizon': policy['horizon_used']}, directory / f"h{policy['horizon_used']}")
                out = analysis.summary()
    while not out['terminal'] and time.perf_counter() - started < seconds and not (reach_only and analysis.stage() != 'reachability'):
        stage, t0 = analysis.stage(), time.perf_counter()
        out = analysis.run_slice(SLICE_STATES, SLICE_SECONDS)
        stage_time[stage] += time.perf_counter() - t0
        last = stage
    keep = ('reachable', 'reachability_complete', 'routes_complete', 'route_count', 'representative_route_count', 'raw_route_count',
            'raw_route_enumeration_complete', 'route_coverage', 'equivalence_contract_version', 'choke_complete', 'choke_point_count',
            'hard_choke_point_count', 'candidate_analysis_complete', 'completion_contract', 'cumulative_states', 'slice', 'stage')
    row = {k: out.get(k) for k in keep}
    row.update(policy)
    row.update(seconds_by_subtask={k: round(v, 2) for k, v in stage_time.items()}, seconds_total=round(time.perf_counter() - started, 2),
               stopped_by_budget=not out['terminal'], last_stage=last)
    if out.get('choke_label'):
        row['choke_points'] = [{'key': c['identity']['key'], 'label': c['label'], 'coverage': c['coverage']} for c in out['choke_label']['candidates']
                               if c['label'] != 'not_choke_point'][:20]
    return row


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('source')
    parser.add_argument('target')
    parser.add_argument('--budget-minutes', type=float, default=25.0)
    parser.add_argument('--candidate-minutes', type=float, default=5.0)
    parser.add_argument('--entries', choices=('marked', 'all-eligible'), default='marked',
                        help='marked: accounts the data marks compromised; all-eligible: every enabled user the membership-aware gate accepts')
    parser.add_argument('--inherit-ou', action='store_true', help='apply OU ACE inheritance (neo4j_jsonl inherit_ou_aces=True)')
    parser.add_argument('--max-entries', type=int, default=None, help='analyse only N eligible entries (the first N by id, or a seeded sample)')
    parser.add_argument('--sample-seed', type=int, default=None, help='with --max-entries: draw the N entries with random.Random(seed) instead of the first N')
    parser.add_argument('--no-prune-add-member', action='store_true', help='keep every group-granted ADD_MEMBER, even those never available')
    parser.add_argument('--reachability-only', action='store_true', help='stop each pair after exact reachability (gives d*, no routes/choke)')
    parser.add_argument('--order', choices=('structural', 'entry-round-robin'), default='structural',
                        help='structural: by lower bound; entry-round-robin: one pair per entry in turn (lower bound order within an entry)')
    parser.add_argument('--horizon-slack', type=int, default=None, help='analyse routes/choke points at horizon d*+k (d* = exact shortest length)')
    a = parser.parse_args()
    global CATALOG
    PRUNE['prune_add_member'] = not a.no_prune_add_member
    CATALOG = ('scaled_extended_ou' if a.inherit_ou else 'scaled_extended') + ('_pruned_v1' if PRUNE['prune_add_member'] else '_v1')
    t0 = time.perf_counter()
    data, report = neo4j_jsonl.convert(a.source, inherit_ou_aces=a.inherit_ou)
    graph = build_multigraph(data, action_model_version='a3-capabilities-v2')
    extended_counts = scaled_catalog.add_extended_edges(graph, report['extended_aces'])
    actions = scaled_catalog.build(graph, extended=True, **PRUNE)
    TASK['dataset_id'] = 'r3:' + sha256(a.source)[:16]
    t1 = time.perf_counter()
    if a.entries == 'marked':
        entries = scoped_universe.evidence_entries(report)
    else:
        sources = scoped_universe.action_sources(actions)
        entries = sorted(n for n, d in graph.nodes(data=True) if d.get('type') == 'User' and d.get('enabled') is True
                         and scoped_universe.membership_aware_entry(graph, actions, n, sources=sources)['eligible'])
    if a.max_entries is not None:
        if a.sample_seed is not None:
            entries = sorted(random.Random(a.sample_seed).sample(entries, min(a.max_entries, len(entries))))
        else:
            entries = entries[:a.max_entries]
    universe = scoped_universe.build(graph, actions, entries)
    t2 = time.perf_counter()
    print(json.dumps({'universe_pairs': len(universe), 'entries': [e for e, _ in universe.entries], 'excluded_entries': universe.excluded_entries,
                      'targets': len(universe.targets), 'build_seconds': round(t1 - t0, 2), 'universe_seconds': round(t2 - t1, 2)}), flush=True)
    work, rows, deadline = Path(tempfile.mkdtemp(prefix='r3_breach_')), [], t2 + a.budget_minutes * 60
    order = universe.structural_index(10).order
    if a.order == 'entry-round-robin':
        by_entry = {}
        for position in order:
            by_entry.setdefault(universe.pair_at(int(position))['entry'], []).append(position)
        queues = [by_entry[e] for e in sorted(by_entry)]
        order = [q[i] for i in range(max(map(len, queues), default=0)) for q in queues if i < len(q)]
    for position in order:
        if time.perf_counter() >= deadline:
            break
        pair = universe.pair_at(int(position))
        row = {'entry': pair['entry'], 'target': pair['target'], 'target_class': pair['target_security_class'], 'goal_mode': pair['goal_mode'],
               'horizon': pair['horizon'], 'lower_bound': universe.structural_index(10).distance(int(position)),
               **analyse(graph, actions, pair, work / pair['digest'][:16], min(a.candidate_minutes * 60, deadline - time.perf_counter()),
                         slack=a.horizon_slack, reach_only=a.reachability_only)}
        rows.append(row)
        print(json.dumps({k: row[k] for k in ('lower_bound', 'shortest_depth', 'horizon_used', 'target_class', 'reachable', 'route_count', 'choke_point_count', 'hard_choke_point_count',
                                              'candidate_analysis_complete', 'seconds_by_subtask', 'stopped_by_budget')}), flush=True)
    complete = [r for r in rows if r['candidate_analysis_complete']]
    out = {'source': Path(a.source).name, 'source_sha256': sha256(a.source), 'catalog': CATALOG, 'ou_inheritance': report['ou_inheritance'],
           'max_entries': a.max_entries, 'sample_seed': a.sample_seed, 'reachability_only': a.reachability_only, 'order': a.order, 'horizon_slack': a.horizon_slack, 'extended_edges': extended_counts, 'actions_by_type': dict(Counter(f"{x['type']}:{x['capability']}" for x in actions.values() if x['type'] != 'SESSION_CREDENTIAL_ACCESS')), 'entry_source': a.entries, 'scope': universe.counts.get('scope'),
           'universe': {'pairs': len(universe), 'entries': [e for e, _ in universe.entries], 'excluded_entries': universe.excluded_entries,
                        'targets': len(universe.targets), 'target_classes': dict(Counter(t[2] for t in universe.targets)),
                        'target_exclusion_reasons': dict(Counter(r for codes in universe.excluded_targets.values() for r in codes))},
           'seconds': {'build': round(t1 - t0, 2), 'universe': round(t2 - t1, 2), 'analysis': round(time.perf_counter() - t2, 2)},
           'budgets': {'total_minutes': a.budget_minutes, 'candidate_minutes': a.candidate_minutes, 'slice_states': SLICE_STATES, 'slice_seconds': SLICE_SECONDS},
           'analysed': len(rows), 'analysis_complete': len(complete), 'reachable': sum(1 for r in rows if r['reachable'] is True),
           'unreachable': sum(1 for r in rows if r['reachable'] is False), 'unknown': sum(1 for r in rows if r['reachable'] is None),
           'stopped_by_budget': sum(1 for r in rows if r['stopped_by_budget']), 'peak_working_set_mib': peak_memory_mib(), 'candidates': rows}
    Path(a.target).write_text(json.dumps(out, indent=1, ensure_ascii=False, default=str), encoding='utf-8')
    print(json.dumps({k: out[k] for k in ('universe', 'seconds', 'analysed', 'analysis_complete', 'reachable', 'unreachable', 'unknown', 'stopped_by_budget',
                                           'peak_working_set_mib')}, default=str))


if __name__ == '__main__':
    with membership_index.fast_membership(), legal_cache.fast_legal_actions():  # same answers as the protected methods (tests/test_membership_index.py, tests/test_legal_cache.py)
        main()
