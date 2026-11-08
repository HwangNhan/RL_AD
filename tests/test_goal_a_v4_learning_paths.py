"""Path policy of the supplementary learning/reproduction API = the policy of the main integrity verifier.

All tampering happens in a temporary mirror (root monkeypatched). Links the OS refuses to create are SKIPPED with the reason
(not counted as passed). Junctions can be created without privileges on Windows.
"""
import hashlib
import json
import os
import shutil
import subprocess

import pytest

from rladpath.api import goal_a_v4_learning as learning
from rladpath.api import grounded_v4_api as api
from rladpath.paths import CODE_ROOT

OUT = CODE_ROOT / learning.OUT_REL


def _symlink(link, target, directory=False):
    try:
        os.symlink(target, link, target_is_directory=directory)
    except (OSError, NotImplementedError) as error:
        pytest.skip(f'OS refused to create a symlink here: {error}')


def _junction(link, target):
    if os.name != 'nt':
        pytest.skip('junctions exist only on Windows')
    done = subprocess.run(['cmd', '/c', 'mklink', '/J', str(link), str(target)], capture_output=True, text=True)
    if done.returncode != 0:
        pytest.skip(f'mklink /J refused: {done.stdout or done.stderr}')


@pytest.fixture
def mirror(tmp_path, monkeypatch):
    root = tmp_path / 'root'
    shutil.copytree(OUT, root / learning.OUT_REL, ignore=shutil.ignore_patterns('attempts', 'quarantine', 'gate', 'logs', 'screenshots'))
    plan = json.loads((OUT / 'PLAN.json').read_text(encoding='utf-8'))
    for run in plan['runs']:
        (root / run['original_row']).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(CODE_ROOT / run['original_row'], root / run['original_row'])
    monkeypatch.setattr(learning, '_root', lambda: root)
    return root, root / learning.OUT_REL, plan


def _fails(fragment):
    with pytest.raises(api.HTTPException) as e:
        api.learning_repro()
    assert e.value.status_code == 503 and e.value.detail['code'] == 'learning_repro_integrity_failed'
    assert fragment in e.value.detail['reason'], e.value.detail
    return e.value.detail['reason']


def _repin_manifest(out, monkeypatch, mutate):
    """Attacker who can also change the pinned manifest SHA: the PATH rules must still refuse."""
    path = out / 'MANIFEST.json'
    manifest = json.loads(path.read_text(encoding='utf-8'))
    mutate(manifest)
    data = (json.dumps(manifest, indent=1, sort_keys=True) + '\n').encode()
    path.write_bytes(data)
    monkeypatch.setattr(learning, 'MANIFEST_SHA256', hashlib.sha256(data).hexdigest())


def test_regular_mirror_verifies(mirror):
    assert api.learning_repro()['summary']['runs'] == 15


# ---------- links ----------
def test_junction_replacing_a_run_folder_is_rejected(mirror):
    _, out, plan = mirror
    rid = plan['runs'][2]['run_id']
    real = out / 'runs' / f'{rid}_real'
    os.replace(out / 'runs' / rid, real)
    _junction(out / 'runs' / rid, real)  # same bytes, inside the allowed folder, reached through a link
    _fails(':link')


def test_junction_replacing_the_whole_supplement_folder_is_rejected(mirror):
    root, out, _ = mirror
    real = root / 'elsewhere_copy'
    os.replace(out, real)
    _junction(out, real)
    _fails(':link')


def test_junction_in_an_intermediate_folder_is_rejected(mirror):
    root, _, _ = mirror
    review3 = root / 'outputs' / 'review3'
    real = root / 'outputs' / 'review3_real'
    os.replace(review3, real)
    _junction(review3, real)
    _fails(':link')


def test_dangling_junction_is_rejected(mirror):
    _, out, plan = mirror
    rid = plan['runs'][0]['run_id']
    gone = out / 'runs' / f'{rid}_gone'
    os.replace(out / 'runs' / rid, gone)
    _junction(out / 'runs' / rid, gone)
    shutil.rmtree(gone)
    _fails(':link')


def test_symlink_to_file_inside_is_rejected(mirror):
    _, out, _ = mirror
    target = out / 'checkpoint_metrics.copy.csv'
    shutil.copyfile(out / 'checkpoint_metrics.csv', target)
    (out / 'checkpoint_metrics.csv').unlink()
    _symlink(out / 'checkpoint_metrics.csv', target)
    _fails(':link')


def test_symlink_to_file_outside_is_rejected(mirror, tmp_path):
    _, out, _ = mirror
    target = tmp_path / 'outside.csv'
    shutil.copyfile(out / 'checkpoint_metrics.csv', target)
    (out / 'checkpoint_metrics.csv').unlink()
    _symlink(out / 'checkpoint_metrics.csv', target)
    _fails(':link')


def test_symlink_directory_is_rejected(mirror):
    _, out, plan = mirror
    rid = plan['runs'][1]['run_id']
    real = out / 'runs' / f'{rid}_real'
    os.replace(out / 'runs' / rid, real)
    _symlink(out / 'runs' / rid, real, directory=True)
    _fails(':link')


def test_dangling_symlink_is_rejected(mirror):
    _, out, _ = mirror
    (out / 'checkpoint_metrics.csv').unlink()
    _symlink(out / 'checkpoint_metrics.csv', out / 'never_created.csv')
    _fails(':link')


# ---------- paths listed in a (re-pinned) manifest ----------
@pytest.mark.parametrize('bad', ['../escape.json', 'runs/../../escape.json', 'C:escape.json', 'runs\\x.json',
                                 'checkpoint_metrics.csv:hidden'])
def test_unsafe_manifest_paths_are_rejected(mirror, monkeypatch, bad):
    _, out, _ = mirror
    _repin_manifest(out, monkeypatch, lambda m: m['files'].__setitem__(bad, '0' * 64))
    reason = _fails('file:')
    assert reason.endswith((':path_escape', ':bad_path')), reason


def test_absolute_manifest_path_is_rejected(mirror, monkeypatch, tmp_path):
    _, out, _ = mirror
    _repin_manifest(out, monkeypatch, lambda m: m['files'].__setitem__(str(tmp_path / 'x.json').replace('\\', '/'), '0' * 64))
    _fails('file:')


def test_wrong_file_sha_is_rejected(mirror):
    _, out, _ = mirror
    p = out / 'reproduction_comparison.csv'
    p.write_bytes(p.read_bytes() + b'\n')
    _fails('file:reproduction_comparison.csv:sha_mismatch')


# ---------- parsing uses the verified bytes ----------
def test_content_is_parsed_from_the_verified_bytes(mirror, monkeypatch):
    """After verification nothing re-opens a supplement file by path (a swap after the check cannot be served)."""
    _, out, _ = mirror
    opened = []
    real_read_bytes = type(out).read_bytes
    real_read_text = type(out).read_text

    def spy_bytes(self):
        opened.append(str(self))
        return real_read_bytes(self)

    def spy_text(self, *a, **k):
        opened.append(str(self))
        return real_read_text(self, *a, **k)
    monkeypatch.setattr(type(out), 'read_bytes', spy_bytes)
    monkeypatch.setattr(type(out), 'read_text', spy_text)
    api.learning_repro()
    assert len(opened) == len(set(opened)), 'a file was read twice (verify-then-reread)'


def test_research_unaffected_when_supplement_fails(mirror):
    _, out, _ = mirror
    (out / 'MANIFEST.json').unlink()
    _fails('manifest')
    assert api.final_results()['resultVersion'] == 'goal-a-v4-correction-1'


def test_api_never_unpickles(monkeypatch):
    import pickle
    monkeypatch.setattr(pickle, 'loads', lambda *a, **k: pytest.fail('learning API must not unpickle'))
    monkeypatch.setattr(pickle, 'load', lambda *a, **k: pytest.fail('learning API must not unpickle'))
    assert api.learning_repro()['summary']['checkpointPoints'] == 765
