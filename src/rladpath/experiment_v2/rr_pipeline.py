"""Reward-reference Q pipeline, version rr-pipeline-v1: task -> environment -> train Q (counted-v1) -> exact evaluation ->
stored run -> read back.

A new, separately versioned flow. It never touches the V2.2 / V2.3 frozen flows (which keep failing closed when their locked
inputs changed) and never re-records a historical hash.

Run layout (one folder per run under a caller-chosen root): `<root>/<run_id>/result.json` + `<root>/<run_id>/q_table.pkl`.
`result.json` carries the provenance: pipeline and trainer versions, trainer source sha256, dataset path / sha256, task, seed,
hyper-parameters, Q-table sha256 and bytes, status (complete | inconclusive | failed) and the exact metrics.
`run` verifies the dataset itself (mapping with `path` + 64-hex `sha256`, file present and byte-identical) before the run folder
is created, so an invalid input never leaves a folder, result.json or q_table.pkl behind.
`load_run` refuses (RunArtifactError) a run whose result.json is not a well-formed object, whose pipeline version differs, whose
folder name is not its run_id, or whose Q-table entry is not exactly `q_table.pkl` inside the run folder (no absolute path, no
`..`, no symlink, a regular file) with the recorded size and sha256, so a reader never serves another run's, a stale or an
outside artifact. It never unpickles anything.
"""
from __future__ import annotations

import hashlib
import json
import os
import pickle
import re
import stat
import time
import uuid
from collections.abc import Mapping
from pathlib import Path, PurePath

PIPELINE_VERSION = 'rr-pipeline-v1'
RUN_ID = re.compile(r'^[0-9a-f]{32}$')
SHA256 = re.compile(r'^[0-9a-f]{64}$')
STATUSES = ('complete', 'inconclusive', 'failed')
Q_TABLE_FILE = 'q_table.pkl'
Q_TABLE_KEYS = {'file', 'sha256', 'bytes'}


class PipelineInputError(ValueError):
    """Missing or altered input: no run is started."""


class RunArtifactError(ValueError):
    """A stored run that must not be served (wrong version, wrong id, altered bytes, missing file)."""


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path) -> str:
    return sha256_bytes(Path(path).read_bytes())


def check_dataset(path, expected_sha256):
    """Fail closed before any work: the dataset must exist and be byte-identical to the declared one."""
    path = Path(path)
    if not path.is_file():
        raise PipelineInputError(f'missing_dataset: {path}')
    actual = sha256_file(path)
    if actual != expected_sha256:
        raise PipelineInputError(f'dataset_hash_mismatch: {path} has {actual}, expected {expected_sha256}')
    return actual


def verify_dataset(dataset):
    """The declared dataset {'path', 'sha256'} checked against the file; returns {'path', 'sha256': actual}. Never picks another."""
    if not isinstance(dataset, Mapping):
        raise PipelineInputError('invalid_dataset: not a mapping')
    for key in ('path', 'sha256'):
        if key not in dataset:
            raise PipelineInputError(f'invalid_dataset: missing {key}')
    declared = dataset['sha256']
    if not isinstance(declared, str) or not SHA256.match(declared):
        raise PipelineInputError('invalid_dataset: sha256 is not 64 lowercase hex characters')
    if not isinstance(dataset['path'], (str, os.PathLike)):
        raise PipelineInputError('invalid_dataset: path is not a path')
    actual = check_dataset(dataset['path'], declared)
    return {'path': str(dataset['path']), 'sha256': actual}


def run(env, *, dataset, task, seed, hp, episodes, root, counter_mode='c5_shared', evaluation_seconds=900.0, run_id=None):
    """Train one Q model on `env` (FastTrainEnv-wrapped for training), evaluate it exactly on the unwrapped env, store the run.

    `dataset` = {'path', 'sha256'}: verified here (verify_dataset) before anything is created; the recorded sha256 is the one just
    computed. Returns the result dict.
    """
    from rladpath.env import reward_reference_exact as rx
    from rladpath.env import reward_reference_fast_train as ft
    from rladpath.experiment_v2 import pilot_v22 as pilot
    from rladpath.training import q_trainer_counted as qc

    run_id = run_id or uuid.uuid4().hex
    if not isinstance(run_id, str) or not RUN_ID.match(run_id):
        raise PipelineInputError(f'invalid run id: {run_id}')
    checked = verify_dataset(dataset)  # fail closed before the run folder exists
    folder = Path(root) / run_id
    folder.mkdir(parents=True, exist_ok=False)  # never overwrite a run
    result = {'pipeline_version': PIPELINE_VERSION, 'run_id': run_id, 'trainer_version': qc.TRAINER_VERSION,
              'trainer_source_sha256': sha256_file(qc.__file__), 'dataset': checked, 'task': dict(task), 'seed': seed,
              'episodes': episodes, 'hyper_parameters': dict(hp), 'counter_mode': counter_mode, 'status': 'failed'}
    try:
        t0 = time.perf_counter()
        q_table, tel = qc.train(ft.FastTrainEnv(env), seed, hp, episodes, counter_mode=counter_mode)
        result['training_seconds'] = time.perf_counter() - t0
        result['telemetry'] = {k: v for k, v in tel.items() if not isinstance(v, (dict, list)) or k == 'episode_end_reasons'}
        data = pickle.dumps(q_table, protocol=4)
        (folder / Q_TABLE_FILE).write_bytes(data)
        result['q_table'] = {'file': Q_TABLE_FILE, 'sha256': sha256_bytes(data), 'bytes': len(data)}
        counter = {'fallback_states': set()}
        t0 = time.perf_counter()
        try:
            v, g, n = rx.evaluate(env, pilot.q_chooser(env, q_table, counter), deadline=t0 + evaluation_seconds)
            result.update({'status': 'complete', 'return': v, 'goal_probability': g, 'expected_actions': n,
                           'fallback_states': len(counter['fallback_states'])})
        except rx.Timeout as error:
            result.update({'status': 'inconclusive', 'reason': f'exact_evaluation_timeout: {error}'})
        result['evaluation_seconds'] = time.perf_counter() - t0
    except Exception as error:  # recorded, never reported as success
        result.update({'status': 'failed', 'reason': f'{type(error).__name__}: {error}'})
    (folder / 'result.json').write_text(json.dumps(result, indent=1, sort_keys=True), encoding='utf-8')
    return result


def _regular_inside(folder_resolved, path, refusal):
    """`path` must be a regular, non-symlink file whose resolved parent is exactly the resolved run folder."""
    try:
        info = os.lstat(path)
    except OSError as error:
        raise RunArtifactError(f'{refusal}: missing') from error
    if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode):
        raise RunArtifactError(f'{refusal}: not a regular file')
    if Path(path).resolve().parent != folder_resolved:
        raise RunArtifactError(f'{refusal}: outside the run folder')
    return info


def _check_q_table(folder_resolved, q):
    if not isinstance(q, dict) or set(q) != Q_TABLE_KEYS:
        raise RunArtifactError('invalid_schema: q_table must have exactly file, sha256, bytes')
    name = q['file']
    if not isinstance(name, str) or name != Q_TABLE_FILE or PurePath(name).is_absolute() or '..' in PurePath(name).parts:
        raise RunArtifactError(f'q_table_path_refused: {name!r}')
    size = q['bytes']
    if type(size) is not int or size < 0:
        raise RunArtifactError('invalid_schema: q_table.bytes must be a non-negative integer')
    if not isinstance(q['sha256'], str) or not SHA256.match(q['sha256']):
        raise RunArtifactError('invalid_schema: q_table.sha256 is not 64 lowercase hex characters')
    path = folder_resolved / name
    _regular_inside(folder_resolved, path, 'q_table_path_refused')
    data = path.read_bytes()
    if sha256_bytes(data) != q['sha256']:
        raise RunArtifactError('q_table_hash_mismatch')
    if len(data) != size:  # right bytes, wrong declared size
        raise RunArtifactError('q_table_size_mismatch')


def load_run(root, run_id):
    """The stored result, after checking schema, version, identity and Q-table path/size/bytes; RunArtifactError otherwise."""
    if not isinstance(run_id, str) or not RUN_ID.match(run_id):
        raise RunArtifactError('invalid_run_id')
    root_resolved = Path(root).resolve()
    folder = Path(root) / run_id
    if not folder.is_dir() or not (folder / 'result.json').exists():
        raise RunArtifactError('run_not_found')
    folder_resolved = folder.resolve()
    if folder.is_symlink() or folder_resolved.parent != root_resolved:
        raise RunArtifactError('run_folder_refused: outside the runs root')
    path = folder_resolved / 'result.json'
    _regular_inside(folder_resolved, path, 'result_path_refused')
    try:
        result = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError) as error:
        raise RunArtifactError(f'unreadable_result: {type(error).__name__}') from error
    if not isinstance(result, dict):
        raise RunArtifactError('invalid_schema: result.json is not an object')
    if result.get('pipeline_version') != PIPELINE_VERSION:
        raise RunArtifactError(f"wrong_pipeline_version: {result.get('pipeline_version')!r}")
    if result.get('run_id') != run_id:
        raise RunArtifactError(f"run_id_mismatch: folder {run_id}, artifact {result.get('run_id')!r}")
    if result.get('status') not in STATUSES:
        raise RunArtifactError(f"invalid_status: {result.get('status')!r}")
    if 'q_table' in result:
        _check_q_table(folder_resolved, result['q_table'])
    elif result['status'] != 'failed':  # complete / inconclusive runs always stored their table
        raise RunArtifactError('invalid_schema: q_table missing')
    return result
