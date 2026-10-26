import hashlib
import json
from pathlib import Path

import pytest
import yaml

from rladpath.evaluation.choke_point_targets import validate_task_semantics

ROOT = Path(__file__).resolve().parents[1]
LOCK_DIR = ROOT / 'outputs/adsynth_generation_candidates/20261023T175755Z'
pytestmark = pytest.mark.skipif(not (LOCK_DIR / 'RESULT.json').is_file(), reason='V2 generation run not present')


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


@pytest.fixture(scope='module')
def run():
    result = json.loads((LOCK_DIR / 'RESULT.json').read_text(encoding='utf-8'))
    folder = ROOT / 'outputs/choke_point_protocol_v2' / result['protocol_run']
    return {'dir': folder, 'result': result,
            'protocol': json.loads((folder / 'protocol.json').read_text(encoding='utf-8')),
            'manifest': json.loads((folder / 'discovery_manifest.json').read_text(encoding='utf-8'))}


def tasks(protocol, splits=('train', 'development', 'test')):
    return [t for s in splits for t in protocol[s + '_tasks']]


def test_protocol_is_exactly_8_4_4_with_unique_tasks(run):
    protocol = run['protocol']
    assert protocol['status'] == 'completed' and protocol['task_counts'] == {
        'total': 16, 'train': 8, 'development': 4, 'test': 4}
    assert [len(protocol[s + '_tasks']) for s in ('train', 'development', 'test')] == [8, 4, 4]
    assert len({t['task_id'] for t in tasks(protocol)}) == 16
    assert len({(t['dataset_id'], t['entry'], t['target']) for t in tasks(protocol)}) == 16


def test_every_task_meets_every_locked_gate(run):
    for task in tasks(run['protocol']):
        assert all(task['criteria'].values()), (task['task_id'], task['criteria'])
        s = task['structure']
        assert s['minimal_path_count'] >= 2 and s['internal_route_family_count'] >= 2
        assert s['internal_candidate_count'] >= 5 and s['hard_positive_count'] >= 1 and s['negative_count'] >= 2
        assert task['replay_validity'] == 1.0 and task['search_status'] == 'complete_reachable'
        assert task['limits']['max_states'] == 400000
        assert validate_task_semantics(task)


def test_target_and_entry_semantics_exclude_generic_groups(run):
    banned = ('GUESTS', 'REMOTE DESKTOP', 'PERFORMANCE', 'WINDOWS AUTHORIZATION', 'RDS ', 'EVERYONE', 'AUTHENTICATED')
    for task in tasks(run['protocol']):
        assert not any(word in task['target_name'].upper() for word in banned), task['target_name']
        assert task['target_security_class'] in ('tier0_group', 'high_privilege_group', 'domain_object',
                                                 'source_highvalue_object')
        assert task['entry_security_class'] in ('low_privilege_user', 'low_privilege_machine')
        assert task['entry_source_highvalue_property'] is False


def test_entries_are_disjoint_within_each_split_and_across_train_development(run):
    protocol = run['protocol']
    keys = [(t['dataset_id'], t['entry']) for t in tasks(protocol, ('train', 'development'))]
    assert len(set(keys)) == 12
    test_keys = [(t['dataset_id'], t['entry']) for t in protocol['test_tasks']]
    assert len(set(test_keys)) == 4 and len({t['target'] for t in protocol['test_tasks']}) >= 2


def test_test_split_is_a_separate_holdout_graph(run):
    protocol, manifest = run['protocol'], run['manifest']
    train_dev = {t['dataset_id'] for t in tasks(protocol, ('train', 'development'))}
    test = {t['dataset_id'] for t in protocol['test_tasks']}
    assert not train_dev & test and len(test) == 1
    td_fingerprints = {c['graph_fingerprint'] for c in manifest['datasets']['train_development']}
    assert manifest['datasets']['test']['graph_fingerprint'] not in td_fingerprints
    assert protocol['test_graph_holdout'] is True


def test_no_test_label_is_exported_or_used(run):
    folder, manifest = run['dir'], run['manifest']
    assert manifest['test_labels_exported'] is False and manifest['learned_or_planner_output_used'] is False
    assert manifest['selection_uses'] == 'structure_only'
    rows = json.loads((folder / 'ground_truth_train_dev.json').read_text(encoding='utf-8'))
    assert len(rows) == 12 and {r['split'] for r in rows} == {'train', 'development'}
    receipts = json.loads((folder / 'qualification_receipts.json').read_text(encoding='utf-8'))
    assert all(set(r) == {'task_id', 'split', 'dataset_id', 'structure', 'criteria'} for r in receipts)
    for task in run['protocol']['test_tasks']:
        assert 'candidates' not in task and 'paths' not in task


def test_not_published_and_hashes_are_consistent(run):
    folder, manifest = run['dir'], run['manifest']
    assert manifest['published'] is False
    assert not (folder.parent / 'current.json').exists()
    assert not (ROOT / 'configs/evaluation/adsynth_choke_point_protocol_v2.yaml').exists()
    for name, digest in manifest['files'].items():
        assert sha(folder / name) == digest, name


def test_registered_graphs_reload_with_the_recorded_fingerprints(run):
    from scripts.generate_choke_point_ground_truth import load_model
    from rladpath.evaluation import choke_point_ground_truth as gt
    contexts = [*run['manifest']['datasets']['train_development'], run['manifest']['datasets']['test']]
    for context in contexts:
        config, graph, actions = load_model(ROOT / 'configs/datasets' / f"{context['dataset_id']}.yaml")
        assert gt.graph_fingerprint(graph) == context['graph_fingerprint']
        assert gt.catalog_fingerprint(actions) == context['action_catalog_fingerprint']
        manifest = yaml.safe_load(Path(config['manifest']).read_text(encoding='utf-8'))
        assert manifest['integrity']['source_zip_sha256'] == context['source_zip_sha256']
        assert manifest['provenance']['source_type'] == 'synthetic_adsynth' and manifest['provenance']['empirical'] is False


def test_generation_followed_the_locked_plan(run):
    lock = json.loads((LOCK_DIR / 'PLAN_LOCK.json').read_text(encoding='utf-8'))
    plan_path = ROOT / 'configs/evaluation/adsynth_generation_plan_choke_v2.yaml'
    assert sha(plan_path) == lock['plan_sha256']
    plan = yaml.safe_load(plan_path.read_text(encoding='utf-8'))
    used = [c['seed'] for c in run['result']['candidates']]
    allowed = plan['seeds']['train_development'] + plan['seeds']['holdout']
    assert used == [2026102401, 2026102411] and set(used) <= set(allowed)
    assert len(used) <= plan['stopping_rule']['maximum_candidate_graphs'] == 8
    for seed in used:
        receipt = json.loads((LOCK_DIR / f'seed{seed}' / f'generation_receipt_seed{seed}.json').read_text(encoding='utf-8'))
        assert receipt['source_fingerprint_sha256'] == plan['adsynth']['source_fingerprint_sha256']
        assert receipt['source_unchanged'] is True and receipt['seed'] == seed


def test_duplicate_adsynth_files_were_not_registered():
    duplicates = {'89EA2CB00E27997B8211D7CC4995E6D692789165DA31C78EBC90C0CBEC5B941E'.lower(),
                  '069D3369A1EF21811396FD101DA966FCEE1571BB718CAA96FD8698919904B1FD'.lower()}
    for path in (ROOT / 'outputs/uploads').glob('*/snapshot/manifest.yaml'):
        manifest = yaml.safe_load(path.read_text(encoding='utf-8'))
        assert (manifest.get('provenance') or {}).get('source_sha256') not in duplicates


def test_path_discovery_protocol_v1_is_unchanged():
    assert sha(ROOT / 'outputs/adsynth_task_discovery/20261022T110335704132Z_12a47666/protocol.json') == (
        'b2390dc03a0ad54e57f4949aa7ade2515302eb4d8e5d8ff8466ad1961f2028d4')
    frozen = json.loads((ROOT / 'outputs/choke_point_ground_truth/20261023T163355Z/DIAGNOSTIC_STATUS.json')
                        .read_text(encoding='utf-8'))
    for relative, digest in frozen['frozen_hashes'].items():
        assert sha(ROOT / relative) == digest, relative
