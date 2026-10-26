import shutil
from pathlib import Path

import pytest
import yaml

from rladpath.experiment_v2 import freeze_v22 as fz

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def mini(tmp_path):
    for rel in [*fz.FILES.values(), 'configs/v2_2.yaml']:
        target = tmp_path / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / rel, target)
    record = fz.build_freeze(tmp_path / 'configs/v2_2.yaml', {'sensitivity': 'x'}, root=tmp_path)
    path = tmp_path / 'freeze.yaml'
    fz.write_freeze(record, path)
    return tmp_path, path


def test_freeze_verifies_and_never_rewrites(mini):
    root, path = mini
    assert fz.verify_freeze(path, root)['risk_model_status'] == 'frozen_before_q_training'
    with pytest.raises(FileExistsError):
        fz.write_freeze(yaml.safe_load(path.read_text(encoding='utf-8')), path)


@pytest.mark.parametrize('name', ['risk_table', 'environment_v22', 'ad_state', 'attack_path_env'])
def test_changing_any_mdp_file_breaks_the_freeze(mini, name):
    root, path = mini
    target = root / fz.FILES[name]
    target.write_text(target.read_text(encoding='utf-8') + '\n# changed', encoding='utf-8')
    with pytest.raises(ValueError, match=name):
        fz.verify_freeze(path, root)


def test_changing_reward_breaks_but_q_hyperparameters_are_not_covered(mini):
    root, path = mini
    config = root / 'configs/v2_2.yaml'
    text = config.read_text(encoding='utf-8')
    config.write_text(text.replace('goal: 100.0', 'goal: 90.0'), encoding='utf-8')
    with pytest.raises(ValueError, match='config_sections'):
        fz.verify_freeze(path, root)
    config.write_text(text + '\nq_learning: {episodes: 1}\n', encoding='utf-8')  # outside the frozen sections
    assert fz.verify_freeze(path, root)


def test_editing_the_freeze_file_is_detected(mini):
    root, path = mini
    path.write_text(path.read_text(encoding='utf-8').replace('calibrated: false', 'calibrated: true'), encoding='utf-8')
    with pytest.raises(ValueError, match='freeze_sha256'):
        fz.verify_freeze(path, root)
