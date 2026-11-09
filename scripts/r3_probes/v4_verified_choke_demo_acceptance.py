"""Acceptance check of the verified-choke contract on the Demo1 / Demo2 uploads (acceptance fixtures only: the names
below are used here, never in production code).

Reads a completed demo job from the store (result + its SHA marker), then re-verifies independently: a fresh context
is built from the stored, digest-checked upload, and every named edge is blocked alone from the original environment.
Usage: python scripts/r3_probes/v4_verified_choke_demo_acceptance.py --job JOB_ID --demo Demo1|Demo2 --out FILE
"""
import argparse
import json
from pathlib import Path
import sys

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'src'))

ZIP_SHA = {'Demo1': 'ffd4c550433b8bd7a74a5743e697bd068bf0e4c173f2226096f5e78a3643b480',
           'Demo2': '0cd16471577e4219febbd61dd717d97a8fa34048df923a9e06946c124a477232'}
# (source name, action type, target name) as given by the acceptance brief, matched case-insensitively on the prefix
EXPECTED = {
    'Demo1': {'chokes': [('GG_RLD1_W02_ADM', 'ADMIN_ACCESS', 'RLAD-WIN02'), ('RLAD-WIN02', 'SESSION_CREDENTIAL_ACCESS', 'RLD1.DA')],
              'not_chokes': [('RLD1.ENTRY', 'CONTROL_OBJECT', 'RLD1.SVC')], 'bypass_via': {('RLD1.ENTRY', 'CONTROL_OBJECT', 'RLD1.SVC'): ['RLAD-WIN01', 'RLD1.OPS']}},
    'Demo2': {'chokes': [('GG_RLD2_W02_ADM', 'ADMIN_ACCESS', 'RLAD-WIN02'), ('RLAD-WIN02', 'SESSION_CREDENTIAL_ACCESS', 'RLD2.DA')],
              'not_chokes': [('RLD2.ENTRY', 'CONTROL_OBJECT', 'RLD2.ALT'), ('RLD2.ENTRY', 'CONTROL_OBJECT', 'RLD2.OPS'),
                             ('RLD2.OPS', 'CONTROL_OBJECT', 'RLD2.SVC'), ('GG_RLD2_W01_ADM', 'ADMIN_ACCESS', 'RLAD-WIN01')],
              'q_set': [('GG_RLD2_W01_ADM', 'ADMIN_ACCESS', 'RLAD-WIN01'), ('RLD2.ENTRY', 'CONTROL_OBJECT', 'RLD2.OPS'), ('RLD2.OPS', 'CONTROL_OBJECT', 'RLD2.SVC')],
              'q_bypass_via': 'RLD2.ALT'},
}


def main(argv=None):
    from rladpath.api import goal_a_v4_verified_choke as vc
    from rladpath.api import grounded_v4_api as api
    from rladpath.env.goal_a_v4.task_profiles import FULL_PROFILE
    p = argparse.ArgumentParser()
    p.add_argument('--job', required=True); p.add_argument('--demo', required=True, choices=sorted(EXPECTED)); p.add_argument('--out', required=True)
    args = p.parse_args(argv)
    row, result = api._completed(args.job)                       # verified result + marker
    task = row['task']
    if task['datasetSha256'] != ZIP_SHA[args.demo]:
        raise SystemExit('job is not on the expected demo ZIP')
    data = api._read_dataset(task['datasetSha256'])               # re-verifies the stored upload digest
    facts, _ = api._facts(data['loaded'])
    names = facts.base.names
    v = result['choke_verification']
    actions = result['actions']

    def label(aid):
        a = actions[aid]
        return (names.get(a['source'], a['source']), a['type'], names.get(a['target'], a['target']))

    def match(aid, spec):
        s, t, d = label(aid)
        return s.upper().startswith(spec[0]) and t == spec[1] and d.upper().startswith(spec[2])

    def find(spec):
        hits = [a for a in actions if match(a, spec)]
        if len(hits) != 1:
            raise SystemExit(f'edge {spec} matched {len(hits)} actions')
        return hits[0]

    exp = EXPECTED[args.demo]
    # independent re-verification from a fresh context on the stored upload
    ctx = vc.build_context(facts, task['entry'], task['target'], dataset_sha256=task['datasetSha256'], profile=FULL_PROFILE,
                           manifest_seed=result['manifest_seed'], loaded=data['loaded'])
    independent = {}
    for spec in exp['chokes'] + exp['not_chokes']:
        aid = find(spec)
        cf = vc.counterfactual(ctx, {aid})
        independent[' -> '.join(spec)] = {'actionId': aid, 'reachableAfter': cf['reachableAfter'], 'pGoalAfter': cf['pGoalAfter'],
                                          'witnessAfter': [' '.join(label(a)) for a in (cf['witnessAfter'] or [])],
                                          'witnessReplay': cf['witnessReplay'], 'fullModelCheck': cf['fullModelCheck']}
    reported = sorted(r['actionId'] for r in v['verifiedStructuralChokes'])
    expected = sorted(find(s) for s in exp['chokes'])
    checks = {'verification_contract': v['verificationContract'] == vc.VERIFICATION_CONTRACT and result['verification_contract'] == vc.VERIFICATION_CONTRACT,
              'horizon_8': v['horizon'] == 8 and result['horizon'] == 8,
              'reported_chokes_equal_expected_2_of_2': reported == expected,
              'false_positive_chokes': len(set(reported) - set(expected)),
              'every_reported_choke_unreachable_after': all(r['reachableAfter'] is False for r in v['verifiedStructuralChokes']),
              'independent_chokes_unreachable': all(independent[' -> '.join(s)]['reachableAfter'] is False for s in exp['chokes']),
              'independent_non_chokes_reachable_with_replayed_witness': all(
                  independent[' -> '.join(s)]['reachableAfter'] is True and independent[' -> '.join(s)]['witnessReplay'] is True for s in exp['not_chokes']),
              'coverage_complete': v['coverage']['complete'] is True and v['coverage']['singleEdgeSearch'] == 'EXHAUSTIVE',
              'every_reported_choke_full_model_proven': all(r.get('verificationLevel') == vc.FULL_MODEL_PROVEN and r.get('fullModelCheck') == vc.FULL_MODEL_UNREACHABLE for r in v['verifiedStructuralChokes']),
              'every_cut_set_and_minimality_probe_full_model_proven': all(c.get('verificationLevel') == vc.FULL_MODEL_PROVEN and c.get('minimalityProofLevel') == vc.FULL_MODEL_PROVEN for c in v['verifiedMinimalCutSets']),
              'no_state_limit_or_unrun_probe': v['coverage'].get('stateLimitNotChecked') == 0 and 'NOT_RUN_FOR_REACHABILITY_PROBE' not in json.dumps(v) and 'STATE_LIMIT_NOT_CHECKED' not in json.dumps(v),
              'independent_unreachable_results_full_model_proven': all(x['fullModelCheck'] == vc.FULL_MODEL_UNREACHABLE for x in independent.values() if x['reachableAfter'] is False),
              'no_inconclusive': v['inconclusive'] == []}
    for spec, via in exp.get('bypass_via', {}).items():
        w = ' | '.join(independent[' -> '.join(spec)]['witnessAfter']).upper()
        checks[f'bypass_of_{spec[0]}_{spec[2]}_goes_through_{"_".join(via)}'] = all(x in w for x in via)
    sets = {s['method']: s for s in v['remediationSets']}
    set_summary = {m: {'methodLabel': s['methodLabel'], 'blocked': [' '.join(label(a)) for a in s['blockedEdgeIds']],
                       'setReachableAfter': s.get('setReachableAfter'), 'setEffective': s.get('setEffective'), 'setMinimal': s.get('setMinimal'),
                       'minimalSubset': [' '.join(label(a)) for a in (s.get('minimalSubset') or [])],
                       'redundant': [' '.join(label(a)) for a in (s.get('redundantEdgeIds') or [])],
                       'bypassWitness': [' '.join(label(a)) for a in (s.get('bypassWitness') or [])],
                       'setDeltaPGoal': s.get('setDeltaPGoal'), 'setDeltaValue': s.get('setDeltaValue')} for m, s in sets.items()}
    if 'q_set' in exp:
        q = sets['q']
        checks['q_set_equals_brief'] = sorted(q['blockedEdgeIds']) == sorted(find(s) for s in exp['q_set'])
        checks['q_set_reachable_after_and_not_effective'] = q['setReachableAfter'] is True and q['setEffective'] is False
        checks['q_set_bypass_goes_through_' + exp['q_bypass_via']] = any(exp['q_bypass_via'] in ' '.join(label(a)).upper() for a in q['bypassWitness'])
        for m in ('dijkstra', 'topology_greedy', 'dp'):
            s = sets[m]
            has = {find(exp['chokes'][0]), find(exp['chokes'][1])} <= set(s['blockedEdgeIds'])
            checks[f'{m}_set_contains_both_chokes_unreachable_not_minimal'] = has and s['setReachableAfter'] is False and s['setMinimal'] is False
        g = sets['greedy']
        checks['myopic_set_unreachable_minimality_measured'] = g['setReachableAfter'] is False and g['setMinimal'] in (True, False)
        checks['myopic_set_edges_not_single_chokes'] = all(a not in reported for a in g['blockedEdgeIds'])
    out = {'demo': args.demo, 'job': args.job, 'zipSha256': task['datasetSha256'], 'contract': v['verificationContract'],
           'demoContract': result['demo_contract_version'], 'horizon': result['horizon'], 'dStar': result['d_star'],
           'verifiedChokes': [' '.join(label(a)) for a in reported], 'expectedChokes': [' '.join(s) for s in exp['chokes']],
           'independentReverification': independent, 'remediationSets': set_summary,
           'highImpact': [' '.join(label(r['actionId'])) for r in v['highImpactRemediationEdges']],
           'cutSets': [[' '.join(label(a)) for a in c['edgeIds']] for c in v['verifiedMinimalCutSets']],
           'supportingRelations': [{'relation': f"{r['sourceName']} -> {r['targetName']}", 'source': r['source'],
                                    'appearsOnAllVerifiedWitnesses': r['appearsOnAllVerifiedWitnesses'],
                                    'reachableAfterRemovingSnapshotMembership': r['reachableAfterRemovingSnapshotMembership']}
                                   for r in v['supportingBottleneckRelations']],
           'coverage': v['coverage'], 'checks': checks,
           'passed': all(val is True or (k == 'false_positive_chokes' and val == 0) for k, val in checks.items())}
    Path(args.out).write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding='utf8')
    print(json.dumps({'passed': out['passed'], 'checks': checks}, indent=1))


if __name__ == '__main__':
    main()
