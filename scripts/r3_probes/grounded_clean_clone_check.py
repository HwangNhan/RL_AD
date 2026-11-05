"""grounded_release_confirmation_v1 section 6. Everything happens in temporary repositories OUTSIDE this one; this repository's
index, history and config are only read. Writes clean_clone_results.json. Never updates an expected hash.

python scripts/r3_probes/grounded_clean_clone_check.py <scratch_dir> [--attributes FILE] [--run-tests]

Because the working tree is not committed, a clone of HEAD says nothing about this release. So each scenario builds a throw-away
repository from today's files, commits there, and clones THAT with core.autocrlf=false and =true:
  plain_add_all   what `git add -A` would commit: .gitignore keeps outputs/* out
  force_locked    the same, plus the locked files force-added, no .gitattributes
  with_attributes the same, plus .gitattributes
A3/ is never copied.
"""
import argparse
import hashlib
import json
from pathlib import Path
import os
import shutil
import stat
import subprocess
import sys
import time

import yaml

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'outputs/review3/grounded_release_confirmation_v1'
GIT = ['git', '-c', 'safe.directory=*', '-c', 'core.longpaths=true']
GATE = r"""
import json, sys
from pathlib import Path
root = Path(sys.argv[1])
sys.path.insert(0, str(root / 'src'))
from rladpath.experiment_v2 import grounded_release_lock as lock
from rladpath.experiment_v2 import grounded_analysis_v1 as ga
assert Path(lock.__file__).resolve().is_relative_to(root.resolve()), lock.__file__
out = {'config': lock.config_mismatches(root), 'figures': lock.mismatches(root, lock.EXPECTED_FIGURES)}
actual = lock.file_sha256(root / lock.EVIDENCE_MANIFEST_REL)
out['evidence_manifest'] = None if actual == lock.EXPECTED_EVIDENCE_MANIFEST_SHA256 else actual
out['evidence'] = None
if actual:
    records = {f['path']: f['sha256'] for f in json.loads((root / lock.EVIDENCE_MANIFEST_REL).read_text(encoding='utf-8'))['files']}
    out['evidence'] = lock.mismatches(root, records)
try:
    ga.frozen_config(root)
    out['frozen_config'] = 'passed'
except ga.AnalysisError as error:
    out['frozen_config'] = error.code
print(json.dumps(out))
"""


def git(*args, cwd=None):
    return subprocess.run([*GIT, *args], cwd=cwd or ROOT, capture_output=True, text=True, encoding='utf-8', check=True).stdout


def locked_files():
    manifest = json.loads((ROOT / 'outputs/review3/rl_final_integration_v1/FINAL_EVIDENCE_MANIFEST.json').read_text(encoding='utf-8'))
    smoke = yaml.safe_load((ROOT / 'outputs/reward_reference_v2_grounded/plan_smoke_v1.yaml').read_text(encoding='utf-8'))
    sys.path.insert(0, str(ROOT / 'src'))
    from rladpath.experiment_v2 import grounded_release_lock as lock
    return sorted({*(f['path'] for f in manifest['files']), *smoke['locked_dependencies'], lock.EVIDENCE_MANIFEST_REL, *lock.EXPECTED_CONFIG, *lock.EXPECTED_FIGURES})


def supporting_files():
    """Not locked, but read by the release tests."""
    return ['outputs/review3/final_submission_v1/RELEASE_CANDIDATE_MANIFEST.json', 'outputs/reward_reference_v2_grounded/plan_smoke_v1.yaml']


def copy(rel, seed):
    source, target = ROOT / rel, seed / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, target)


def remove_tree(path):
    def retry(func, target, _exc):
        os.chmod(target, stat.S_IWRITE)
        func(target)
    if Path(path).exists():
        shutil.rmtree(path, onexc=retry)


def build(scratch, name, force, attributes):
    seed = scratch / name / 'seed'
    seed.mkdir(parents=True)
    files = [p for p in git('ls-files', '--cached', '--others', '--exclude-standard').splitlines()
             if p and (ROOT / p).is_file() and not p.startswith('A3/') and p != '.gitattributes']
    for rel in files:
        copy(rel, seed)
    git('init', '-q', cwd=seed)
    git('config', 'core.autocrlf', 'true', cwd=seed)   # this machine's default
    if attributes:
        shutil.copyfile(attributes, seed / '.gitattributes')
    extra = []
    if force:
        extra = [*locked_files(), *supporting_files()]
        for rel in extra:
            copy(rel, seed)
    git('add', '-A', cwd=seed)
    if extra:
        git('add', '-f', '--', *extra, cwd=seed)
    git('-c', 'user.name=temp', '-c', 'user.email=temp@invalid', 'commit', '-q', '-m', 'temporary, outside the repository', cwd=seed)
    return seed


def gate(clone):
    env = {**os.environ, 'PYTHONDONTWRITEBYTECODE': '1', 'PYTHONIOENCODING': 'utf-8', 'PYTHONPATH': ''}
    done = subprocess.run([sys.executable, '-c', GATE, str(clone)], capture_output=True, text=True, encoding='utf-8', env=env, cwd=clone)
    if done.returncode:
        return {'crashed': done.stderr[-600:]}
    return json.loads(done.stdout)


def summarise(result):
    if 'crashed' in result:
        return {'gate': 'crashed', 'detail': result['crashed']}
    evidence = result['evidence']
    changed = sorted({m['file'] for m in [*result['config'], *result['figures'], *(evidence or [])] if m['actual'] is not None})
    missing = sorted({m['file'] for m in [*result['config'], *result['figures'], *(evidence or [])] if m['actual'] is None})
    return {'frozen_config': result['frozen_config'], 'config_mismatches': len(result['config']), 'manifest_mismatch': result['evidence_manifest'] is not None,
            'evidence_checked': evidence is not None, 'evidence_mismatches': len(evidence or []), 'figure_mismatches': len(result['figures']),
            'hash_changed': changed, 'missing': missing}


def release_tests(clone, scratch):
    env = {**os.environ, 'PYTHONIOENCODING': 'utf-8', 'PYTHONDONTWRITEBYTECODE': '1', 'PYTHONPATH': ''}
    env.pop('RLADPATH_DATA_ROOT', None)
    done = subprocess.run([sys.executable, 'scripts/run_grounded_release_tests.py', '--backend'], cwd=clone, capture_output=True, text=True, encoding='utf-8', env=env)
    lines = [x for x in done.stdout.splitlines() if ' passed' in x or ' failed' in x or x.startswith(('FAILED', 'ERROR'))]
    return {'exit': done.returncode, 'summary': lines[-40:]}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('scratch', type=Path)
    parser.add_argument('--attributes', type=Path)
    parser.add_argument('--run-tests', action='store_true')
    args = parser.parse_args()
    scratch = args.scratch.resolve()
    assert ROOT not in scratch.parents and scratch != ROOT, 'the scratch folder must be outside the repository'
    remove_tree(scratch)
    head_before = git('rev-parse', 'HEAD').strip()
    index_before = hashlib.sha256((ROOT / '.git/index').read_bytes()).hexdigest()
    report = {'taken': time.strftime('%Y-%m-%d %H:%M:%S %z'), 'locked_files': len(locked_files()), 'scenarios': {}}
    scenarios = [('plain_add_all', False, None), ('force_locked', True, None)]
    if args.attributes:
        scenarios.append(('with_attributes', True, args.attributes.resolve()))
    for name, force, attributes in scenarios:
        seed = build(scratch, name, force, attributes)
        report['scenarios'][name] = {}
        for mode in ('false', 'true'):
            clone = scratch / name / f'autocrlf_{mode}'
            git('-c', f'core.autocrlf={mode}', 'clone', '-q', '--config', f'core.autocrlf={mode}', '--config', 'core.longpaths=true', str(seed), str(clone))
            row = summarise(gate(clone))
            if args.run_tests and name == 'with_attributes':
                row['release_tests'] = release_tests(clone, scratch)
            report['scenarios'][name][f'autocrlf={mode}'] = row
            print(name, mode, {k: v if not isinstance(v, list) else len(v) for k, v in row.items()}, flush=True)
    report['this_repository_untouched'] = {'head': git('rev-parse', 'HEAD').strip() == head_before, 'index': hashlib.sha256((ROOT / '.git/index').read_bytes()).hexdigest() == index_before}
    (OUT / 'clean_clone_results.json').write_text(json.dumps(report, indent=1, ensure_ascii=False), encoding='utf-8')
    print(report['this_repository_untouched'])
    remove_tree(scratch)
    print('scratch removed', not scratch.exists())


if __name__ == '__main__':
    main()
