import shutil
from pathlib import Path

import pytest

from rladpath.experiment_v2 import v21_plan as vp

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def mini(tmp_path):
    for rel in vp.TRACKED.values():
        target = tmp_path / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / rel, target)
    preset = tmp_path / 'preset.json'
    preset.write_text('{"a": 1}', encoding='utf-8')
    plan = vp.build_plan(Path('X'), 'f' * 64, preset, [1, 2], [11, 12], root=tmp_path)
    path = tmp_path / 'plan.yaml'
    vp.write_plan(plan, path)
    return tmp_path, path


def test_plan_verifies_and_allows_only_listed_seeds_per_phase(mini):
    root, path = mini
    vp.verify_plan(path, root, adsynth_fingerprint='f' * 64, seed=2)
    with pytest.raises(ValueError, match='seed_11_not_allowed_in_development'):
        vp.verify_plan(path, root, seed=11)
    vp.verify_plan(path, root, seed=11, phase='holdout')
    with pytest.raises(ValueError, match='seed_3_'):
        vp.verify_plan(path, root, seed=3)


def test_any_changed_tracked_file_or_fingerprint_breaks_the_plan(mini):
    root, path = mini
    gate = root / vp.TRACKED['adaptive_gate']
    gate.write_text(gate.read_text(encoding='utf-8') + '\n# edited', encoding='utf-8')
    with pytest.raises(ValueError, match='adaptive_gate'):
        vp.verify_plan(path, root)
    with pytest.raises(ValueError, match='adsynth_source_fingerprint'):
        vp.verify_plan(path, root, adsynth_fingerprint='0' * 64)


def test_plan_is_never_rewritten_and_edits_are_detected(mini):
    root, path = mini
    with pytest.raises(FileExistsError):
        vp.write_plan(vp.load_plan(path), path)
    path.write_text(path.read_text(encoding='utf-8').replace('- 2\n', '- 9\n', 1), encoding='utf-8')
    with pytest.raises(ValueError, match='plan_sha256'):
        vp.verify_plan(path, root)


def test_forbidden_seed_is_rejected_even_if_listed(mini):
    root, path = mini
    plan = vp.build_plan(Path('X'), 'f' * 64, root / 'preset.json', [2026102411], [], root=root)
    other = root / 'bad.yaml'
    vp.write_plan(plan, other)
    with pytest.raises(ValueError, match='seed_2026102411'):
        vp.verify_plan(other, root, seed=2026102411)
