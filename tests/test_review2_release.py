import json
from pathlib import Path

import pytest
from fastapi import HTTPException

from rladpath import review2_release as rr
from rladpath.api import service
from rladpath.artifact_integrity import ArtifactIntegrityError

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def release(tmp_path):
    project = tmp_path / 'project'
    (project / 'src').mkdir(parents=True)
    (project / 'src/artifact.json').write_text('{"x": 1}', encoding='utf-8')
    root = project / 'outputs/review2_release'
    run = root / 'r2_test'
    run.mkdir(parents=True)
    for name in rr.REQUIRED_FILES:
        content = json.dumps({'run_id': 'r2_test'}) if name == 'summary.json' else ('a,b\n1,2\n' if name.endswith('.csv') else '{}')
        (run / name).write_text(content, encoding='utf-8')
    rr.publish(root, 'r2_test', {'src/artifact.json': rr.file_sha256(project / 'src/artifact.json')})
    return project, root, run


def test_valid_release_loads(release):
    project, root, _ = release
    data = rr.load_current(root, project)
    assert data['run_id'] == 'r2_test' and data['method_comparison'] == [{'a': '1', 'b': '2'}]


def test_missing_pointer_is_not_found(tmp_path):
    with pytest.raises(FileNotFoundError):
        rr.load_current(tmp_path, tmp_path)


@pytest.mark.parametrize('name', ['summary.json', 'limitations.json', 'choke_point_metrics.csv'])
def test_any_changed_release_file_is_rejected(release, name):
    project, root, run = release
    (run / name).write_text((run / name).read_text(encoding='utf-8') + ' ', encoding='utf-8')
    with pytest.raises(ArtifactIntegrityError):
        rr.load_current(root, project)


def test_changed_sha256_csv_or_manifest_is_rejected(release):
    project, root, run = release
    (run / 'SHA256.csv').write_text('RelativePath,SHA256\n', encoding='utf-8')
    with pytest.raises(ArtifactIntegrityError, match='SHA256.csv'):
        rr.load_current(root, project)


def test_changed_source_artifact_is_rejected(release):
    project, root, _ = release
    (project / 'src/artifact.json').write_text('{"x": 2}', encoding='utf-8')
    with pytest.raises(ArtifactIntegrityError, match='Source artifact changed'):
        rr.load_current(root, project)


def test_missing_required_file_cannot_be_published(tmp_path):
    run = tmp_path / 'r2_x'
    run.mkdir()
    (run / 'summary.json').write_text('{"run_id": "r2_x"}', encoding='utf-8')
    with pytest.raises(ArtifactIntegrityError, match='missing'):
        rr.publish(tmp_path, 'r2_x', {})


def test_pointer_to_another_run_or_bad_id_is_rejected(release):
    project, root, _ = release
    pointer = json.loads((root / 'current.json').read_text(encoding='utf-8'))
    (root / 'current.json').write_text(json.dumps({**pointer, 'run_id': '../escape'}), encoding='utf-8')
    with pytest.raises(ArtifactIntegrityError):
        rr.load_current(root, project)


# ---- API: fail-closed, no fallback
def test_endpoint_returns_404_when_absent_and_409_when_tampered(release, monkeypatch, tmp_path):
    project, root, run = release
    monkeypatch.setattr(service, 'ROOT', project)
    monkeypatch.setattr(service, 'REVIEW2_RELEASE_ROOT', tmp_path / 'nothing')
    with pytest.raises(HTTPException) as missing:
        service.get_review2_current()
    assert missing.value.status_code == 404
    monkeypatch.setattr(service, 'REVIEW2_RELEASE_ROOT', root)
    assert service.get_review2_current()['run_id'] == 'r2_test'
    (run / 'a3_validation.json').write_text('{"tampered": true}', encoding='utf-8')
    with pytest.raises(HTTPException) as tampered:
        service.get_review2_current()
    assert tampered.value.status_code == 409


def test_repository_release_is_valid_and_carries_the_review2_claims():
    data = rr.load_current(ROOT / 'outputs/review2_release', ROOT)
    s = data['summary']
    claim = s['primary_choke_point_claim']
    assert claim['q_hit_at_1']['value'] == 1.0 and claim['baseline_hit_at_1']['value'] == 0.0
    assert claim['q_hit_at_3']['value'] == 1.0 and claim['baseline_hit_at_3']['value'] == pytest.approx(0.6667)
    assert claim['q_first_positive_rank']['value'] == 1 and claim['baseline_median_first_positive_rank']['value'] == 3
    wins = s['supported_policy_claim']['q_wins_against']
    assert {k: x['value'] for k, x in wins.items()} == {'bfs': '20/20', 'static_dijkstra': '20/20', 'replanning_dijkstra': '20/20'}
    assert s['v23_ablation']['status']['value'] == 'v2_3_confirmation_failed' and s['v23_ablation']['final_configuration'] is False
    assert data['a3_validation']['q_rank_1_seeds']['value'] == '5/5' and data['a3_validation']['addmember_delta'] == [0, 1, 0]
    for value in (claim['q_hit_at_1'], wins['bfs'], s['v23_ablation']['status']):
        assert (ROOT / value['source']).is_file() and len(value['sha256']) == 64


def test_benchmark_latest_points_to_the_canonical_release_when_history_is_absent():
    result = service.get_latest_benchmark()
    if result.get('review2_release') is not None:
        assert result['review2_release']['endpoint'] == '/api/review2/current'
