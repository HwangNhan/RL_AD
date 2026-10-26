import hashlib
import json

import pytest

from scripts import discover_adsynth_tasks as cli
from tests.test_discover_adsynth_tasks import _two_path_fixture, _env
from rladpath.evaluation.adsynth_discovery import discover_alternative_paths


def test_search_state_budget_is_shared_by_alternative_attempts():
    graph, actions = _two_path_fixture()
    result = discover_alternative_paths(_env(graph, actions), max_states=3, max_seconds=2)
    assert result['expanded_states'] <= 3
    assert result['status'] == 'inconclusive'


def test_collection_limit_is_not_resource_exhaustion():
    graph, actions = _two_path_fixture()
    result = discover_alternative_paths(_env(graph, actions), max_states=100,
        max_seconds=2, max_paths_to_collect=2)
    assert result['status'] == 'found'
    assert result['termination_reason'] == 'path_limit_reached'
    assert result['search_complete'] is False


def test_diagnostic_rejects_single_path_candidate():
    counters = {key: 0 for key in cli.COUNTER_NAMES}
    counters.update(primary_pairs_evaluated=1, expanded_pairs_evaluated=1)
    candidate = {'shortest_action_steps': 3, 'paths': [
        {'action_path': ['a', 'b', 'c'], 'replay_success': True}]}
    assert cli.diagnostic_gate(counters, [candidate], {})[1] is False


def protocol_fixture():
    splits = {}
    offset = 0
    for name, count in [('train', 8), ('development', 4), ('test', 4)]:
        splits[name + '_tasks'] = [dict(task_id=f't{i}', entry=f'E{i}', target=f'T{i%2}',
            split=name, shortest_action_steps=3, path_count=2, replay_verified=True,
            paths=[{'action_path': [f'a{i}', 'b', 'c'], 'replay_success': True},
                   {'action_path': [f'd{i}', 'e', 'c'], 'replay_success': True}])
            for i in range(offset, offset + count)]
        offset += count
    return dict(protocol_version='adsynth-action-state-v3', status='completed',
        entry_disjoint=True, task_counts={'train': 8, 'development': 4, 'test': 4,
        'total': 16}, **splits)


@pytest.mark.parametrize('mutation', ['duplicate', 'leak', 'short', 'replay'])
def test_protocol_rejects_invalid_contract(mutation):
    protocol = protocol_fixture()
    assert cli.validate_protocol(protocol)
    row = protocol['test_tasks'][0]
    if mutation == 'duplicate':
        row.update(entry='E0', target='T0')
    elif mutation == 'leak':
        row.update(entry='E0', target='different')
    elif mutation == 'short':
        for name in ('train', 'development', 'test'):
            for task in protocol[name + '_tasks']: task['shortest_action_steps'] = 2
    else:
        row['paths'][0]['replay_success'] = False
    with pytest.raises(ValueError): cli.validate_protocol(protocol)


def publish_fixture(tmp_path):
    base=tmp_path/'runs';run=base/'new';run.mkdir(parents=True)
    protocol=protocol_fixture()
    protocol.update(run_id='new', dataset_id='synthetic', seed=1)
    cli.atomic_json(run/'protocol.json',protocol)
    digest=hashlib.sha256((run/'protocol.json').read_bytes()).hexdigest()
    cli.atomic_json(run/'integrity.json',{'verified':True,'protocol_sha256':digest})
    manifest={'files':{name:hashlib.sha256((run/name).read_bytes()).hexdigest()
        for name in ('protocol.json','integrity.json')}}
    cli.atomic_json(run/'discovery_manifest.json',manifest)
    pointer=base/'current.json';pointer.write_text('{"run_id":"old"}')
    config=tmp_path/'protocol.yaml';config.write_text('run_id: old\n')
    return base,run,protocol,manifest,config


def test_atomic_publish_commits_pointer_last(tmp_path):
    base,run,protocol,manifest,config=publish_fixture(tmp_path)
    cli.publish_official(run,base,config,protocol,manifest)
    assert json.loads((base/'current.json').read_text())['run_id']=='new'


def test_failed_pointer_commit_restores_old_registry(tmp_path,monkeypatch):
    base,run,protocol,manifest,config=publish_fixture(tmp_path)
    before=((base/'current.json').read_bytes(),config.read_bytes())
    original=cli.atomic_json
    def fail_pointer(path,data):
        if path.name=='current.json':raise OSError('injected commit failure')
        return original(path,data)
    monkeypatch.setattr(cli,'atomic_json',fail_pointer)
    with pytest.raises(OSError):cli.publish_official(run,base,config,protocol,manifest)
    assert before==((base/'current.json').read_bytes(),config.read_bytes())


def test_hash_mismatch_does_not_mutate_registry(tmp_path):
    base,run,protocol,manifest,config=publish_fixture(tmp_path)
    before=((base/'current.json').read_bytes(),config.read_bytes())
    (run/'protocol.json').write_text('{}')
    with pytest.raises(ValueError,match='hash mismatch'):
        cli.publish_official(run,base,config,protocol,manifest)
    assert before==((base/'current.json').read_bytes(),config.read_bytes())
