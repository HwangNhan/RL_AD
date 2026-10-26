import shutil
from pathlib import Path

import pytest
import yaml

from rladpath.experiment_v2 import qfreeze_v22 as qf

ROOT = Path(__file__).resolve().parents[1]


def test_repository_q_freeze_verifies_and_is_candidate_c():
    record = qf.verify_q_freeze()
    assert record['status'] == 'frozen_before_structural_validation' and record['candidate'] == 'C'
    q = record['q_learning']
    assert q['episodes'] == 10000 and q['exploration'] == 'epsilon_greedy' and q['alpha_schedule'] == 'visit'
    assert 'ablation_not_selected_by_precommitted_rule' in record['selection']['candidate_D']


def test_confirmation_statement_records_n3_and_the_narrow_margin():
    s = qf.verify_q_freeze()['confirmation_statement']
    assert 'n = 3' in s['independent_units'] and s['max_incorrect_switch_occupancy'] < s['incorrect_switch_occupancy_threshold']
    assert round(s['max_incorrect_switch_occupancy'], 4) == 0.0494
    assert (s['beats_bfs'], s['beats_static_dijkstra'], s['beats_replanning_dijkstra']) == ('15/15', '15/15', '15/15')
    assert round(s['q_over_dp_range'][0], 3) == 0.957 and 0.999 <= s['q_over_dp_range'][1] < 1.0
    assert 'better than exact DP' in s['not_allowed']


@pytest.fixture
def mini(tmp_path):
    record = yaml.safe_load((ROOT / 'configs/v2_2_q_config_frozen_v1.yaml').read_text(encoding='utf-8'))
    paths = {row['path'] for row in record['references']['files'].values()} | {
        'configs/v2_2_q_config_frozen_v1.yaml', 'configs/v2_2_risk_freeze.yaml', 'configs/v2_2.yaml', 'configs/v2_2_action_risk.yaml',
        'src/rladpath/experiment_v2/adaptive_gate.py', 'src/rladpath/env/security_aware_env.py',
        'src/rladpath/env/attack_path_env.py', 'src/rladpath/domain/state.py', 'src/rladpath/domain/security_state.py'}
    for rel in paths:
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / rel, tmp_path / rel)
    return tmp_path


def test_copy_verifies_and_any_referenced_file_change_breaks_it(mini):
    qf.verify_q_freeze(mini / 'configs/v2_2_q_config_frozen_v1.yaml', mini)
    target = mini / 'src/rladpath/training/q_trainer.py'
    target.write_text(target.read_text(encoding='utf-8') + '\n# changed', encoding='utf-8')
    with pytest.raises(ValueError, match='q_trainer'):
        qf.verify_q_freeze(mini / 'configs/v2_2_q_config_frozen_v1.yaml', mini)


def test_changing_a_hyperparameter_in_the_frozen_file_is_detected(mini):
    path = mini / 'configs/v2_2_q_config_frozen_v1.yaml'
    path.write_text(path.read_text(encoding='utf-8').replace('episodes: 10000', 'episodes: 9000', 1), encoding='utf-8')
    with pytest.raises(ValueError, match='hash'):
        qf.verify_q_freeze(path, mini)
