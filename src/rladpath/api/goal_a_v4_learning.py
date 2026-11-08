"""Read-only, integrity-checked API data for the SUPPLEMENTARY learning-curve / reproduction check (15 runs).

Separate from the 615 registered runs and from corrected_results: its own manifest, pinned here. Fails closed: if the manifest,
the plan or any listed file (incl. every checkpoint snapshot) is missing or has another SHA-256, nothing is served.
All checks are recomputed from the files on every call (finite numbers, probability range, Q <= DP + tolerance, final
checkpoint == run result, original 615 row SHA == the one recorded in the plan).
"""
import csv
import hashlib
import io
import json
import math

from rladpath.paths import CODE_ROOT

from .goal_a_v4_integrity import IntegrityError, _inside

OUT_REL = 'outputs/review3/rl_goal_a_v4_learning_repro_v1'
MANIFEST_SHA256 = '560946ccfae2121561616c8675ea4d25bcad0eb038354c04f56f6427990c4467'
LABEL = 'Chẩn đoán học bổ sung — 15 lượt, không thuộc bộ 615 lượt gốc.'
TAIL_FROM = 40000  # variation shown over checkpoints with episode >= 40,000 (11 checkpoints per run)


class LearningIntegrityError(Exception):
    def __init__(self, reason):
        super().__init__(reason)
        self.reason = reason


def _root():
    return CODE_ROOT


def _read(root, rel, expected, reason):
    """Read root/rel under the main verifier's path policy (goal_a_v4_integrity._inside: every unresolved component below the
    code root is lstat-checked -> no symlink / junction / name-surrogate reparse point / dangling link; no '..', absolute,
    drive-relative, backslash or ':' path; resolved path must stay inside root), then check the SHA-256 of THOSE bytes.
    The caller parses the returned bytes; nothing is re-opened by path after verification."""
    if not isinstance(rel, str):
        raise LearningIntegrityError(f'{reason}:bad_path')
    try:
        path = _inside(root, rel, reason=reason)
    except IntegrityError as error:
        raise LearningIntegrityError(error.reason) from error
    try:
        data = path.read_bytes()
    except OSError as error:
        raise LearningIntegrityError(f'{reason}:missing') from error
    if not isinstance(expected, str) or hashlib.sha256(data).hexdigest() != expected:
        raise LearningIntegrityError(f'{reason}:sha_mismatch')
    return data


def _f(value, reason):
    try:
        x = float(value)
    except (TypeError, ValueError) as error:
        raise LearningIntegrityError(f'{reason}:not_numeric') from error
    if not math.isfinite(x):
        raise LearningIntegrityError(f'{reason}:non_finite')
    return x


def load():
    root = _root()
    manifest = json.loads(_read(root, f'{OUT_REL}/MANIFEST.json', MANIFEST_SHA256, 'manifest'))
    files = manifest.get('files')
    if not isinstance(files, dict) or not files:
        raise LearningIntegrityError('manifest:no_files')
    verified = {rel: _read(root, f'{OUT_REL}/{rel}' if isinstance(rel, str) else rel, digest, f'file:{rel}')
                for rel, digest in files.items()}
    for required in ('PLAN.json', 'PLAN.sha256', 'reproduction_comparison.csv', 'checkpoint_metrics.csv'):
        if required not in verified:
            raise LearningIntegrityError(f'manifest:missing:{required}')
    plan_bytes = verified['PLAN.json']
    if hashlib.sha256(plan_bytes).hexdigest() != manifest['plan_sha256'] or \
            verified['PLAN.sha256'].decode('utf-8').strip() != manifest['plan_sha256']:
        raise LearningIntegrityError('plan:sha_mismatch')
    plan = json.loads(plan_bytes)
    runs = plan['runs']
    for run in runs:  # ties every sample to the untouched original 615 row
        _read(root, run['original_row'], run['original_row_sha256'], f'original_row:{run["run_id"]}')
        for name in ('result.json', 'checkpoint_index.json', 'checkpoint_eval.json', 'RUN_DONE.json'):
            if f'runs/{run["run_id"]}/{name}' not in verified:
                raise LearningIntegrityError(f'manifest:missing:{run["run_id"]}/{name}')
    comparison = list(csv.DictReader(io.StringIO(verified['reproduction_comparison.csv'].decode('utf-8'))))
    points = list(csv.DictReader(io.StringIO(verified['checkpoint_metrics.csv'].decode('utf-8'))))
    tol = float(plan['comparison_rule']['metrics'].split('<=')[1].split()[0])
    if {c['run_id'] for c in comparison} != {r['run_id'] for r in runs} or len(comparison) != len(runs):
        raise LearningIntegrityError('comparison:identity')
    episodes = plan['checkpoints']['episodes']
    for run in runs:
        got = sorted(int(p['episode']) for p in points if p['run_id'] == run['run_id'])
        if got != episodes:
            raise LearningIntegrityError(f'checkpoints:incomplete:{run["run_id"]}')
    checks = {'non_finite': 0, 'probability_out_of_range': 0, 'q_above_dp': 0, 'final_checkpoint_mismatch': 0}
    for p in points:
        for k in ('expected_return', 'p_goal', 'p_detected', 'dp_return', 'dp_minus_q'):
            _f(p[k], f'point:{k}')
        if not (0 <= float(p['p_goal']) <= 1 and 0 <= float(p['p_detected']) <= 1):
            checks['probability_out_of_range'] += 1
        if float(p['expected_return']) > float(p['dp_return']) + tol:
            checks['q_above_dp'] += 1
    for run in runs:
        result = json.loads(verified[f'runs/{run["run_id"]}/result.json'])
        last = next(p for p in points if p['run_id'] == run['run_id'] and int(p['episode']) == episodes[-1])
        if float(last['expected_return']) != result['metrics']['q']['return'] or last['q_sha256'] != result['q_sha256']:
            checks['final_checkpoint_mismatch'] += 1
    if any(checks.values()):
        raise LearningIntegrityError('checks:' + ','.join(k for k, v in checks.items() if v))
    return plan, manifest, comparison, points, checks, tol


def payload():
    plan, manifest, comparison, points, checks, tol = load()
    truthy = lambda v: v == 'True'
    comp_out = []
    for c in comparison:
        diffs = {k[:-len('_absdiff')]: float(v) for k, v in c.items() if k.endswith('_absdiff')}
        comp_out.append({'runId': c['run_id'], 'profile': c['profile'], 'taskIndex': int(c['task_index']),
                         'manifestSeed': int(c['manifest_seed']), 'qSeed': int(c['q_seed']),
                         'qShaOriginal': c['q_sha256_original'], 'qShaNew': c['q_sha256_new'],
                         'qShaMatch': truthy(c['q_sha_match']), 'metricsWithinTolerance': truthy(c['metrics_within_tolerance']),
                         'rowIdentical': truthy(c['row_identical']), 'maxAbsDiff': max(diffs.values()),
                         'qReturnOriginal': float(c['q_return_original']), 'qReturnNew': float(c['q_return_new'])})
    curves = {}
    for p in points:
        curves.setdefault(p['run_id'], {'runId': p['run_id'], 'profile': p['profile'], 'taskIndex': int(p['task_index']),
                                        'manifestSeed': int(p['manifest_seed']), 'qSeed': int(p['q_seed']), 'points': []})
        curves[p['run_id']]['points'].append({
            'episode': int(p['episode']), 'expectedReturn': float(p['expected_return']), 'pGoal': float(p['p_goal']),
            'pDetected': float(p['p_detected']), 'dpMinusQ': float(p['dp_minus_q']), 'qSha256': p['q_sha256'],
            'trainBlockRewardMean': float(p['train_block_reward_mean']) if p['train_block_reward_mean'] else None,
            'trainBlockEpisodes': int(p['train_block_episodes']), 'checkpointFile': p['checkpoint_file']})
    for c in curves.values():
        c['points'].sort(key=lambda x: x['episode'])
        tail = [x['expectedReturn'] for x in c['points'] if x['episode'] >= TAIL_FROM]
        c['tailRange'] = {'from_episode': TAIL_FROM, 'checkpoints': len(tail), 'max_minus_min': max(tail) - min(tail)}
    n = len(comparison)
    return {'label': LABEL, 'statusStatement': plan['status_statement'], 'sampleRule': plan['sample_rule'],
            'scope': 'Kết quả trên mô hình mô phỏng (ADSynth-derived synthetic V2).',
            'manifestSha256': MANIFEST_SHA256, 'planSha256': manifest['plan_sha256'], 'tolerance': tol,
            'comparisonRule': plan['comparison_rule'],
            'summary': {'runs': n, 'qShaMatch': sum(c['qShaMatch'] for c in comp_out),
                        'metricsWithinTolerance': sum(c['metricsWithinTolerance'] for c in comp_out),
                        'rowIdentical': sum(c['rowIdentical'] for c in comp_out),
                        'checkpointsPerRun': plan['checkpoints']['count'], 'checkpointPoints': len(points),
                        'episodeRange': [plan['checkpoints']['episodes'][0], plan['checkpoints']['episodes'][-1]]},
            'checks': checks, 'comparison': comp_out, 'curves': list(curves.values()),
            'checkpointMeaning': plan['checkpoints']['meaning'], 'evaluation': plan['checkpoint_evaluation'],
            'trainBlocks': plan['checkpoints']['train_blocks'],
            'tailRangeDefinition': f'max − min of the checkpoint expected return over episodes {TAIL_FROM}–50,000 of one run',
            'meanLineDefinition': 'mean over the 3 manifests of one task (same Q seed); not a variation over Q seeds',
            'registered615Note': 'The 615 registered runs did not store checkpoint histories; these curves come only from '
                                 'the 15 supplementary runs and are not attached to the history of any registered run.'}
