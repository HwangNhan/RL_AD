"""Build the canonical Review 2 release from existing artifacts only (idempotent, read-only on every source).

The run ID is derived from the source hashes and this builder's own hash, so running it again with unchanged inputs reuses the
same release. No dataset, Q-table or graph is copied. Every displayed number carries its source path and SHA-256.
"""
import csv
import hashlib
import io
import json
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'src')]

from rladpath import review2_release as rr  # noqa: E402
from rladpath.artifact_integrity import ArtifactIntegrityError, file_sha256  # noqa: E402

RELEASE_ROOT = ROOT / 'outputs/review2_release'
SOURCES = {
    'v2_2_verdict': 'outputs/v2_2/V2_2_VERDICT.json',
    'v2_2_confirmation': 'outputs/v2_2/tuning/20261024T092558Z/confirmation_result.json',
    'v2_2_structural_extension': 'outputs/v2_2/extension/20261024T100057Z/extension_result.json',
    'v2_2_development_gate': 'outputs/v2_2/dev/20261024T090427Z/adaptive_gate_audit.json',
    'v2_3_confirmation': 'outputs/v2_3/confirmation/20261024T104201Z/confirmation_result.json',
    'q_config_frozen': 'configs/v2_2_q_config_frozen_v1.yaml',
    'risk_freeze': 'configs/v2_2_risk_freeze.yaml',
    'a3_evidence_registry': 'outputs/a3_real_v2/evidence_registry.json',
}
POLICY_CLUSTERS = ('t1_admin_vs_acl', 't2_two_step_prefix', 't3_admin_vs_acl_variant', 't5_late_branch')
CHOKE_CLUSTERS = ('t4_three_routes', 't5_late_branch', 't6_nested_switch')


def latest_a3_validation():
    runs = sorted((ROOT / 'outputs/a3_real_v2/review2_validation').glob('*/a3_validation.json'))
    if not runs:
        raise SystemExit('run scripts/build_a3_review2_evidence.py first')
    return runs[-1].relative_to(ROOT).as_posix()


def load(rel):
    return json.loads((ROOT / rel).read_text(encoding='utf-8'))


def write_csv(path, rows):
    with open(path, 'w', newline='', encoding='utf-8') as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]), lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)


def main():
    sources = {**SOURCES, 'a3_validation': latest_a3_validation()}
    hashes = {rel: file_sha256(ROOT / rel) for rel in sources.values()}
    builder_hash = file_sha256(Path(__file__))
    run_id = 'r2_' + hashlib.sha256(json.dumps({'sources': hashes, 'builder': builder_hash}, sort_keys=True).encode()).hexdigest()[:12]
    run_dir = RELEASE_ROOT / run_id
    if run_dir.is_dir():
        try:
            pointer, _, _ = rr.validate(RELEASE_ROOT, ROOT)
            if pointer['run_id'] == run_id:
                print('unchanged inputs: release', run_id, 'is already current and valid')
                return 0
        except (FileNotFoundError, ArtifactIntegrityError):
            pass
        raise SystemExit(f'{run_dir} exists but is not the valid current release; inspect it, nothing was overwritten')

    def v(value, key):
        rel = sources[key]
        return {'value': value, 'source': rel, 'sha256': hashes[rel]}

    conf = load(sources['v2_2_confirmation'])
    ext = load(sources['v2_2_structural_extension'])
    dev = load(sources['v2_2_development_gate'])
    v23 = load(sources['v2_3_confirmation'])
    verdict = load(sources['v2_2_verdict'])
    a3 = load(sources['a3_validation'])
    if a3.get('pass') is not True:
        raise SystemExit('A3 validation did not pass; no release is built')

    # ---- choke points (t4-t6, V2.2 structural extension)
    choke = {c['task_id']: c for c in ext['choke_validation']}
    choke_rows, q1, b1, q3, b3, qr, br, stab = [], [], [], [], [], [], [], []
    for name in CHOKE_CLUSTERS:
        c = choke[name]
        for method in ('q_learning', 'bfs', 'static_dijkstra', 'dp_policy'):
            m = c['metrics'][method]
            choke_rows.append({'cluster': name, 'method': method, 'hit_at_1': m['hit_at_1'], 'hit_at_3': m['hit_at_3'],
                               'recall_at_3': m['recall_at_3'], 'first_positive_rank': m['first_positive_rank'],
                               'candidates': c['universe_size'], 'positives': len(c['positives']),
                               'source': sources['v2_2_structural_extension']})
        q1.append(c['metrics']['q_learning']['hit_at_1'])
        q3.append(c['metrics']['q_learning']['hit_at_3'])
        qr.append(c['metrics']['q_learning']['first_positive_rank'])
        stab.append(c['seed_stability']['top1_agreement'])
        for method in ('bfs', 'static_dijkstra'):
            b1.append(c['metrics'][method]['hit_at_1'])
            b3.append(c['metrics'][method]['hit_at_3'])
            br.append(c['metrics'][method]['first_positive_rank'])
    top = {name: {'top_key': choke[name]['rankings']['q_learning'][0]['key'], 'positives': choke[name]['positives']}
           for name in CHOKE_CLUSTERS}
    primary = {
        'scope': 'V2.2 structural extension clusters t4, t5, t6; exact counterfactual ground truth; Q rankings from successful '
                 'rollouts of 5 frozen Candidate C policies (seeds 31-35)',
        'q_hit_at_1': v(statistics.fmean(q1), 'v2_2_structural_extension'),
        'baseline_hit_at_1': v(statistics.fmean(b1), 'v2_2_structural_extension'),
        'q_hit_at_3': v(statistics.fmean(q3), 'v2_2_structural_extension'),
        'baseline_hit_at_3': v(round(statistics.fmean(b3), 4), 'v2_2_structural_extension'),
        'q_first_positive_rank': v(max(qr), 'v2_2_structural_extension'),
        'baseline_median_first_positive_rank': v(statistics.median(br), 'v2_2_structural_extension'),
        'seed_stability_top1_agreement': v(statistics.fmean(stab), 'v2_2_structural_extension'),
        'baselines': 'BFS and static Dijkstra (the two have identical rankings here)', 'top_choke_point': top,
        'candidate_universe_note': 'small universes (8-11 candidates): Hit@3 by chance is 27-82 %; Hit@1 is the informative metric'}

    # ---- supported policy claim (t1-t3 confirmation, t5 structural validation)
    policy_clusters = {c['cluster']: ('v2_2_confirmation', c) for c in conf['clusters']}
    exact = {}
    for c in ext['q_validation']:
        policy_clusters[c['cluster']] = ('v2_2_structural_extension', c)
        exact[c['cluster']] = c['exact_values']
    method_rows, wins, total, replay, invalid = [], {'bfs': 0, 'static_dijkstra': 0, 'replanning_dijkstra': 0}, 0, True, 0
    per_cluster = {}
    for name in POLICY_CLUSTERS:
        key, c = policy_clusters[name]
        seeds = c['seeds']
        values = exact.get(name)
        if values is None:
            ref = seeds[0]
            values = {'dp': ref['exact_q_value'] / ref['q_over_dp'], 'static_dijkstra': ref['exact_q_value'] - ref['q_minus_static'],
                      'bfs': ref['exact_q_value'] - ref['q_minus_bfs'], 'replanning_dijkstra': ref['exact_q_value'] - ref['q_minus_replan']}
        counts = {'bfs': sum(s['q_minus_bfs'] > 0 for s in seeds), 'static_dijkstra': sum(s['q_minus_static'] > 0 for s in seeds),
                  'replanning_dijkstra': sum(s['q_minus_replan'] > 0 for s in seeds)}
        for k in wins:
            wins[k] += counts[k]
        total += len(seeds)
        replay &= all(s['nominal_replay']['valid'] for s in seeds)
        invalid += sum(s['invalid_actions'] for s in seeds)
        q_mean = statistics.fmean(s['exact_q_value'] for s in seeds)
        per_cluster[name] = {'mean_q_over_dp': v(statistics.fmean(s['q_over_dp'] for s in seeds), key),
                             'min_q_over_dp': v(min(s['q_over_dp'] for s in seeds), key),
                             'wins': v(counts, key), 'seeds': [s['seed'] for s in seeds]}
        for method in ('dp', 'bfs', 'static_dijkstra', 'replanning_dijkstra'):
            method_rows.append({'cluster': name, 'method': method, 'exact_value': round(values[method], 4),
                                'q_minus_method': '' if method == 'dp' else round(q_mean - values[method], 4),
                                'q_wins_seeds': '' if method == 'dp' else f"{counts[method]}/{len(seeds)}",
                                'source': sources[key]})
        method_rows.append({'cluster': name, 'method': 'q_learning_candidate_C', 'exact_value': round(q_mean, 4),
                            'q_minus_method': '', 'q_wins_seeds': '', 'source': sources[key]})
    supported = {
        'scope': 'V2.2 frozen Candidate C on t1, t2, t3 (confirmation, seeds 21-25) and t5 (structural validation, seeds 31-35); '
                 't4 and t6 are not part of this claim',
        'q_wins_against': {k: v(f'{n}/{total}', 'v2_2_verdict') for k, n in wins.items()},
        'replay_validity': v(1.0 if replay else 0.0, 'v2_2_confirmation'), 'invalid_actions': v(invalid, 'v2_2_confirmation'),
        'per_cluster': per_cluster, 'exact_dp_role': 'oracle (upper bound), not a baseline Q-learning is claimed to beat',
        'independent_units': 'structural clusters (n = 4 for this claim); seed runs are repetitions'}

    # ---- V2.3 ablation
    v23_seeds = [s for c in v23['clusters'] for s in c['seeds']]
    t6 = next(c for c in v23['clusters'] if c['cluster'] == 't6_nested_switch')
    ablation = {
        'status': v(v23['status'], 'v2_3_confirmation'),
        'q_beats_bfs_static': v(f"{sum(s['q_minus_static'] > 0 for s in v23_seeds)}/{len(v23_seeds)}", 'v2_3_confirmation'),
        'q_beats_replanning': v(f"{sum(s['q_minus_replan'] > 0 for s in v23_seeds)}/{len(v23_seeds)}", 'v2_3_confirmation'),
        'strict_gate_clusters_passed': v(f"{sum(c['gate']['pass'] for c in v23['clusters'])}/{len(v23['clusters'])}", 'v2_3_confirmation'),
        't6_mean_q_over_dp': v(round(t6['gate']['means']['q_over_dp'], 3), 'v2_3_confirmation'),
        'conclusion': 'capacity_scaling_improved_some_structures_but_not_stable', 'final_configuration': False}

    limitations = {'items': [
        'Benchmarks t1-t6 are controlled synthetic overlays on ADSynth graphs (dataset_class adsynth_derived_controlled).',
        'All risk probabilities are designed assumptions (calibrated = false), not measurements of a real SOC.',
        'Only six structural clusters exist; claims are per cluster, not per copy or per seed run.',
        'Exact DP is the oracle; Q-learning is not claimed to beat it.',
        'No claim of universal return superiority over every planner; t4 and t6 did not meet the policy gate in V2.2.',
        'V2.3 (state-scaled training budget) failed its confirmation and is not a final configuration.',
        'Kerberoast in A3 is action and event corroboration only (no credential recovery, no choke-point label).',
        'No replication (DCSync) was executed; the model reports a replication-capable state only.',
        'The system ranks choke points; it produces no remediation and changes no real directory.'],
        'v2_analyze_endpoint': '/api/v2/analyze is an exploratory train-in-place analysis, not the official V2.2 result'}

    a3_summary = {'pass': a3['pass'], 'assertions': a3['assertions'],
                  'addmember_rank_per_seed': [r['addmember_rank'] for r in a3['acl_choke_ranking']['per_seed']],
                  'q_rank_1_seeds': v(f"{a3['acl_choke_ranking']['q_rank_1_seeds']}/{a3['acl_choke_ranking']['seeds_total']}", 'a3_validation'),
                  'modeled_path': a3['acl']['checks']['expected_path'], 'addmember_delta': a3['acl']['checks']['addmember_count_baseline_abuse_restored'],
                  'kerberoast_actions': [a3['kerberoast']['checks'][k] for k in ('baseline_kerberoast_actions', 'enabled_kerberoast_actions',
                                                                              'restored_kerberoast_actions')],
                  'event_4769': a3['kerberoast']['event'], 'claims': {'acl': a3['acl']['claim'], 'kerberoast': a3['kerberoast']['claim']},
                  'baseline_addmember_rank': a3['acl_choke_ranking']['baseline_addmember_rank']}

    gate_rows = {r['template']: r for r in dev['rows'] if r['graph_seed'] == 2026102601}
    cluster_rows = []
    for name in ('t1_admin_vs_acl', 't2_two_step_prefix', 't3_admin_vs_acl_variant'):
        r = gate_rows[name]
        cluster_rows.append({'cluster': name, 'fingerprint': r['structural_cluster'], 'adaptive_gap': round(r['adaptive_value_gap'], 4),
                             'policy_claim': 'supported', 'choke_claim': '', 'source': sources['v2_2_development_gate']})
    for g in ext['gate']:
        q = next(c for c in ext['q_validation'] if c['cluster'] == g['template'])
        cluster_rows.append({'cluster': g['template'], 'fingerprint': g['audit']['structural_cluster'],
                             'adaptive_gap': round(g['audit']['adaptive_value_gap'], 4),
                             'policy_claim': 'supported' if q['gate']['pass'] else 'not_supported_gate_failed',
                             'choke_claim': 'primary', 'source': sources['v2_2_structural_extension']})

    summary = {'run_id': run_id, 'release': 'review2', 'evidence_basis': 'V2.2 (closed); V2.3 appendix only',
               'v2_2_verdicts': verdict['verdicts'], 'primary_choke_point_claim': primary,
               'supported_policy_claim': supported, 'v23_ablation': ablation,
               'a3_real_lab': {k: a3_summary[k] for k in ('pass', 'q_rank_1_seeds', 'modeled_path', 'addmember_delta', 'kerberoast_actions')},
               'source_hashes': hashes}
    run_dir.mkdir(parents=True)
    (run_dir / 'summary.json').write_text(json.dumps(summary, indent=1), encoding='utf-8')
    write_csv(run_dir / 'method_comparison.csv', method_rows)
    write_csv(run_dir / 'choke_point_metrics.csv', choke_rows)
    write_csv(run_dir / 'structural_clusters.csv', cluster_rows)
    (run_dir / 'a3_validation.json').write_text(json.dumps({**a3_summary, 'source': sources['a3_validation'],
                                                            'sha256': hashes[sources['a3_validation']]}, indent=1), encoding='utf-8')
    (run_dir / 'limitations.json').write_text(json.dumps(limitations, indent=1), encoding='utf-8')
    readme = io.StringIO()
    readme.write(f'# Review 2 release {run_id}\n\nBuilt only from hash-checked artifacts (see manifest.json `sources`).\n\n')
    readme.write(f"* Choke points (t4-t6): Q Hit@1 {primary['q_hit_at_1']['value']:.2f}, BFS/static Dijkstra "
                 f"{primary['baseline_hit_at_1']['value']:.2f}.\n")
    readme.write(f"* Policy (t1, t2, t3, t5): Q beats BFS {supported['q_wins_against']['bfs']['value']}, static Dijkstra "
                 f"{supported['q_wins_against']['static_dijkstra']['value']}, replanning Dijkstra "
                 f"{supported['q_wins_against']['replanning_dijkstra']['value']}.\n")
    readme.write(f"* A3: AddMember ranked first in {a3_summary['q_rank_1_seeds']['value']} Q seeds; ACE delta 0-1-0.\n")
    readme.write("* V2.3 is an ablation that failed confirmation; it is not a final configuration.\n\n"
                 "Limitations: limitations.json. Exact DP is an oracle. No remediation is produced.\n")
    (run_dir / 'README.md').write_text(readme.getvalue(), encoding='utf-8')
    pointer = rr.publish(RELEASE_ROOT, run_id, hashes)
    rr.validate(RELEASE_ROOT, ROOT)
    print(json.dumps(pointer, indent=1))
    return 0


if __name__ == '__main__':
    sys.exit(main())
