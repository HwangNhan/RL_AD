"""Capstone-facing evidence derived from an existing unified V2.2 run.

The helpers in this module do not invent another planner.  They turn the frozen
risk table, exact counterfactual labels, and recorded Q-learning traces into the
four deliverables named in the project proposal: risk matrix, reward
convergence diagnostics, simulated remediation impact, and graph provenance.
"""
from __future__ import annotations

import os
import statistics
from pathlib import Path
from time import perf_counter

from rladpath import neo4j_bridge
from rladpath.training.q_trainer import train_q_learning


def train_with_diagnostics(env, seed, hp):
    """Run the frozen trainer settings and retain a compact view of its trace.

    The frozen tuning module is intentionally not modified: its hash remains a
    reproducibility guard.  This adapter invokes the same trainer with the same
    selected hyperparameters and only changes which returned diagnostics are
    persisted.
    """
    started = perf_counter()
    q_table, trace = train_q_learning(
        env, [seed], episodes_per_seed=hp['episodes'], alpha=hp['alpha'], gamma=hp['gamma'],
        epsilon_start=hp['epsilon_start'], epsilon_min=hp['epsilon_min'], epsilon_decay=hp['epsilon_decay'],
        rng_protocol='split-v1', alpha_schedule=hp['alpha_schedule'], state_representation='decision-v3',
        exploration=hp['exploration'], reverse_episode_replay=hp['reverse_episode_replay'],
        reverse_replay_passes=hp['reverse_replay_passes'])
    successes, returns = trace['episode_successes'], trace['episode_returns']
    width = max(1, len(returns) // 10)
    curve = []
    for end in range(width, len(returns) + 1, width):
        start = max(0, end - width)
        curve.append({'episode': end, 'mean_return': statistics.fmean(returns[start:end]),
                      'success_rate': sum(successes[start:end]) / (end - start)})
    if curve and curve[-1]['episode'] != len(returns):
        start = curve[-1]['episode']
        curve.append({'episode': len(returns), 'mean_return': statistics.fmean(returns[start:]),
                      'success_rate': sum(successes[start:]) / (len(successes) - start)})
    tail = curve[-3:]
    tolerance = max(1e-9, abs(curve[-1]['mean_return']) * .05) if curve else None
    stable = bool(len(tail) == 3 and max(r['mean_return'] for r in tail) -
                  min(r['mean_return'] for r in tail) <= tolerance)
    training = {'training_seconds': perf_counter() - started, 'episodes': len(successes),
                'first_success_episode': next((i + 1 for i, value in enumerate(successes) if value), None),
                'training_success_rate': sum(successes) / len(successes), 'q_table_size': trace['q_table_size'],
                'mean_return_final_100': trace['mean_return_final_100'],
                'success_rate_final_100': trace['success_rate_final_100'], 'reward_curve': curve,
                'convergence': {'status': 'stability_observed' if stable else 'not_observed',
                                'claim': 'exploratory_reward_stability_not_proof_of_q_convergence',
                                'criterion': 'range of final 3 checkpoint mean returns <= 5% of absolute final mean',
                                'tolerance': tolerance}}
    return q_table, training


def risk_matrix(actions, table):
    """Return a compact matrix per technique/capability, not 20k duplicate rows."""
    counts = {}
    for action in actions.values():
        key = (action.get('type'), action.get('capability'))
        counts[key] = counts.get(key, 0) + 1
    rows = []
    for (action_type, capability), count in sorted(counts.items(), key=lambda item: str(item[0])):
        params = table.get('rows', {}).get((action_type, capability))
        row = {'type': action_type, 'capability': capability, 'action_count': count,
               'parameter_status': 'missing'}
        if params is not None:
            row.update(success_probability=float(params['success_probability']),
                       detection_probability=float(params['detection_probability']),
                       alert_sensitivity=float(params['alert_sensitivity']),
                       effort_cost=float(params['effort_cost']),
                       alert_increment=int(params['alert_increment']),
                       retryable=bool(params['retryable']),
                       mitre_technique=params.get('mitre_technique'),
                       windows_event_id=params.get('windows_event_id'),
                       parameter_status=table.get('metadata', {}).get('parameter_status',
                                                                     'designed_ordinal_assumption'))
        rows.append(row)
    return rows


def remediation_evidence(label, choke_points, *, limit=5):
    """Quantify exact path-count reduction already computed on graph clones.

    This is deliberately scoped to the selected entry/target/goal/horizon.  It
    is not presented as an organisation-wide breach probability.
    """
    before = int(label.get('successful_path_count') or 0)
    rows = []
    for point in choke_points:
        counterfactual = point.get('counterfactual')
        if not counterfactual or counterfactual.get('status') not in ('complete_reachable', 'complete_unreachable'):
            continue
        after = int(counterfactual.get('paths_after_removal') or 0)
        reduction = None if before == 0 else 100.0 * (before - after) / before
        rows.append({'candidate': point['identity'], 'label': point['label'],
                     'simulation_only': True, 'source_graph_unchanged': True,
                     'status': 'complete_modeled_comparison',
                     'metric': 'successful_minimal_paths_within_selected_task',
                     'scope': 'selected entry/target/goal/horizon; not organisation-wide posture',
                     'before': before, 'after': after,
                     'absolute_reduction': before - after,
                     'percent_reduction': None if reduction is None else round(reduction, 6),
                     'after_reachability': 'unreachable' if counterfactual['status'] == 'complete_unreachable'
                     else 'reachable'})
    rows.sort(key=lambda row: (-(row['percent_reduction'] or 0), str(row['candidate'])))
    return {'metric': 'successful_minimal_paths_within_selected_task',
            'scope': 'selected entry/target/goal/horizon; graph-clone simulation only',
            'baseline_paths': before, 'evaluated_candidates': len(rows), 'top_candidates': rows[:limit]}


def graph_provenance(graph, directory, dataset_id):
    """Create a lossless bridge and optionally verify a configured Neo4j snapshot.

    A local CSV round-trip is always verified.  A real Neo4j claim is made only
    when credentials are configured and the database returns the same hash.
    """
    directory = Path(directory)
    bundle = neo4j_bridge.export_bundle(graph, directory, dataset_id)
    local = neo4j_bridge.read_bundle(directory)
    local_hash = neo4j_bridge.digest(local)
    if local_hash != bundle['graph_sha256']:
        raise ValueError('Neo4j bridge round-trip graph hash mismatch')
    evidence = {**bundle, 'bridge_directory': str(directory),
                'bridge_roundtrip_verified': True, 'database_verified': False,
                'graph_source': 'validated_sharphound_snapshot'}
    # Reaching out to a database is opt-in and explicit. Finding a URL and a password in the environment is NOT
    # consent: without RLADPATH_NEO4J_SYNC_ENABLED=true this stays entirely local and makes no request.
    opt_in = os.environ.get('RLADPATH_NEO4J_SYNC_ENABLED', '').strip().lower() == 'true'
    url = os.environ.get('RLADPATH_NEO4J_URL')
    user = os.environ.get('RLADPATH_NEO4J_USER', 'neo4j')
    password = os.environ.get('RLADPATH_NEO4J_PASSWORD')
    database = os.environ.get('RLADPATH_NEO4J_DATABASE', 'neo4j')
    if not opt_in or not url or not password:
        evidence['neo4j_execution'] = 'bundle_ready_not_connected'
        evidence['sync_opt_in'] = opt_in
        evidence['connection_requirement'] = ('Set RLADPATH_NEO4J_SYNC_ENABLED=true with RLADPATH_NEO4J_URL and '
                                              'RLADPATH_NEO4J_PASSWORD to verify against a database')
        return evidence
    sync = neo4j_bridge.write_http(url, graph, bundle['snapshot_id'], user, password, database)
    remote = neo4j_bridge.read_http(url, bundle['snapshot_id'], user, password, database)
    remote_hash = neo4j_bridge.digest(remote)
    if remote_hash != bundle['graph_sha256']:
        raise ValueError('Neo4j graph differs from the validated SharpHound graph')
    evidence.update(neo4j_execution='snapshot_merged_and_read_verified', database_verified=True,
                    graph_source='neo4j_http_verified_against_sharphound', database=database,
                    database_sync=sync)
    return evidence
