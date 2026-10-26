import json
import sys
from pathlib import Path

import pytest

from rladpath.evaluation import choke_point_sealed as sealed

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def make_config(tmp_path, **changes):
    (tmp_path / 'protocol.json').write_text('{"a": 1}', encoding='utf-8')
    (tmp_path / 'code.py').write_text('x = 1', encoding='utf-8')
    config = {'status': sealed.FROZEN_STATUS, 'created_at': 'now', 'freeze_reason': 'r', 'top_k': 3,
              'q_learning': {'seeds': [1]}, 'weights': {'coverage': 0.6}, 'planners': {}, 'dependency_slice_sha256': 'h',
              'hashes': {'protocol.json': sealed.sha_file(tmp_path / 'protocol.json')},
              'source_fingerprints': {'code.py': sealed.sha_file(tmp_path / 'code.py')},
              'locked_test_task_ids': ['t1', 't2', 't3', 't4'], 'comparison': {'metric': 'precision_at_1', 'tie_tolerance': 0.1}}
    config.update(changes)
    config['config_sha256'] = sealed.canonical_hash(config)
    path = tmp_path / 'frozen.json'
    path.write_text(json.dumps(config), encoding='utf-8')
    return path


def test_valid_frozen_config_verifies(tmp_path):
    assert sealed.verify_frozen(make_config(tmp_path), tmp_path)['status'] == sealed.FROZEN_STATUS


def test_edited_frozen_config_is_refused(tmp_path):
    path = make_config(tmp_path)
    config = json.loads(path.read_text(encoding='utf-8'))
    config['weights']['coverage'] = 0.9
    path.write_text(json.dumps(config), encoding='utf-8')
    with pytest.raises(sealed.FrozenConfigError, match='after the freeze'):
        sealed.verify_frozen(path, tmp_path)


def test_changed_referenced_source_or_protocol_is_refused(tmp_path):
    path = make_config(tmp_path)
    (tmp_path / 'code.py').write_text('x = 2', encoding='utf-8')
    with pytest.raises(sealed.FrozenConfigError, match='code.py'):
        sealed.verify_frozen(path, tmp_path)


def test_draft_status_and_task_dependent_fields_are_refused(tmp_path):
    with pytest.raises(sealed.FrozenConfigError, match='status'):
        sealed.verify_frozen(make_config(tmp_path, status='draft_not_frozen'), tmp_path)
    with pytest.raises(sealed.FrozenConfigError, match='task-dependent'):
        sealed.verify_frozen(make_config(tmp_path, slice_by_task={'t1': 1}), tmp_path)


def test_only_the_four_locked_test_tasks_are_accepted(tmp_path):
    config = sealed.verify_frozen(make_config(tmp_path), tmp_path)
    good = {'test_tasks': [{'task_id': f't{i}'} for i in range(1, 5)]}
    assert len(sealed.check_test_tasks(good, config)) == 4
    for bad in ({'test_tasks': [{'task_id': f't{i}'} for i in range(1, 4)]},
                {'test_tasks': [{'task_id': 't1'}, {'task_id': 't2'}, {'task_id': 't3'}, {'task_id': 'train-1'}]}):
        with pytest.raises(sealed.FrozenConfigError):
            sealed.check_test_tasks(bad, config)


def test_overrides_are_rejected_and_the_script_has_no_tuning_options():
    with pytest.raises(sealed.FrozenConfigError):
        sealed.reject_overrides({'weights': [1, 0, 0]})
    source = (ROOT / 'scripts/run_sealed_choke_test.py').read_text(encoding='utf-8')
    for option in ('--weights', '--seeds', '--episodes', '--grid', '--task-index'):
        assert option not in source


def test_failed_technical_run_is_not_evaluated_and_rerun_keeps_the_config(tmp_path):
    ledger = sealed.Ledger(tmp_path / 'OFFICIAL_RUN.json')
    run_id, attempt = ledger.begin('sha-a', 'RUN1', 'now')
    assert (run_id, attempt) == ('RUN1', 1)
    state = ledger.finish('failed_technical', 'later', 'disk full')
    assert state['attempts'][0]['status'] == 'failed_technical'
    assert not any(a['status'] == 'evaluated' for a in state['attempts'])
    with pytest.raises(sealed.LedgerError, match='technical reason'):
        ledger.begin('sha-a', 'RUN2', 'now')
    with pytest.raises(sealed.LedgerError, match='change the frozen config'):
        ledger.begin('sha-b', 'RUN2', 'now', rerun_reason='disk space')
    assert ledger.begin('sha-a', 'RUN2', 'now', rerun_reason='disk space') == ('RUN1', 2)


def test_an_evaluated_official_run_cannot_be_repeated(tmp_path):
    ledger = sealed.Ledger(tmp_path / 'OFFICIAL_RUN.json')
    ledger.begin('sha', 'RUN1', 'now')
    ledger.finish('evaluated', 'later')
    with pytest.raises(sealed.LedgerError, match='already been evaluated'):
        ledger.begin('sha', 'RUN2', 'now', rerun_reason='again')


def test_unfinished_attempt_blocks_a_new_one(tmp_path):
    ledger = sealed.Ledger(tmp_path / 'OFFICIAL_RUN.json')
    ledger.begin('sha', 'RUN1', 'now')
    with pytest.raises(sealed.LedgerError, match='never finished'):
        ledger.begin('sha', 'RUN2', 'now', rerun_reason='x')


def rows(method, values):
    return [{'method': method, 'task_id': f't{i}', 'positive_count': 1, 'samples': 1, 'precision_at_1': v,
             'first_positive_rank': 1} for i, v in enumerate(values)]


def comparisons_for(task_rows):
    return [sealed.win_tie_loss(task_rows, 'q_learning', base, 'precision_at_1', 0.1) for base in ('bfs', 'dijkstra')]


def run_verdict(q, b, d, replay_ok=True):
    task_rows = rows('q_learning', q) + rows('bfs', b) + rows('dijkstra', d)
    return sealed.verdict(task_rows, comparisons_for(task_rows), replay_ok, len(q), 'precision_at_1', 0.1)


def test_verdict_covers_equal_win_loss_mixed_and_invalid():
    assert run_verdict([1, 1, 1, 1], [1, 1, 1, 1], [1, 1, 1, 1]) == 'equivalent_on_locked_tasks'
    assert run_verdict([1, 1, 1, 1], [0.95, 1, 1, 1], [1, 1, 1, 1.0]) == 'equivalent_on_locked_tasks'  # inside tolerance
    assert run_verdict([1, 1, 1, 1], [0, 1, 1, 1], [0, 1, 1, 1]) == 'rl_advantage'
    assert run_verdict([0, 1, 1, 1], [1, 1, 1, 1], [1, 1, 1, 1]) == 'baseline_advantage'
    assert run_verdict([1, 0, 1, 1], [0, 1, 1, 1], [1, 1, 1, 1]) == 'mixed_result'
    assert run_verdict([1, 1, 1, 1], [1, 1, 1, 1], [1, 1, 1, 1], replay_ok=False) == 'invalid_run'
    assert run_verdict([1, 1, 1, 1], [1, 1, 1, 1], [1, 1, 1, None]) == 'insufficient_evidence'


def test_hit_at_3_alone_never_produces_an_advantage_verdict():
    task_rows = [{**r, 'hit_at_3': 1.0} for r in rows('q_learning', [1, 1, 1, 1]) + rows('bfs', [1, 1, 1, 1])
                 + rows('dijkstra', [1, 1, 1, 1])]
    assert sealed.verdict(task_rows, comparisons_for(task_rows), True, 4, 'precision_at_1', 0.1) \
        == 'equivalent_on_locked_tasks'


def test_baselines_are_not_multiplied_by_q_learning_seeds():
    seed_rows = [{'method': 'q_learning', 'task_id': 't', 'positive_count': 1, 'precision_at_1': v,
                  'first_positive_rank': 1} for v in (1.0, 0.0, 1.0, 1.0, 1.0)]
    seed_rows += [{'method': 'bfs', 'task_id': 't', 'positive_count': 1, 'precision_at_1': 1.0, 'first_positive_rank': 1}]
    results = {r['method']: r for r in sealed.per_task_results(seed_rows, ('precision_at_1',))}
    assert results['q_learning']['samples'] == 5 and results['q_learning']['precision_at_1'] == pytest.approx(0.8)
    assert results['bfs']['samples'] == 1


def test_verdict_values_are_the_closed_set_and_four_tasks_claim_nothing_statistical():
    assert set(sealed.VERDICTS) == {'rl_advantage', 'mixed_result', 'equivalent_on_locked_tasks', 'baseline_advantage',
                                    'insufficient_evidence', 'invalid_run'}
    source = (ROOT / 'scripts/run_sealed_choke_test.py').read_text(encoding='utf-8')
    assert 'statistical_claims' in source and 'confidence' not in source.lower() and 'p_value' not in source


def test_predictor_modules_cannot_read_test_labels():
    for relative in ('src/rladpath/evaluation/choke_point_predictor.py', 'src/rladpath/agents/qlearning.py'):
        text = (ROOT / relative).read_text(encoding='utf-8')
        assert 'label_task' not in text and 'DevelopmentLabels' not in text and 'OpenedLabels' not in text
    runner = (ROOT / 'scripts/run_choke_point_predictor.py').read_text(encoding='utf-8')
    assert 'label_task' not in runner and 'choke_point_sealed' not in runner


def test_labels_open_only_after_predictions_are_written_and_hashed(tmp_path):
    from scripts import run_sealed_choke_test as script
    (tmp_path / 'predictions.jsonl').write_text('{"a":1}\n', encoding='utf-8')
    lock = {'files': {'predictions.jsonl': sealed.sha_file(tmp_path / 'predictions.jsonl')}}
    (tmp_path / 'predictions.jsonl').write_text('{"a":2}\n', encoding='utf-8')  # changed after the lock
    with pytest.raises(sealed.FrozenConfigError, match='after the predictions were locked'):
        script.open_labels(tmp_path, lock, [], {})
    text = (ROOT / 'scripts/run_sealed_choke_test.py').read_text(encoding='utf-8')
    assert text.index('predict_stage(out') < text.index('open_labels(out, lock')
    assert 'predictions_locked_at' in text and 'labels_opened_at' in text


def test_prediction_artifacts_carry_no_label_fields():
    text = (ROOT / 'scripts/run_sealed_choke_test.py').read_text(encoding='utf-8')
    body = text[text.index('def predict_stage'):text.index('def open_labels')]
    assert 'positives' not in body and 'OpenedLabels' not in body and 'label_task' not in body


FROZEN = ROOT / 'configs/evaluation/choke_point_predictor_frozen_v1.json'


@pytest.mark.skipif(not FROZEN.exists(), reason='predictor config not frozen yet')
def test_the_real_frozen_config_verifies_and_the_test_split_has_not_run():
    config = sealed.verify_frozen(FROZEN, ROOT)
    assert config['weights'] == {'coverage': 0.6, 'visit_frequency': 0.25, 'path_centrality': 0.15}
    assert config['q_learning']['evaluation_epsilon'] == 0.0 and len(config['q_learning']['seeds']) == 5
    assert config['comparison']['tie_tolerance'] == 0.1 and len(config['locked_test_task_ids']) == 4
    ledger = ROOT / 'outputs/choke_point_predictor_test/OFFICIAL_RUN.json'
    if ledger.exists():  # after the official run: exactly one evaluated attempt, bound to this frozen config
        state = json.loads(ledger.read_text(encoding='utf-8'))
        assert state['frozen_config_sha256'] == config['config_sha256']
        assert [a['status'] for a in state['attempts']] == ['evaluated']
