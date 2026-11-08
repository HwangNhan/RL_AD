"""Shared, fail-closed integrity verification for the served Goal A V4 research results.

Trust chain (no expected digest is taken from the document being verified):
  pinned in this source file  ->  SOURCE_LOCK_V4.json (dataset / task plan / config / model digests)
                              ->  FULL_PLAN_V4.json   (must link to the same lock and task plan)
                              ->  RELEASE_REGISTRY.json (pins each results manifest SHA + its required file set)
                              ->  results manifests  ->  each result file SHA
Then the served tables are content-checked (schema, finite numbers, unique identities, exact task x manifest x Q-seed grid).
Any failure raises IntegrityError; callers must not return partial metrics and must not fall back to V1/V2/V3 data.
Read-only: never writes, never trains.
"""
import csv
import hashlib
import io
import json
import math
import os
import re
import stat
from pathlib import Path, PurePosixPath

from rladpath.paths import CODE_ROOT

SOURCE_LOCK_REL = 'outputs/review3/rl_goal_a_v4_completion_v1/SOURCE_LOCK_V4.json'
SOURCE_LOCK_SHA256 = 'faa1940a15f4d72c140cdc10e81340f2affdf2d13f214bd5156468858d6cfc14'
FULL_PLAN_REL = 'outputs/review3/rl_goal_a_v4_completion_v1/FULL_PLAN_V4.json'
FULL_PLAN_SHA256 = '9ce534c8468e82eefbfd5b2b324a8348bc4b2b9455a0648506607aa6f572f3ae'
RELEASE_REGISTRY_REL = 'outputs/review3/rl_goal_a_v4_correction_v1/RELEASE_REGISTRY.json'
RELEASE_REGISTRY_SHA256 = '166f5d986dde112fdc92fed8efb062cc28cc8559914ca09fc5b8ebc8277678b9'
CONFIG_REL = 'configs/grounded_v2_c5_freeze.yaml'
RESULTS_ROOT_REL = 'outputs/review3'
PROFILES = ('ACL_PROFILE', 'KERBEROS_PROFILE', 'GPO_PROFILE', 'MIXED_PROFILE', 'FULL_PROFILE')
_SAFE_NAME = re.compile(r'^[A-Za-z0-9_][A-Za-z0-9_.-]{0,127}$')
_HEX64 = re.compile(r'^[0-9a-f]{64}$')

RUN_TABLE_HEADER = ['task_index', 'profile', 'entry', 'target', 'manifest_seed', 'q_seed', 'd_star', 'Q_return', 'DP_return',
                    'Dijkstra_return', 'Greedy_return', 'best_baseline_return', 'Q_minus_best_baseline', 'DP_minus_Q',
                    'Q_p_goal', 'DP_p_goal', 'Dijkstra_p_goal', 'Greedy_p_goal', 'Q_p_detected', 'DP_p_detected',
                    'Dijkstra_p_detected', 'Greedy_p_detected', 'q_sha256']
HISTORICAL_COMPARISON_HEADER = ['task_index', 'profile', 'entry', 'manifest_seed', 'q_seed', 'd_star', 'horizon', 'Q_return',
                                'DP_return', 'Dijkstra_return', 'Greedy_return', 'best_baseline', 'Q_p_goal', 'DP_p_goal',
                                'Q_minus_best_baseline', 'q_sha256']


class IntegrityError(Exception):
    def __init__(self, reason):
        super().__init__(reason)
        self.reason = reason


def _code_root():
    return CODE_ROOT


def _sha(data):
    return hashlib.sha256(data).hexdigest()


_REPARSE_POINT = 0x400        # FILE_ATTRIBUTE_REPARSE_POINT
_NAME_SURROGATE = 0x20000000  # reparse-tag bit set by tags that redirect to another name (symlink, junction, WSL link)


def _is_link(st):
    """True for a symlink, or a Windows reparse point that redirects the path (junction/mount point, symlink, WSL link).
    Non-redirecting reparse points (cloud-file placeholders, deduplication, compression) are ordinary files."""
    if stat.S_ISLNK(st.st_mode):
        return True
    return bool(getattr(st, 'st_file_attributes', 0) & _REPARSE_POINT and getattr(st, 'st_reparse_tag', 0) & _NAME_SURROGATE)


def _inside(base, rel, *, reason):
    """Return base/rel after refusing absolute or drive paths, any '..' component, and any link below base.

    Every existing component of the UNRESOLVED path under base is lstat()-ed, so a link is seen before resolution can
    hide it (dangling links included). Containment of the resolved path is still checked afterwards.
    base itself is the caller's trust root and is not inspected. Check-then-read is not atomic: a link swapped in after
    this check and before the read is not detected."""
    if not isinstance(rel, str) or not rel or '\\' in rel:
        raise IntegrityError(f'{reason}:bad_path')
    relative = PurePosixPath(rel)
    # ':' anywhere: Windows drive-relative paths ('C:x') and NTFS alternate data streams ('f.csv:hidden')
    if relative.is_absolute() or Path(rel).is_absolute() or Path(rel).drive or ':' in rel:
        raise IntegrityError(f'{reason}:bad_path')
    if any(part == '..' for part in relative.parts):
        raise IntegrityError(f'{reason}:path_escape')
    probe = base
    for part in relative.parts:
        probe = probe / part
        try:
            st = os.lstat(probe)
        except FileNotFoundError:
            break  # nothing below a missing component exists; the reader reports it as missing
        except OSError as error:
            raise IntegrityError(f'{reason}:unreadable_path') from error
        if _is_link(st):
            raise IntegrityError(f'{reason}:link')
    target = (base / relative).resolve()
    base_resolved = base.resolve()
    if target != base_resolved and base_resolved not in target.parents:
        raise IntegrityError(f'{reason}:path_escape')
    return target


def _read_pinned(path, expected, reason):
    try:
        data = path.read_bytes()
    except OSError as error:
        raise IntegrityError(f'{reason}:missing') from error
    if _sha(data) != expected:
        raise IntegrityError(f'{reason}:sha_mismatch')
    return data


def _json(data, reason):
    try:
        value = json.loads(data, parse_constant=lambda c: (_ for _ in ()).throw(ValueError(c)))
    except ValueError as error:
        raise IntegrityError(f'{reason}:unparseable') from error
    if not isinstance(value, dict):
        raise IntegrityError(f'{reason}:not_object')
    return value


def _csv(data, header, reason):
    try:
        reader = csv.reader(io.StringIO(data.decode('utf-8'), newline=''))
        rows = list(reader)
    except (UnicodeDecodeError, csv.Error) as error:
        raise IntegrityError(f'{reason}:unparseable') from error
    if not rows or (header is not None and rows[0] != header):
        raise IntegrityError(f'{reason}:schema')
    head = rows[0]
    out = []
    for row in rows[1:]:
        if len(row) != len(head):
            raise IntegrityError(f'{reason}:ragged_row')
        out.append(dict(zip(head, row)))
    return out


def _float(value, reason, *, allow_empty=False):
    if allow_empty and value == '':
        return None
    try:
        x = float(value)
    except (TypeError, ValueError) as error:
        raise IntegrityError(f'{reason}:not_number') from error
    if not math.isfinite(x):
        raise IntegrityError(f'{reason}:non_finite')
    return x


def _int(value, reason):
    try:
        if str(int(value)) != str(value):
            raise ValueError(value)
        return int(value)
    except (TypeError, ValueError) as error:
        raise IntegrityError(f'{reason}:not_integer') from error


def _manifest_files(directory, manifest, required, reason):
    """Exact required file set; safe names only; every SHA re-computed. Returns {name: bytes}."""
    files = manifest.get('files')
    if not isinstance(files, dict) or not files:
        raise IntegrityError(f'{reason}:no_files_listed')
    if sorted(files) != sorted(required):
        raise IntegrityError(f'{reason}:file_set_mismatch')
    out = {}
    for name in sorted(files):
        if not _SAFE_NAME.fullmatch(name) or '..' in name:
            raise IntegrityError(f'{reason}:unsafe_name')
        path = _inside(directory, name, reason=reason)
        if path.parent != directory.resolve():
            raise IntegrityError(f'{reason}:path_escape')
        expected = files[name]
        if not isinstance(expected, str) or not _HEX64.fullmatch(expected):
            raise IntegrityError(f'{reason}:bad_digest:{name}')
        out[name] = _read_pinned(path, expected, f'{reason}:{name}')
    return out


def _check_grid(rows, plan, full, reason, *, has_target):
    expected = {(t, m, q) for t in range(len(plan['tasks'])) for m in full['manifest_seeds'] for q in full['q_seeds']}
    seen = set()
    for row in rows:
        key = (_int(row['task_index'], reason), _int(row['manifest_seed'], reason), _int(row['q_seed'], reason))
        if key in seen:
            raise IntegrityError(f'{reason}:duplicate_identity')
        seen.add(key)
        if key not in expected:
            raise IntegrityError(f'{reason}:unexpected_identity')
        task = plan['tasks'][key[0]]
        if row['profile'] != task['profile'] or row['entry'] != task['entry'] or (has_target and row['target'] != task['target']):
            raise IntegrityError(f'{reason}:identity_vs_plan')
        if _int(row['d_star'], reason) != task['d_star']:
            raise IntegrityError(f'{reason}:d_star_vs_plan')
        if not _HEX64.fullmatch(row['q_sha256']):
            raise IntegrityError(f'{reason}:q_sha256_format')
    if seen != expected:
        raise IntegrityError(f'{reason}:grid_incomplete')


def verify_release(root=None, *, model_digest=None):
    """Verify the full chain and return parsed, verified content. Raises IntegrityError on any failure."""
    root = Path(root) if root is not None else _code_root()
    if model_digest is None:
        from rladpath.env.goal_a_v4.analysis import model_source_digest
        model_digest = model_source_digest
    lock = _json(_read_pinned(_inside(root, SOURCE_LOCK_REL, reason='source_lock'), SOURCE_LOCK_SHA256, 'source_lock'), 'source_lock')
    full = _json(_read_pinned(_inside(root, FULL_PLAN_REL, reason='full_plan'), FULL_PLAN_SHA256, 'full_plan'), 'full_plan')
    try:
        dataset_sha, plan_sha, config_sha = lock['dataset_sha256'], lock['plan_sha256'], lock['config_sha256']
        model_sha = lock['model_source_digest']
        links = {'source_lock': full['source_lock_sha256'] == SOURCE_LOCK_SHA256,
                 'task_plan': full['task_plan_sha256'] == plan_sha,
                 'dataset': full['dataset_sha256'] == dataset_sha, 'config': full['config_sha256'] == config_sha,
                 'model': full['model_source_digest'] == model_sha,
                 'task_plan_listed': lock['files'].get(full['task_plan']) == plan_sha,
                 'dataset_listed': lock['files'].get(full['dataset']) == dataset_sha,
                 'config_listed': lock['files'].get(CONFIG_REL) == config_sha}
    except (KeyError, TypeError, AttributeError) as error:
        raise IntegrityError('lock_or_plan_schema') from error
    broken = [k for k, ok in links.items() if not ok]
    if broken:
        raise IntegrityError(f'lock_plan_link:{broken[0]}')
    if not str(full['dataset']).startswith('datasets/'):
        raise IntegrityError('dataset:path_outside_datasets')
    _read_pinned(_inside(root, full['dataset'], reason='dataset'), dataset_sha, 'dataset')
    plan = _json(_read_pinned(_inside(root, full['task_plan'], reason='task_plan'), plan_sha, 'task_plan'), 'task_plan')
    config_bytes = _read_pinned(_inside(root, CONFIG_REL, reason='config'), config_sha, 'config')
    if model_digest() != model_sha:
        raise IntegrityError('model:digest_changed')
    if len(plan.get('tasks') or []) != full.get('task_count'):
        raise IntegrityError('task_plan:task_count')

    registry = _json(_read_pinned(_inside(root, RELEASE_REGISTRY_REL, reason='registry'), RELEASE_REGISTRY_SHA256, 'registry'), 'registry')
    if registry.get('source_lock_sha256') != SOURCE_LOCK_SHA256 or registry.get('full_plan_sha256') != FULL_PLAN_SHA256:
        raise IntegrityError('registry:anchor_link')
    results_root = _inside(root, RESULTS_ROOT_REL, reason='results_root')
    verified = {}
    for slot in ('served', 'historical'):
        entry = registry.get(slot)
        if not isinstance(entry, dict):
            raise IntegrityError(f'registry:{slot}_missing')
        rel = entry.get('dir', '')
        if not isinstance(rel, str) or not rel.startswith(RESULTS_ROOT_REL + '/'):
            raise IntegrityError(f'{slot}:dir_outside_results_root')
        directory = _inside(results_root, rel[len(RESULTS_ROOT_REL) + 1:], reason=slot)
        if not directory.is_dir():
            raise IntegrityError(f'{slot}:dir_missing')
        man_name = entry.get('manifest', '')
        if not _SAFE_NAME.fullmatch(man_name or ''):
            raise IntegrityError(f'{slot}:manifest_name')
        manifest = _json(_read_pinned(_inside(directory, man_name, reason=slot), entry.get('manifest_sha256'), f'{slot}:manifest'),
                         f'{slot}:manifest')
        required = entry.get('required_files')
        if not isinstance(required, list) or not required or len(set(required)) != len(required):
            raise IntegrityError(f'registry:{slot}_required_files')
        files = _manifest_files(directory, manifest, required, slot)
        verified[slot] = {'dir': rel, 'manifest': manifest, 'manifest_sha256': entry['manifest_sha256'], 'files': files,
                          'result_version': entry.get('result_version')}

    # historical manifest identity (uses its own field names: plan_sha256 is the TASK plan file digest)
    hist = verified['historical']['manifest']
    hist_expect = {'dataset_sha256': dataset_sha, 'plan_sha256': plan_sha, 'config_sha256': config_sha, 'model_sha256': model_sha,
                   'runs': full['q_runs']}
    bad = [k for k, v in hist_expect.items() if hist.get(k) != v]
    if bad:
        raise IntegrityError(f'historical:identity:{bad[0]}')
    hist_rows = _csv(verified['historical']['files']['FULL_COMPARISON_V4.csv'], HISTORICAL_COMPARISON_HEADER, 'historical:comparison')
    _check_grid(hist_rows, plan, full, 'historical:comparison', has_target=False)

    served = verified['served']['manifest']
    served_expect = {'dataset_sha256': dataset_sha, 'task_plan_sha256': plan_sha, 'config_sha256': config_sha,
                     'model_source_digest': model_sha, 'source_lock_sha256': SOURCE_LOCK_SHA256,
                     'full_plan_sha256': FULL_PLAN_SHA256, 'runs': full['q_runs'], 'jobs': full['jobs'],
                     'tasks': full['task_count'], 'horizon': full['horizon'], 'episodes': full['episodes'],
                     'result_version': registry.get('served_result_version')}
    bad = [k for k, v in served_expect.items() if served.get(k) != v]
    if bad:
        raise IntegrityError(f'served:identity:{bad[0]}')
    sf = verified['served']['files']
    runs = _csv(sf['RUN_TABLE.csv'], RUN_TABLE_HEADER, 'served:run_table')
    _check_grid(runs, plan, full, 'served:run_table', has_target=True)
    numeric = [c for c in RUN_TABLE_HEADER if c.endswith(('_return', '_p_goal', '_p_detected')) or c in ('Q_minus_best_baseline', 'DP_minus_Q')]
    sums = {}
    for row in runs:
        values = {c: _float(row[c], f'served:run_table:{c}') for c in numeric}
        if values['Q_return'] > values['DP_return'] + 1e-9:
            raise IntegrityError('served:run_table:q_over_dp')
        for c in ('Q_p_goal', 'DP_p_goal', 'Dijkstra_p_goal', 'Greedy_p_goal'):
            if not 0.0 <= values[c] <= 1.0:
                raise IntegrityError('served:run_table:probability_range')
        acc = sums.setdefault(row['profile'], {'n': 0, 'q': 0.0, 'dp': 0.0, 'dij': 0.0, 'gr': 0.0})
        acc['n'] += 1
        acc['q'] += values['Q_return']
        acc['dp'] += values['DP_return']
        acc['dij'] += values['Dijkstra_return']
        acc['gr'] += values['Greedy_return']
    descriptive = _csv(sf['PROFILE_DESCRIPTIVE.csv'], None, 'served:descriptive')
    by_profile = {r['profile']: r for r in descriptive}
    if sorted(p for p in by_profile if p != 'ALL_PROFILES_SECONDARY') != sorted(PROFILES) or len(by_profile) != len(descriptive):
        raise IntegrityError('served:descriptive:profiles')
    for prof in PROFILES:
        row = by_profile[prof]
        acc = sums.get(prof)
        if acc is None or _int(row['n_runs'], 'served:descriptive') != acc['n']:
            raise IntegrityError('served:descriptive:count_vs_run_table')
        for col, key in (('q_return_mean', 'q'), ('dp_return_mean', 'dp'), ('dijkstra_return_mean', 'dij'), ('greedy_return_mean', 'gr')):
            if abs(_float(row[col], 'served:descriptive') - acc[key] / acc['n']) > 1e-9:
                raise IntegrityError('served:descriptive:mean_vs_run_table')
    stats = _csv(sf['STATISTICAL_TESTS_CORRECTED.csv'], None, 'served:statistics')
    stats_by = {r['profile']: r for r in stats}
    if sorted(stats_by) != sorted(PROFILES) or len(stats) != len(PROFILES):
        raise IntegrityError('served:statistics:profiles')
    for row in stats:
        for col in ('primary_p', 'primary_p_holm', 'secondary_wilcoxon_task_p', 'sensitivity_job_level_wilcoxon_p',
                    'legacy_seed_level_scipy_p', 'min_attainable_p'):
            p = _float(row[col], f'served:statistics:{col}', allow_empty=True)
            if p is not None and not 0.0 <= p <= 1.0:
                raise IntegrityError('served:statistics:p_range')
        for col in ('mean_diff_task_level', 'ci95_low_t', 'ci95_high_t'):
            _float(row[col], f'served:statistics:{col}', allow_empty=True)
        if row['primary_p'] == '' and not row['p_null_reason']:
            raise IntegrityError('served:statistics:null_p_without_reason')
    return {'root': root, 'lock': lock, 'full': full, 'plan': plan, 'config_bytes': config_bytes, 'registry': registry,
            'served': verified['served'], 'historical': verified['historical'], 'descriptive': by_profile, 'statistics': stats_by,
            'run_count': len(runs)}
