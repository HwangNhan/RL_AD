"""Gate for the one official test run: frozen-config verification, run ledger, aggregation and verdict.

Nothing here reads ground truth. The scoring stage that does is in scripts/run_sealed_choke_test.py and may only
run after the predictions file has been written and hashed.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from statistics import mean

FROZEN_STATUS = 'frozen_before_test'
VERDICTS = ('rl_advantage', 'mixed_result', 'equivalent_on_locked_tasks', 'baseline_advantage',
            'insufficient_evidence', 'invalid_run')
MAIN_METHODS = ('q_learning', 'bfs', 'dijkstra')
REQUIRED_FIELDS = ('status', 'created_at', 'freeze_reason', 'q_learning', 'weights', 'planners', 'top_k',
                   'dependency_slice_sha256', 'hashes', 'source_fingerprints', 'locked_test_task_ids',
                   'comparison', 'config_sha256')
FORBIDDEN_FIELDS = ('slice_by_task', 'slice_action_count')


class FrozenConfigError(ValueError):
    pass


class LedgerError(RuntimeError):
    pass


def sha_file(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def canonical_hash(config):
    """Hash of the config with its own hash field removed; stable across key order."""
    body = {k: v for k, v in config.items() if k != 'config_sha256'}
    return hashlib.sha256(json.dumps(body, sort_keys=True, separators=(',', ':')).encode('utf-8')).hexdigest()


def verify_frozen(path, root):
    """Load a frozen config and verify its own hash and every referenced file hash. Raises on any mismatch."""
    root = Path(root)
    config = json.loads(Path(path).read_text(encoding='utf-8-sig'))
    missing = [f for f in REQUIRED_FIELDS if f not in config]
    if missing:
        raise FrozenConfigError(f'frozen config is missing {missing}')
    if config['status'] != FROZEN_STATUS:
        raise FrozenConfigError(f"status must be {FROZEN_STATUS}, got {config['status']!r}")
    if any(f in config for f in FORBIDDEN_FIELDS):
        raise FrozenConfigError('task-dependent results do not belong in a frozen config')
    if canonical_hash(config) != config['config_sha256']:
        raise FrozenConfigError('frozen config changed after the freeze (self hash mismatch)')
    from rladpath import amendments
    amended = []
    for relative, digest in {**config['hashes'], **config['source_fingerprints']}.items():
        status, _ = amendments.check(relative, digest, source_root=root)  # fail-closed
        if status is None:
            raise FrozenConfigError(f'{relative} changed after the freeze')
        if status != 'locked_match':
            amended.append({'file': relative, 'status': status})
    if amended:
        config['amendment_verified'] = amended
    return config


def check_test_tasks(protocol, config):
    """The official run covers exactly the locked test tasks and nothing else."""
    tasks = protocol['test_tasks']
    ids = [t['task_id'] for t in tasks]
    if sorted(ids) != sorted(config['locked_test_task_ids']) or len(ids) != 4:
        raise FrozenConfigError('test tasks differ from the four locked in the frozen config')
    return tasks


def reject_overrides(argv_overrides):
    """Tuning, grid search or weight overrides are not accepted by the sealed evaluator."""
    if argv_overrides:
        raise FrozenConfigError(f'overrides are not allowed in the sealed run: {sorted(argv_overrides)}')


class Ledger:
    """One official run id; a technical failure may be rerun with the same config and a stated reason."""

    def __init__(self, path):
        self.path = Path(path)

    def load(self):
        return json.loads(self.path.read_text(encoding='utf-8')) if self.path.exists() else None

    def begin(self, frozen_sha, run_id, now, rerun_reason=None):
        state = self.load()
        if state is None:
            state = {'official_run_id': run_id, 'frozen_config_sha256': frozen_sha, 'attempts': []}
        else:
            if state['frozen_config_sha256'] != frozen_sha:
                raise LedgerError('a rerun may not change the frozen config')
            if any(a['status'] == 'evaluated' for a in state['attempts']):
                raise LedgerError('the official test run has already been evaluated')
            if state['attempts'] and state['attempts'][-1]['status'] == 'started':
                raise LedgerError('the previous attempt never finished; record it as failed_technical first')
            if not rerun_reason:
                raise LedgerError('a rerun needs a technical reason')
        attempt = {'attempt': len(state['attempts']) + 1, 'status': 'started', 'started_at': now,
                   'rerun_reason': rerun_reason}
        state['attempts'].append(attempt)
        self._write(state)
        return state['official_run_id'], attempt['attempt']

    def finish(self, status, now, detail=None):
        if status not in ('evaluated', 'failed_technical'):
            raise LedgerError(f'unknown final status {status!r}')
        state = self.load()
        state['attempts'][-1].update(status=status, finished_at=now, detail=detail)
        self._write(state)
        return state

    def _write(self, state):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(state, indent=2), encoding='utf-8')


def per_task_results(seed_rows, fields):
    """Q-learning seeds are averaged inside each task first; deterministic baselines count once."""
    grouped = {}
    for row in seed_rows:
        grouped.setdefault((row['method'], row['task_id']), []).append(row)
    out = []
    for (method, task_id), items in sorted(grouped.items()):
        row = {'method': method, 'task_id': task_id, 'positive_count': items[0]['positive_count'],
               'samples': len(items), 'cluster': items[0].get('cluster')}
        for f in fields:
            values = [i[f] for i in items if i.get(f) is not None]
            row[f] = mean(values) if values else None
        ranks = sorted(i['first_positive_rank'] for i in items if i.get('first_positive_rank') is not None)
        row['first_positive_rank'] = ranks[len(ranks) // 2] if ranks else None
        out.append(row)
    return out


def win_tie_loss(task_rows, challenger, baseline, metric, tolerance):
    a = {r['task_id']: r[metric] for r in task_rows if r['method'] == challenger}
    b = {r['task_id']: r[metric] for r in task_rows if r['method'] == baseline}
    record = {'win': 0, 'tie': 0, 'loss': 0}
    for task_id in a:
        if a[task_id] is None or b.get(task_id) is None:
            continue
        diff = a[task_id] - b[task_id]
        record['tie' if abs(diff) <= tolerance else 'win' if diff > 0 else 'loss'] += 1
    return {'challenger': challenger, 'baseline': baseline, 'metric': metric, 'tie_tolerance': tolerance, **record}


def verdict(task_rows, comparisons, replay_ok, task_count, metric, tolerance):
    """One of VERDICTS. Equal on the locked tasks is its own outcome; four tasks give no superiority claim."""
    if not replay_ok:
        return 'invalid_run'
    methods = {r['method'] for r in task_rows}
    if not set(MAIN_METHODS) <= methods or any(
            len([r for r in task_rows if r['method'] == m and r[metric] is not None]) < task_count
            for m in MAIN_METHODS):
        return 'insufficient_evidence'
    if all(c['win'] == 0 and c['loss'] == 0 for c in comparisons):
        return 'equivalent_on_locked_tasks'
    wins_all = all(c['win'] > c['loss'] for c in comparisons)
    loses_all = all(c['loss'] > c['win'] for c in comparisons)
    clean = lambda key: all(c[key] == 0 for c in comparisons)  # noqa: E731
    if wins_all and clean('loss'):
        return 'rl_advantage'
    if loses_all and clean('win'):
        return 'baseline_advantage'
    return 'mixed_result'
