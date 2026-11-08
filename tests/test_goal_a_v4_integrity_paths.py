"""Path policy of the V4 integrity verifier: no links anywhere in the evidence tree, no escapes.

Every fixture lives in pytest's temporary directory. Links the OS refuses to create are SKIPPED with the reason
(a skip is not a pass). On Windows, unprivileged accounts usually cannot create symlinks but can create junctions.
"""
import os
import shutil
import stat
import subprocess
import types

import pytest

from rladpath.api import goal_a_v4_integrity as integ

REAL_MODEL_DIGEST = '158786681eb81c207be86d6f253c6cc3d3ec76311634f4015c89c3a85ff2f719'
SERVED = 'outputs/review3/rl_goal_a_v4_correction_v1/corrected_results'
HISTORICAL = 'outputs/review3/rl_goal_a_v4_completion_v1/results_v4'


def _symlink(link, target, *, directory=False):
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


def _rejects(base, rel, suffix):
    with pytest.raises(integ.IntegrityError) as e:
        integ._inside(base, rel, reason='t')
    assert e.value.reason == f't:{suffix}', e.value.reason


@pytest.fixture
def tree(tmp_path):
    base = tmp_path / 'base'
    (base / 'sub').mkdir(parents=True)
    (base / 'sub' / 'f.txt').write_text('inside\n', encoding='utf-8')
    (base / 'g.txt').write_text('inside\n', encoding='utf-8')
    outside = tmp_path / 'outside'
    outside.mkdir()
    (outside / 'o.txt').write_text('outside\n', encoding='utf-8')
    return base, outside


# ---------- plain paths ----------
def test_regular_files_accepted(tree):
    base, _ = tree
    assert integ._inside(base, 'g.txt', reason='t') == (base / 'g.txt').resolve()
    assert integ._inside(base, 'sub/f.txt', reason='t') == (base / 'sub' / 'f.txt').resolve()
    assert integ._inside(base, 'sub/missing.txt', reason='t').name == 'missing.txt'  # absence is reported by the reader


@pytest.mark.parametrize('rel', ['../outside/o.txt', 'sub/../g.txt', 'sub/../../outside/o.txt', '..'])
def test_parent_references_rejected(tree, rel):
    _rejects(tree[0], rel, 'path_escape')


def test_absolute_and_malformed_paths_rejected(tree):
    base, outside = tree
    for rel in [str(outside / 'o.txt'), str(base / 'g.txt'), 'sub\\f.txt', '', None]:
        _rejects(base, rel, 'bad_path')


@pytest.mark.skipif(os.name != 'nt', reason='drive-relative paths exist only on Windows')
def test_drive_relative_path_and_data_stream_rejected(tree):
    _rejects(tree[0], 'C:g.txt', 'bad_path')
    _rejects(tree[0], 'g.txt:hidden', 'bad_path')


# ---------- symlinks (need SeCreateSymbolicLinkPrivilege / Developer Mode on Windows) ----------
def test_symlink_to_file_inside_rejected(tree):
    base, _ = tree
    _symlink(base / 'l.txt', base / 'g.txt')
    _rejects(base, 'l.txt', 'link')


def test_symlink_to_file_outside_rejected(tree):
    base, outside = tree
    _symlink(base / 'l.txt', outside / 'o.txt')
    _rejects(base, 'l.txt', 'link')


def test_symlink_directory_rejected(tree):
    base, _ = tree
    _symlink(base / 'ld', base / 'sub', directory=True)
    _rejects(base, 'ld/f.txt', 'link')


def test_dangling_symlink_rejected(tree):
    base, _ = tree
    _symlink(base / 'dangling.txt', base / 'never_created.txt')
    _rejects(base, 'dangling.txt', 'link')


# ---------- junctions (Windows mount-point reparse points) ----------
def test_junction_to_directory_inside_rejected(tree):
    base, _ = tree
    _junction(base / 'j', base / 'sub')
    _rejects(base, 'j/f.txt', 'link')


def test_junction_to_directory_outside_rejected(tree):
    base, outside = tree
    _junction(base / 'j', outside)
    _rejects(base, 'j/o.txt', 'link')


def test_dangling_junction_rejected(tree):
    base, _ = tree
    gone = base / 'gone'
    gone.mkdir()
    _junction(base / 'j', gone)
    gone.rmdir()
    _rejects(base, 'j/x.txt', 'link')
    _rejects(base, 'j', 'link')


def test_junction_in_intermediate_component_rejected(tree):
    base, _ = tree
    (base / 'sub' / 'deeper').mkdir()
    (base / 'sub' / 'deeper' / 'h.txt').write_text('x', encoding='utf-8')
    _junction(base / 'hop', base / 'sub')
    _rejects(base, 'hop/deeper/h.txt', 'link')


# ---------- end-to-end: the verifier must refuse a junctioned results directory ----------
def test_verify_release_rejects_junctioned_served_directory(tmp_path, monkeypatch):
    from rladpath.paths import CODE_ROOT
    root = tmp_path / 'root'
    for rel in (integ.SOURCE_LOCK_REL, integ.FULL_PLAN_REL, integ.RELEASE_REGISTRY_REL, integ.CONFIG_REL,
                'datasets/ad_final_adsynth_v2.jsonl', 'outputs/review3/rl_goal_a_v4_completion_v1/codex_patch/TASK_PLAN_V4.json'):
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(CODE_ROOT / rel, root / rel)
    shutil.copytree(CODE_ROOT / HISTORICAL, root / HISTORICAL)
    real = root / (SERVED + '_real')
    shutil.copytree(CODE_ROOT / SERVED, real)
    from rladpath.env.goal_a_v4 import analysis
    monkeypatch.setattr(analysis, 'model_source_digest', lambda: REAL_MODEL_DIGEST)
    shutil.copytree(real, root / SERVED)
    integ.verify_release(root=root)  # control: a byte-identical plain copy verifies
    shutil.rmtree(root / SERVED)
    _junction(root / SERVED, real)  # same bytes, same tree, reached through a link
    with pytest.raises(integ.IntegrityError) as e:
        integ.verify_release(root=root)
    assert e.value.reason == 'served:link', e.value.reason


# ---------- classifier logic (synthetic stat records; runs everywhere, does not create links) ----------
@pytest.mark.parametrize('mode,attrs,tag,expected', [
    (stat.S_IFREG, 0, 0, False),
    (stat.S_IFDIR, 0, 0, False),
    (stat.S_IFLNK, 0, 0, True),                       # POSIX / Windows symlink as reported by lstat
    (stat.S_IFDIR, 0x400, 0xA0000003, True),          # junction / mount point (name surrogate)
    (stat.S_IFREG, 0x400, 0xA000000C, True),          # Windows symlink seen as a reparse point
    (stat.S_IFREG, 0x400, 0xA000001D, True),          # WSL symlink (name surrogate)
    (stat.S_IFREG, 0x400, 0x9000001A, False),         # OneDrive / cloud-files placeholder: not a redirection
    (stat.S_IFREG, 0x400, 0x80000013, False),         # data deduplication: not a redirection
])
def test_link_classifier(mode, attrs, tag, expected):
    record = types.SimpleNamespace(st_mode=mode, st_file_attributes=attrs, st_reparse_tag=tag)
    assert integ._is_link(record) is expected
