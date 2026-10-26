"""B1 (amendment A1_reliability_v1): atomic commit of an imported snapshot / admitted dataset on Windows."""
import pathlib

import pytest

from rladpath.api import intake
from rladpath.data import snapshot_importer as si


def winerror(code):
    error = PermissionError(None, 'Access is denied', 'src', code)
    if getattr(error, 'winerror', None) != code:
        error.winerror = code
    return error


def scripted_rename(monkeypatch, outcomes, on_attempt=None):
    """Path.rename fails with the scripted errors first, then really renames."""
    real = pathlib.Path.rename
    calls = []

    def rename(self, target):
        calls.append(str(target))
        if on_attempt:
            on_attempt(len(calls), pathlib.Path(target))
        if len(calls) <= len(outcomes) and outcomes[len(calls) - 1] is not None:
            raise outcomes[len(calls) - 1]
        return real(self, target)
    monkeypatch.setattr(pathlib.Path, 'rename', rename)
    return calls


@pytest.fixture
def staged(tmp_path):
    source = tmp_path / '.snapshot-staging-x'
    source.mkdir()
    (source / 'f.json').write_text('{}', encoding='utf-8')
    return source, tmp_path / 'snapshot'


def no_sleep(_):
    return None


def test_a_transient_lock_is_retried_and_then_committed(staged, monkeypatch):
    source, destination = staged
    calls = scripted_rename(monkeypatch, [winerror(5), winerror(32)])
    assert si.commit_rename(source, destination, sleep=no_sleep) == 3
    assert destination.is_dir() and not source.exists() and len(calls) == 3


def test_a_persistent_lock_stops_after_the_budget_and_raises_the_real_error(staged, monkeypatch):
    source, destination = staged
    calls = scripted_rename(monkeypatch, [winerror(5)] * 20)
    with pytest.raises(PermissionError):
        si.commit_rename(source, destination, sleep=no_sleep)
    assert len(calls) == len(si.COMMIT_RETRY_BACKOFF) + 1
    assert source.exists() and not destination.exists()
    assert sum(si.COMMIT_RETRY_BACKOFF) <= 2.0


def test_an_existing_destination_is_never_overwritten(staged):
    source, destination = staged
    destination.mkdir()
    (destination / 'keep.txt').write_text('old', encoding='utf-8')
    with pytest.raises(ValueError, match='already exists'):
        si.commit_rename(source, destination, sleep=no_sleep)
    assert (destination / 'keep.txt').read_text(encoding='utf-8') == 'old'


def test_a_destination_appearing_between_retries_is_refused_not_replaced(staged, monkeypatch):
    source, destination = staged

    def racer(attempt, target):
        if attempt == 1:  # someone else creates the destination while we wait to retry
            target.mkdir()
            (target / 'theirs.txt').write_text('theirs', encoding='utf-8')
    scripted_rename(monkeypatch, [winerror(5)], on_attempt=racer)
    with pytest.raises(ValueError, match='already exists'):
        si.commit_rename(source, destination, sleep=no_sleep)
    assert (destination / 'theirs.txt').read_text(encoding='utf-8') == 'theirs' and source.exists()


def test_other_errors_are_not_retried(staged, monkeypatch):
    source, destination = staged
    calls = scripted_rename(monkeypatch, [FileNotFoundError(2, 'gone')])
    with pytest.raises(FileNotFoundError):
        si.commit_rename(source, destination, sleep=no_sleep)
    assert len(calls) == 1


def test_a_cleanup_failure_is_attached_to_the_primary_error_never_replacing_it(tmp_path, monkeypatch):
    owned = tmp_path / '.snapshot-staging-y'
    owned.mkdir()
    primary = PermissionError('rename failed')
    monkeypatch.setattr(si.shutil, 'rmtree', lambda path: (_ for _ in ()).throw(OSError(32, 'in use')))
    si.remove_owned(owned, tmp_path, '.snapshot-staging-', primary)  # must not raise
    assert any('cleanup failed' in note and str(owned) in note for note in primary.__notes__)


def test_a_cleanup_failure_without_a_primary_error_is_raised(tmp_path, monkeypatch):
    owned = tmp_path / '.snapshot-staging-z'
    owned.mkdir()
    monkeypatch.setattr(si.shutil, 'rmtree', lambda path: (_ for _ in ()).throw(OSError(32, 'in use')))
    with pytest.raises(OSError):
        si.remove_owned(owned, tmp_path, '.snapshot-staging-', None)


def test_cleanup_refuses_anything_it_does_not_own(tmp_path):
    other = tmp_path / 'UP_real_dataset'
    other.mkdir()
    with pytest.raises(ValueError):
        si.remove_owned(other, tmp_path, '.snapshot-staging-', None)
    assert other.exists()


def test_intake_publishes_nothing_when_the_final_commit_fails(tmp_path, monkeypatch):
    """The import and graph build succeed, the staging -> final commit keeps failing: no registry entry, no
    dataset folder, and the original error (not a cleanup error) is what surfaces."""
    from snapshot_test_support import make_zip, payloads
    source = make_zip(tmp_path / 'ok.zip', payloads())
    uploads, registry = tmp_path / 'uploads', tmp_path / 'registry'
    real_commit = si.commit_rename

    def commit(src, dst, **kwargs):
        if pathlib.Path(src).name.startswith('.staging-'):
            raise winerror(5)
        return real_commit(src, dst, **kwargs)
    monkeypatch.setattr(intake, 'commit_rename', commit)
    with pytest.raises(PermissionError):
        intake.admit(source, root=tmp_path, uploads=uploads, registry=registry, started=0.0)
    assert not list(registry.glob('*')), 'nothing may be published on a failed commit'
    assert not [p for p in uploads.iterdir()] if uploads.exists() else True
