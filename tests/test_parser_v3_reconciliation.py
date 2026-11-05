"""GD7.1: the parser-v3 reconciliation baseline. Historical artifacts stay immutable and are never an expected value for the
current runtime; the runtime is compared with an artifact generated under a plan hashed BEFORE generation, and every
provenance mismatch fails closed with a specific code.
"""
import builtins
import copy
import hashlib
import json
import shutil
from pathlib import Path

import pytest
import yaml

from rladpath import graph_cache
from rladpath.experiment_v2 import reconciliation_v3 as rec
from rladpath.graph.capability_graph import build_multigraph

ROOT = Path(__file__).resolve().parents[1]


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


@pytest.fixture
def tree(tmp_path):
    """A copy of everything the plan fingerprints, so a test can tamper with it without touching the repository."""
    plan, _ = rec.load_plan()
    for rel in [*plan['code_fingerprints'], *plan['frozen_inputs'], *plan['historical_baseline']['artifacts']]:
        target = tmp_path / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / rel, target)
    shutil.copy(rec.PLAN_PATH, tmp_path / 'plan.yaml')
    shutil.copy(rec.SIDECAR_PATH, tmp_path / 'plan.sha256')
    return tmp_path


def check(tree, **kw):
    return rec.validate_plan(tree / 'plan.yaml', root=tree, sidecar=tree / 'plan.sha256', **kw)


def code_of(call):
    with pytest.raises(rec.ReconciliationError) as raised:
        call()
    return raised.value.code


# ------------------------------------------------------------------------------------- the plan


def test_the_real_plan_validates_and_is_a_compatibility_baseline_not_tuning():
    plan = rec.validate_plan()
    assert plan['parser_version'] == graph_cache.PARSER_VERSION == 'sharphound-loader-v3'
    assert 'runtime_compatibility_v3' in plan['purpose'] and 'Not tuning' in plan['purpose'] and plan['publication_decision'] is None
    assert 'official replacement' not in json.dumps(plan).replace('Not tuning, not an official replacement', '')
    assert plan['only_semantic_change'].startswith('AdminTo is created only from local-group identity')
    assert plan['groups']['choke_t4_t6']['source_zip_sha256'] == 'c35f66d88a14ea391de0c36c3536df6fa45b0a9a133b2215d62c7308bcd9be4f'
    assert plan['groups']['policy_t1_t3']['seeds'] == [21, 22, 23, 24, 25]


def test_the_plan_hash_is_recorded_in_a_sidecar_and_a_changed_plan_fails_closed(tree):
    assert check(tree)['id'] == 'v2_2_parser_v3_reconciliation_plan_v1'
    text = (tree / 'plan.yaml').read_text(encoding='utf-8')
    (tree / 'plan.yaml').write_text(text.replace('seeds:', 'seeds:  ', 1), encoding='utf-8')
    assert code_of(lambda: check(tree)) == 'plan_hash_mismatch'


def test_a_missing_plan_or_sidecar_fails_closed(tree):
    (tree / 'plan.sha256').unlink()
    assert code_of(lambda: check(tree)) == 'plan_sidecar_missing'
    (tree / 'plan.yaml').unlink()
    assert code_of(lambda: check(tree)) == 'plan_missing'


@pytest.mark.parametrize('rel', ['src/rladpath/graph/capability_graph.py', 'src/rladpath/actions/action_model.py',
                                 'src/rladpath/env/attack_path_env.py', 'src/rladpath/experiment_v2/adaptive_gate.py',
                                 'src/rladpath/evaluation/choke_point_ground_truth.py', 'src/rladpath/graph_cache.py'])
def test_changing_the_parser_builder_or_evaluator_hash_makes_validation_fail(tree, rel):
    with open(tree / rel, 'ab') as handle:
        handle.write(b'\n# changed\n')
    assert code_of(lambda: check(tree)) == 'builder_fingerprint_mismatch'


@pytest.mark.parametrize('rel', ['configs/v2_2_risk_freeze.yaml', 'configs/v2_2_q_config_frozen_v1.yaml', 'configs/v2_2_pilot_gate_amendment_v1.yaml',
                                 'configs/evaluation/v2_2_controlled_demo_tasks.json'])
def test_changing_a_frozen_input_makes_validation_fail(tree, rel):
    with open(tree / rel, 'ab') as handle:
        handle.write(b'\n# changed\n')
    assert code_of(lambda: check(tree)) == 'frozen_input_changed'


def test_a_changed_historical_artifact_is_detected():
    plan = rec.validate_plan()
    for rel, recorded in plan['historical_baseline']['artifacts'].items():
        assert sha(ROOT / rel) == recorded, rel                      # the history is exactly what the plan locked


def test_a_historical_artifact_that_changes_makes_validation_fail(tree):
    rel = next(iter(rec.load_plan()[0]['historical_baseline']['artifacts']))
    with open(tree / rel, 'ab') as handle:
        handle.write(b' ')
    assert code_of(lambda: check(tree)) == 'historical_artifact_changed'
    check(tree, check_history=False)                                  # the runtime loader does not need to read history


def test_the_output_directory_can_never_overlap_historical_artifacts(tree):
    plan = yaml.safe_load((tree / 'plan.yaml').read_text(encoding='utf-8'))
    for bad in ('outputs/v2_2/extension/20261024T100057Z', 'outputs/v2_2', 'outputs/v2_2/parser_v3', 'outputs/v2_1/x', 'outputs/v2_2'):
        assert code_of(lambda: rec.check_output_dir(bad, plan)) == 'output_overlaps_history', bad
    assert rec.check_output_dir(plan['output_dir'], plan) is None
    assert not plan['output_dir'].startswith('outputs/v2_2/')


# ------------------------------------------------------------------------------------- generation (fake analyzer, tmp tree)


def fake_result(task, qdp=0.95):
    return {'policyComparison': {'qOverDpMean': qdp, 'qOverDpWorstSeed': qdp - 0.01, 'exactValues': {'dp': 10.0, 'staticDijkstra': 9.0, 'replanningDijkstra': 9.5},
                                 'winTieLoss': {'static_dijkstra': {'win': 5, 'tie': 0, 'loss': 0}}},
            'qualityGate': {'policyGate': {'pass': True, 'means': {'q_over_dp': qdp}, 'checks': {}}, 'discriminative': True,
                            'adaptiveValueGap': 1.0, 'policySwitchStates': 3},
            'training': {'seeds': [1, 2], 'episodesPerSeed': 10},
            'methods': {'q_learning': {'seedValues': [{'seed': 1}, {'seed': 2}]}},
            'claimScope': {'policyClaim': 'diagnostic_only', 'chokePointClaim': 'not_applicable'},
            'chokePointComparison': None}


def run_generation(tree, **kw):
    return rec.generate(plan_path=tree / 'plan.yaml', sidecar=tree / 'plan.sha256', root=tree,
                        analyze=lambda task_id, group: fake_result(task_id), prepare=lambda group: None, now='T', **kw)


def test_generation_writes_a_sealed_artifact_with_plan_hash_fingerprints_and_provenance(tree):
    path = run_generation(tree)
    body = json.loads(path.read_text(encoding='utf-8'))
    plan, plan_sha = rec.load_plan(tree / 'plan.yaml', tree / 'plan.sha256')
    assert body['plan_sha256'] == plan_sha and body['purpose'] == 'runtime_compatibility_v3' and body['publication_decision'] is None
    assert body['parser_version'] == 'sharphound-loader-v3' and body['code_fingerprints'] == plan['code_fingerprints']
    assert set(body['tasks']) == {t for g in plan['groups'].values() for t in g['tasks']}
    assert body['legacy_baseline_provenance']['builder_semantics'].startswith('legacy')
    assert body['seeds'] == {g: v['seeds'] for g, v in plan['groups'].items()}
    assert rec.verify_seal(body)
    assert rec.load_artifact(tree / 'plan.yaml', root=tree, sidecar=tree / 'plan.sha256')['plan_sha256'] == plan_sha


def test_generation_happens_exactly_once(tree):
    run_generation(tree)
    assert code_of(lambda: run_generation(tree)) == 'output_exists'


def test_generation_refuses_when_the_plan_or_the_builder_no_longer_match(tree):
    with open(tree / 'src/rladpath/graph/capability_graph.py', 'ab') as handle:
        handle.write(b'\n# drift\n')
    assert code_of(lambda: run_generation(tree)) == 'builder_fingerprint_mismatch'
    assert not (tree / rec.load_plan()[0]['output_dir']).exists()


def test_generation_never_changes_a_historical_artifact_and_does_not_copy_its_numbers(tree):
    before = {rel: sha(tree / rel) for rel in rec.load_plan()[0]['historical_baseline']['artifacts']}
    body = json.loads(run_generation(tree).read_text(encoding='utf-8'))
    assert before == {rel: sha(tree / rel) for rel in before}
    # the new numbers are the analyzer's (0.95), whatever the history says
    assert all(t['policyComparison']['qOverDpMean'] == 0.95 for t in body['tasks'].values())


def test_the_differences_section_names_the_cause_and_reports_changes_honestly(tree):
    body = json.loads(run_generation(tree).read_text(encoding='utf-8'))
    diff = body['differences_vs_historical']
    assert diff['cause'] == 'removal of name-based AdminTo inference (graph semantics legacy -> parser v3)'
    t1 = diff['tasks']['t1_admin_vs_acl']
    assert t1['q_over_dp']['v3'] == 0.95 and t1['q_over_dp']['historical'] != 0.95 and t1['q_over_dp']['changed'] is True


def test_a_claim_that_no_longer_holds_is_recorded_as_such_not_adjusted(tree):
    body = json.loads(run_generation(tree).read_text(encoding='utf-8'))
    claims = body['claim_migration']['t1_admin_vs_acl']
    assert claims['v3_policy_claim'] == 'diagnostic_only' and claims['historical_claim_scope'] == 'legacy_builder'
    assert 'thresholds_changed' not in json.dumps(claims) or claims.get('thresholds_changed') is False


# ------------------------------------------------------------------------------------- loading the artifact fails closed


@pytest.fixture
def sealed(tree):
    run_generation(tree)
    path = tree / rec.load_plan()[0]['output_dir'] / 'reconciliation_result.json'
    return tree, path


def load(tree):
    return rec.load_artifact(tree / 'plan.yaml', root=tree, sidecar=tree / 'plan.sha256')


def test_a_missing_artifact_fails_closed_with_a_provenance_error(tree):
    assert code_of(lambda: load(tree)) == 'artifact_missing'


def test_a_tampered_artifact_fails_closed(sealed):
    tree, path = sealed
    body = json.loads(path.read_text(encoding='utf-8'))
    body['tasks']['t1_admin_vs_acl']['policyComparison']['qOverDpMean'] = 1.0
    path.write_text(json.dumps(body), encoding='utf-8')
    assert code_of(lambda: load(tree)) == 'artifact_hash_mismatch'


@pytest.mark.parametrize('field,value,code', [('parser_version', 'sharphound-loader-v2', 'parser_version_mismatch'),
                                              ('plan_sha256', '0' * 64, 'plan_hash_mismatch'),
                                              ('purpose', 'official_replacement', 'artifact_purpose_invalid')])
def test_an_artifact_with_other_provenance_is_rejected_even_when_resealed(sealed, field, value, code):
    tree, path = sealed
    body = json.loads(path.read_text(encoding='utf-8'))
    body[field] = value
    path.write_text(json.dumps(rec.seal(body)), encoding='utf-8')
    assert code_of(lambda: load(tree)) == code


def test_an_artifact_built_with_another_builder_fingerprint_is_rejected(sealed):
    tree, path = sealed
    body = json.loads(path.read_text(encoding='utf-8'))
    key = 'src/rladpath/graph/capability_graph.py'
    body['code_fingerprints'][key] = '1' * 64
    path.write_text(json.dumps(rec.seal(body)), encoding='utf-8')
    assert code_of(lambda: load(tree)) == 'builder_fingerprint_mismatch'


def test_the_runtime_loader_never_opens_a_historical_artifact(sealed, monkeypatch):
    tree, _ = sealed
    historical = {str((tree / rel).resolve()) for rel in rec.load_plan(tree / 'plan.yaml', tree / 'plan.sha256')[0]['historical_baseline']['artifacts']}
    opened = []
    real_open, real_read_bytes, real_read_text = builtins.open, Path.read_bytes, Path.read_text
    monkeypatch.setattr(builtins, 'open', lambda f, *a, **k: (opened.append(str(Path(f).resolve())), real_open(f, *a, **k))[1])
    monkeypatch.setattr(Path, 'read_bytes', lambda self: (opened.append(str(self.resolve())), real_read_bytes(self))[1])
    monkeypatch.setattr(Path, 'read_text', lambda self, *a, **k: (opened.append(str(self.resolve())), real_read_text(self, *a, **k))[1])
    load(tree)
    assert not (historical & set(opened))


def test_expected_values_come_only_from_the_artifact(sealed):
    tree, _ = sealed
    body = load(tree)
    assert rec.expected_task(body, 't1_admin_vs_acl')['policyComparison']['qOverDpMean'] == 0.95
    assert code_of(lambda: rec.expected_task(body, 't9_nope')) == 'task_not_in_artifact'


# ------------------------------------------------------------------------------------- no legacy builder, no name inference


def test_no_source_code_path_uses_the_builder_of_the_legacy_commit():
    for path in (ROOT / 'src').rglob('*.py'):
        text = path.read_text(encoding='utf-8')
        assert 'af3bb64' not in text, path
        assert 'git show' not in text or 'capability_graph' not in text, path


def test_parser_v3_never_creates_admin_to_from_name_only_local_groups():
    def computer(sid, groups):
        return {'ObjectIdentifier': sid, 'Properties': {'name': sid, 'enabled': True}, 'Aces': [], 'LocalGroups': groups}
    user = {'ObjectIdentifier': 'U-1', 'Properties': {'name': 'U', 'enabled': True}, 'Aces': []}
    results = [{'ObjectIdentifier': 'U-1'}]
    cases = [[{'Name': 'ADMINISTRATORS@LAB', 'Results': results}],                                    # name only
             [{'ObjectIdentifier': 'OTHER-544', 'Name': 'Administrators', 'Results': results}],      # -544 of another prefix, admin-like name
             [{'ObjectIdentifier': 'C1-545', 'Name': 'Administrators', 'Results': results}]]          # wrong RID, admin-like name
    for groups in cases:
        graph = build_multigraph({'users': [user], 'groups': [], 'computers': [computer('C1', groups)], 'domains': [], 'gpos': [], 'ous': [],
                                  'containers': []}, action_model_version='a3-capabilities-v2')
        assert not [1 for _, _, e in graph.edges(data=True) if e.get('relation') == 'AdminTo'], groups
    ok = build_multigraph({'users': [user], 'groups': [], 'computers': [computer('C1', [{'ObjectIdentifier': 'C1-544', 'Name': 'x', 'Results': results}])],
                           'domains': [], 'gpos': [], 'ous': [], 'containers': []}, action_model_version='a3-capabilities-v2')
    assert [(u, v) for u, v, e in ok.edges(data=True) if e.get('relation') == 'AdminTo'] == [('U-1', 'C1')]
