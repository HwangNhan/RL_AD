"""Aggregate the verified-choke evidence: 41 registered tasks (task_results/) + Demo1/Demo2 job results (store).
Writes CANDIDATE_COVERAGE.csv, TASK_VERIFICATION.csv, VERIFIED_CHOKES.csv, POLICY_HOTSPOTS.csv, REMEDIATION_SETS.csv and
ADSYNTH_41_TASK_REPORT.json into --out. Usage: ... --out DIR [--demo Demo1=JOB --demo Demo2=JOB]"""
import argparse
import csv
import json
from pathlib import Path
import sys

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'src'))


def _read(path):
    from importlib.util import module_from_spec, spec_from_file_location
    spec = spec_from_file_location('runner', ROOT / 'scripts/r3_probes/v4_verified_choke_run.py')
    runner = module_from_spec(spec); spec.loader.exec_module(runner)
    return runner.read_verified(path)


def _write_csv(path, header, rows):
    with open(path, 'w', encoding='utf8', newline='') as f:
        w = csv.writer(f, lineterminator='\n'); w.writerow(header); w.writerows(rows)


def check_report_consistency(report):
    """Mandatory internal consistency of ADSYNTH_41_TASK_REPORT.json. Returns the list of violated rules (empty = ok)."""
    counts = report['single_edge_choke_status_counts']
    bad = []
    if len(report['tasks_without_single_edge_choke']) != counts.get('NO_SINGLE_EDGE_STRUCTURAL_CHOKE', 0):
        bad.append('len(tasks_without_single_edge_choke) != count NO_SINGLE_EDGE_STRUCTURAL_CHOKE')
    if counts.get('FOUND', 0) + counts.get('NO_SINGLE_EDGE_STRUCTURAL_CHOKE', 0) != report['tasks']:
        bad.append('FOUND + NO_SINGLE_EDGE_STRUCTURAL_CHOKE != tasks')
    if report['state_limit_not_checked'] != 0:
        bad.append('state_limit_not_checked != 0')
    if report['inconclusive_total'] != 0 or report['full_model_check_counts']['inconclusive_cut_sets_or_pairs'] != 0:
        bad.append('inconclusive results present')
    if report['chokes_full_model_proven'] != report['verified_chokes_total']:
        bad.append('a reported choke is not FULL_MODEL_PROVEN')
    per_task_none = sorted(p['scope'] for p in report['per_task'] if p['singleEdgeChokeStatus'] == 'NO_SINGLE_EDGE_STRUCTURAL_CHOKE')
    if per_task_none != sorted(x['scope'] for x in report['tasks_without_single_edge_choke']):
        bad.append('tasks_without_single_edge_choke differs from per_task statuses')
    if report['coverage_complete_tasks'] != report['tasks']:
        bad.append('coverage incomplete on some task')
    return bad


def main(argv=None):
    p = argparse.ArgumentParser(); p.add_argument('--out', required=True); p.add_argument('--demo', action='append', default=[])
    args = p.parse_args(argv)
    out = Path(args.out)
    scopes = []
    for i in range(41):
        rec = _read(out / 'task_results' / f'task_{i:02d}.json')
        if rec is None:
            raise SystemExit(f'task {i} missing or not verified')
        scopes.append((f'ADSYNTH_TASK_{i:02d}', rec['profile'], rec['verification'], rec))
    if args.demo:
        from rladpath.api import grounded_v4_api as api
        for spec in args.demo:
            name, job = spec.split('=')
            row, result = api._completed(job)
            scopes.append((name.upper(), 'FULL_PROFILE (demo upload, not part of 615)', result['choke_verification'],
                           {'runtime_seconds': result['choke_verification']['coverage'].get('runtimeSeconds'), 'gates': None, 'job': job}))
    cov, tasks, chokes, hot, sets = [], [], [], [], []
    for scope, profile, v, rec in scopes:
        c = v.get('coverage', {})
        cov.append([scope, profile, v['status'], c.get('totalRegistryActions'), c.get('eligible'), c.get('excluded'),
                    json.dumps(c.get('excludedByReason', {}), sort_keys=True), c.get('verified'), c.get('inconclusive'),
                    c.get('singleEdgeSearch'), c.get('pairSearch'), c.get('complete'), c.get('counterfactualsRun')])
        edges = v.get('edges', [])
        count = lambda cls: sum(1 for r in edges if r['classification'] == cls)
        lvl = lambda rows, val: sum(1 for r in rows if r.get('verificationLevel') == val)
        tasks.append([scope, profile, v['baseline'].get('status'), v['baseline'].get('dStar'), c.get('eligible'),
                      lvl(v.get('verifiedStructuralChokes', []), 'FULL_MODEL_PROVEN'), c.get('verifiedInCertifiedSliceOnly', 0),
                      c.get('stateLimitNotChecked', 0), len(v.get('inconclusive', [])) + len(v.get('inconclusiveCutSets', [])),
                      count('VERIFIED_STRUCTURAL_ACTION_CHOKE'), count('HIGH_IMPACT_REMEDIATION_EDGE'), count('POLICY_HOTSPOT_ONLY'),
                      count('NO_MEASURED_EFFECT'), count('INCONCLUSIVE_VERIFICATION'), v.get('singleEdgeChokeStatus'),
                      len(v.get('verifiedMinimalCutSets', [])), c.get('complete'), rec.get('runtime_seconds'),
                      rec.get('peak_working_set_bytes'), json.dumps(rec.get('gates'), sort_keys=True) if rec.get('gates') else ''])
        for r in v.get('verifiedStructuralChokes', []):
            chokes.append([scope, r['edgeKey'], r['actionId'], r['sourceName'], r['sourceSid'], r['actionType'], r['relation'],
                           r['targetName'], r['targetSid'], r['baselineReachable'], r['reachableAfter'], r['baselineDStar'], r['dStarAfter'],
                           r['baselinePGoal'], r['pGoalAfter'], r['deltaPGoal'], r['baselineValue'], r['valueAfter'], r['deltaValue'],
                           r.get('fullModelCheck'), r.get('proofMethod'), r.get('verificationLevel'), ';'.join(r['usedByPolicies'])])
        for method, rows in v.get('policyHotspotsByMethod', {}).items():
            for h in rows:
                hot.append([scope, method, h['rank'], h['actionId'], h.get('edgeKey'), h['occupancy'], h['inRemediationSet'],
                            h['verificationClassification'], h.get('reachableAfter'), h.get('deltaPGoal'), h.get('deltaValue')])
        for s in v.get('remediationSets', []):
            sets.append([scope, s['method'], ';'.join(s['blockedEdgeIds']), s.get('status'), s.get('setReachableAfter'), s.get('setEffective'),
                         s.get('setMinimal'), ';'.join(s.get('minimalSubset') or []), ';'.join(s.get('redundantEdgeIds') or []),
                         ';'.join(s.get('bypassWitness') or []), s.get('bypassWitnessReplay'), s.get('setDeltaPGoal'), s.get('setDeltaValue'),
                         s.get('fullModelCheck'), s.get('proofMethod'), s.get('verificationLevel'), s.get('minimalityProofLevel')])
    _write_csv(out / 'CANDIDATE_COVERAGE.csv', ['scope', 'profile', 'status', 'total_registry_actions', 'eligible', 'excluded', 'excluded_by_reason',
               'verified', 'inconclusive', 'single_edge_search', 'pair_search', 'complete', 'counterfactuals_run'], cov)
    _write_csv(out / 'TASK_VERIFICATION.csv', ['scope', 'profile', 'baseline_status', 'd_star', 'candidates', 'chokes_full_model_proven',
               'verified_in_certified_slice_only', 'state_limit_not_checked', 'inconclusive_total', 'verified_chokes', 'high_impact',
               'hotspot_only', 'no_measured_effect', 'inconclusive', 'single_edge_choke_status', 'verified_minimal_cut_sets', 'coverage_complete',
               'runtime_seconds', 'peak_working_set_bytes', 'gates'], tasks)
    _write_csv(out / 'VERIFIED_CHOKES.csv', ['scope', 'edge_key', 'action_id', 'source_name', 'source_sid', 'action_type', 'relation', 'target_name',
               'target_sid', 'baseline_reachable', 'reachable_after', 'baseline_d_star', 'd_star_after', 'baseline_p_goal', 'p_goal_after',
               'delta_p_goal', 'baseline_value', 'value_after', 'delta_value', 'full_model_check', 'proof_method', 'verification_level',
               'used_by_policies'], chokes)
    _write_csv(out / 'POLICY_HOTSPOTS.csv', ['scope', 'method', 'rank', 'action_id', 'edge_key', 'occupancy', 'in_remediation_set',
               'verification_classification', 'reachable_after', 'delta_p_goal', 'delta_value'], hot)
    _write_csv(out / 'REMEDIATION_SETS.csv', ['scope', 'method', 'blocked_edge_ids', 'status', 'set_reachable_after', 'set_effective', 'set_minimal',
               'minimal_subset', 'redundant_edge_ids', 'bypass_witness', 'bypass_witness_replay', 'set_delta_p_goal', 'set_delta_value',
               'full_model_check', 'proof_method', 'verification_level', 'minimality_proof_level'], sets)
    ad = [s for s in scopes if s[0].startswith('ADSYNTH')]
    from rladpath.env.goal_a_v4.facts import facts_from_adsynth
    names = facts_from_adsynth(ROOT / 'datasets/ad_final_adsynth_v2.jsonl')[0].base.names
    gates = {}
    for _, _, _, rec in ad:
        for k, val in (rec.get('gates') or {}).items():
            gates.setdefault(k, []).append(val)
    def tally(rows):
        counts = {}
        for r in rows:
            key = r.get('fullModelCheck') or 'NONE'
            if key == 'FULL_MODEL_UNREACHABLE':
                key += ':' + str(r.get('proofMethod'))
            counts[key] = counts.get(key, 0) + 1
        return counts
    all_chokes = [r for s in ad for r in s[2]['verifiedStructuralChokes']]
    all_cuts = [c for s in ad for c in s[2]['verifiedMinimalCutSets']]
    report = {'contract': 'goal-a-v4-verified-choke-v1', 'tasks': len(ad), 'manifest_seed_for_metrics': 20261104,
              'full_model_check_counts': {'verified_chokes': tally(all_chokes), 'verified_minimal_cut_sets': tally(all_cuts),
                                          'remediation_sets': tally([x for s in ad for x in s[2]['remediationSets']]),
                                          'inconclusive_edges': sum(len(s[2]['inconclusive']) for s in ad),
                                          'inconclusive_cut_sets_or_pairs': sum(len(s[2].get('inconclusiveCutSets', [])) for s in ad)},
              'chokes_full_model_proven': sum(1 for r in all_chokes if r.get('verificationLevel') == 'FULL_MODEL_PROVEN'),
              'chokes_verified_in_certified_slice_only': 0,
              'state_limit_not_checked': sum(s[2]['coverage'].get('stateLimitNotChecked', 0) for s in ad),
              'training': 'none (no Q table trained; registered Q remediation sets taken from rows q_seed 101..105)',
              'status_counts': {k: sum(1 for s in ad if s[2]['status'] == k) for k in sorted({s[2]['status'] for s in ad})},
              'single_edge_choke_status_counts': {k: sum(1 for s in ad if s[2].get('singleEdgeChokeStatus') == k)
                                                  for k in sorted({s[2].get('singleEdgeChokeStatus') for s in ad})},
              'coverage_complete_tasks': sum(1 for s in ad if s[2]['coverage'].get('complete')),
              'candidates_total': sum(s[2]['coverage'].get('eligible', 0) for s in ad),
              'verified_chokes_total': sum(len(s[2]['verifiedStructuralChokes']) for s in ad),
              'inconclusive_total': sum(len(s[2]['inconclusive']) for s in ad),
              'tasks_without_single_edge_choke': [
                  {'scope': s[0], 'task_index': s[3]['task_index'], 'profile': s[1], 'entry': s[3]['entry'], 'target': s[3]['target'],
                   'entryName': names.get(s[3]['entry']), 'targetName': names.get(s[3]['target']),
                   'candidates': s[2]['coverage'].get('eligible'), 'verifiedMinimalCutSets': len(s[2]['verifiedMinimalCutSets']),
                   'pairSearch': s[2]['coverage'].get('pairSearch')}
                  for s in ad if s[2].get('singleEdgeChokeStatus') == 'NO_SINGLE_EDGE_STRUCTURAL_CHOKE'],
              'inconclusive_tasks': [s[0] for s in ad if s[2]['status'] != 'VERIFIED'],
              'gates_all_true': {k: all(v is True for v in vals) for k, vals in gates.items()},
              'registered_proposal_consistency_all_true': all(all((rec.get('registered_proposal_consistency') or {}).values()) for _, _, _, rec in ad),
              'runtime_seconds_total': round(sum(rec.get('runtime_seconds') or 0 for _, _, _, rec in ad), 1),
              'peak_working_set_bytes_max': max((rec.get('peak_working_set_bytes') or 0) for _, _, _, rec in ad),
              'per_task': [{'scope': s[0], 'profile': s[1], 'status': s[2]['status'], 'singleEdgeChokeStatus': s[2].get('singleEdgeChokeStatus'),
                            'dStar': s[2]['baseline'].get('dStar'), 'candidates': s[2]['coverage'].get('eligible'),
                            'verifiedChokes': [f"{r['sourceName']} -{r['actionType']}-> {r['targetName']}" for r in s[2]['verifiedStructuralChokes']],
                            'cutSets': len(s[2]['verifiedMinimalCutSets']), 'coverage': s[2]['coverage'], 'runtime_seconds': s[3].get('runtime_seconds'),
                            'peak_working_set_bytes': s[3].get('peak_working_set_bytes'), 'gates': s[3].get('gates'),
                            'registered_proposal_consistency': s[3].get('registered_proposal_consistency'),
                            'remediationSets': [{k: x.get(k) for k in ('method', 'setReachableAfter', 'setEffective', 'setMinimal', 'setDeltaPGoal')}
                                                for x in s[2]['remediationSets']]} for s in ad]}
    report['consistency_violations'] = check_report_consistency(report)
    if report['consistency_violations']:
        raise SystemExit('report consistency failed: ' + '; '.join(report['consistency_violations']))
    (out / 'ADSYNTH_41_TASK_REPORT.json').write_text(json.dumps(report, indent=1, ensure_ascii=False), encoding='utf8')
    print(json.dumps({k: v for k, v in report.items() if k != 'per_task'}, indent=1))


if __name__ == '__main__':
    main()
