"""Progress must tell the truth: real stages, never going backwards, and no ZIP stages for a reused dataset."""
import json

import pytest

from rladpath.experiment_v2 import auto_analysis
from rladpath.experiment_v2 import workflow_stages as stages


def recorded(tmp_path, workflow, sequence):
    """Emit a stage sequence through the real writer and collect what a poller would have seen."""
    emit = auto_analysis.progress_writer(tmp_path, workflow)
    seen = []
    for stage in sequence:
        seen.append(emit(stage))
        assert json.loads((tmp_path / 'progress.json').read_text(encoding='utf-8'))['stage'] == stage
    return seen


def test_the_upload_workflow_is_monotonic_from_the_zip_to_completion(tmp_path):
    seen = recorded(tmp_path, stages.UPLOAD_WORKFLOW, [s for s, _, _ in stages.UPLOAD_STAGES])
    fractions = [row['fraction'] for row in seen]
    assert fractions == sorted(fractions), f'progress went backwards: {fractions}'
    assert fractions[-1] == 1.0
    assert all(row['label'] for row in seen)


def test_the_registered_dataset_workflow_is_monotonic_and_never_mentions_a_zip(tmp_path):
    seen = recorded(tmp_path, stages.REGISTERED_WORKFLOW, [s for s, _, _ in stages.REGISTERED_STAGES])
    fractions = [row['fraction'] for row in seen]
    assert fractions == sorted(fractions)
    assert fractions[-1] == 1.0
    ids = {row['stage'] for row in seen}
    assert not (ids & stages.UPLOAD_ONLY_STAGES), 'a reused dataset must not claim to receive or import a ZIP'
    labels = ' '.join(row['label'] for row in seen)
    assert 'ZIP' not in labels


def test_a_worker_stage_never_regresses_below_what_the_api_already_published(tmp_path):
    """The API opens a registered run at its first stage; the worker must continue, not drop back."""
    opening = stages.REGISTERED_STAGE_FRACTION[stages.REGISTERED_FIRST_STAGE]
    (tmp_path / 'progress.json').write_text(json.dumps(
        {'stage': stages.REGISTERED_FIRST_STAGE, 'label': 'x', 'fraction': opening}), encoding='utf-8')
    emit = auto_analysis.progress_writer(tmp_path, stages.REGISTERED_WORKFLOW)
    assert emit('verifying_frozen_config')['fraction'] >= opening


def test_an_api_opening_fraction_is_never_undercut_by_the_first_worker_stage(tmp_path):
    """Reproduces the reported defect: a run that started at 20% must not then report 6%."""
    (tmp_path / 'progress.json').write_text(json.dumps(
        {'stage': 'building_graph', 'label': 'x', 'fraction': 0.20}), encoding='utf-8')
    emit = auto_analysis.progress_writer(tmp_path, stages.REGISTERED_WORKFLOW)
    first = emit('verifying_frozen_config')
    assert first['fraction'] >= 0.20, f'progress regressed to {first["fraction"]}'


def test_training_detail_carries_the_seed_index(tmp_path):
    emit = auto_analysis.progress_writer(tmp_path, stages.UPLOAD_WORKFLOW)
    row = emit('training', detail={'seed_index': 3, 'seed_total': 5, 'seed': 23})
    assert row['detail'] == {'seed_index': 3, 'seed_total': 5, 'seed': 23}
    assert row['stage'] == 'training' and row['label'] == 'Huấn luyện Q-learning'


@pytest.mark.parametrize('workflow', [stages.UPLOAD_WORKFLOW, stages.REGISTERED_WORKFLOW])
def test_every_stage_has_a_machine_id_and_a_vietnamese_label(workflow):
    for stage, label, fraction in stages.STAGES_BY_WORKFLOW[workflow]:
        assert stage == stage.lower() and ' ' not in stage
        assert label and label != stage
        assert 0.0 < fraction <= 1.0


def test_an_unknown_workflow_falls_back_to_the_upload_stages():
    assert stages.workflow_of({'workflow': 'nonsense'}) == stages.UPLOAD_WORKFLOW
    assert stages.workflow_of({}) == stages.UPLOAD_WORKFLOW
    assert stages.workflow_of({'workflow': stages.REGISTERED_WORKFLOW}) == stages.REGISTERED_WORKFLOW
