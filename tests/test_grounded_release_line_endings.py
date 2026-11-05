"""grounded_release_confirmation_v1: git must not rewrite the bytes of a file held to a SHA-256, under any core.autocrlf.

Runs real git in temporary repositories. The control case proves the round trip really detects the problem.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
import subprocess

import pytest
import yaml

from rladpath.experiment_v2 import grounded_release_lock as lock
from rladpath.paths import CODE_ROOT

ATTRIBUTES = CODE_ROOT / '.gitattributes'
GIT = ['git', '-c', 'safe.directory=*', '-c', 'user.name=temp', '-c', 'user.email=temp@invalid']
LF_FILE = 'configs/grounded_v2_c5_freeze.yaml'
CRLF_FILE = 'outputs/reward_reference_v2_grounded/baseline_alignment_v1/main_benchmark.csv'


def locked_paths():
    manifest = json.loads((CODE_ROOT / lock.EVIDENCE_MANIFEST_REL).read_text(encoding='utf-8'))
    smoke = yaml.safe_load((CODE_ROOT / 'outputs/reward_reference_v2_grounded/plan_smoke_v1.yaml').read_text(encoding='utf-8'))
    return {f['path'] for f in manifest['files']} | set(smoke['locked_dependencies']) | {lock.EVIDENCE_MANIFEST_REL} | set(lock.EXPECTED_CONFIG) | set(lock.EXPECTED_FIGURES)


def rules():
    lines = [x.strip() for x in ATTRIBUTES.read_text(encoding='utf-8').splitlines()]
    return {x.split()[0]: x.split()[1:] for x in lines if x and not x.startswith('#')}


def test_every_locked_file_is_exempt_from_line_ending_conversion():
    found = rules()
    missing = sorted(p for p in locked_paths() if found.get(p) != ['-text'])
    assert missing == []


def test_only_locked_files_are_listed_and_no_pattern_is_used():
    """Exact paths only: the rule must not change how the rest of the repository is stored."""
    found = rules()
    assert set(found) == locked_paths()
    assert not [p for p in found if any(c in p for c in '*?[')]


def run(*args, cwd):
    return subprocess.run([*GIT, *args], cwd=cwd, capture_output=True, text=True, encoding='utf-8', check=True).stdout


def seeded(tmp_path, *, attributes):
    """A repository made the way this machine would make it (autocrlf=true), holding one LF and one CRLF locked file."""
    assert shutil.which('git'), 'git is needed by this release check'
    seed = tmp_path / 'seed'
    seed.mkdir()
    run('init', '-q', cwd=seed)
    run('config', 'core.autocrlf', 'true', cwd=seed)
    for rel, data in ((LF_FILE, b'status: FROZEN\nepisodes: 50000\n'), (CRLF_FILE, b'metric,value\r\nreturn,1\r\n')):
        target = seed / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    if attributes:
        (seed / '.gitattributes').write_text(f'{LF_FILE} -text\n{CRLF_FILE} -text\n', encoding='utf-8')
    run('add', '-A', cwd=seed)
    run('commit', '-q', '-m', 'temporary', cwd=seed)
    return seed


def cloned(seed, tmp_path, mode):
    target = tmp_path / f'clone_{mode}'
    run('-c', f'core.autocrlf={mode}', 'clone', '-q', '--config', f'core.autocrlf={mode}', str(seed), str(target), cwd=tmp_path)
    return target


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


@pytest.mark.parametrize('mode', ['false', 'true', 'input'])
def test_exempt_files_keep_their_bytes_through_commit_and_clone(tmp_path, mode):
    seed = seeded(tmp_path, attributes=True)
    clone = cloned(seed, tmp_path, mode)
    for rel in (LF_FILE, CRLF_FILE):
        assert digest(clone / rel) == digest(seed / rel), rel


def test_control_without_the_rule_autocrlf_true_rewrites_the_lf_file(tmp_path):
    seed = seeded(tmp_path, attributes=False)
    assert digest(cloned(seed, tmp_path, 'true') / LF_FILE) != digest(seed / LF_FILE)


def test_control_without_the_rule_autocrlf_false_rewrites_the_crlf_file(tmp_path):
    seed = seeded(tmp_path, attributes=False)
    assert digest(cloned(seed, tmp_path, 'false') / CRLF_FILE) != digest(seed / CRLF_FILE)


def test_the_integrity_gate_still_blocks_a_changed_file_despite_the_rule(tmp_path):
    """The rule protects bytes from git; it must not weaken the gate."""
    rel = next(iter(lock.EXPECTED_CONFIG))
    for name in lock.EXPECTED_CONFIG:
        target = tmp_path / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(CODE_ROOT / name, target)
    assert lock.config_mismatches(tmp_path) == []
    (tmp_path / rel).write_bytes((tmp_path / rel).read_bytes().replace(b'\n', b'\r\n'))
    assert [m['file'] for m in lock.config_mismatches(tmp_path)] == [rel]
