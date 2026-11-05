"""Durable checkpoint of the deep retry stage, so a run survives a process crash or an API restart.

Rules this module enforces (the runner and the API rely on them):

* Atomic: every write goes to a temporary file, is flushed and fsynced, and replaces the checkpoint in one step. A
  crash leaves either the previous checkpoint or the new one, never half of one.
* Versioned and self-verifying: `schema` names the layout and `sha256` covers the body, so a truncated, edited or
  foreign file is reported (with its reason) and never read as valid.
* Fingerprinted: a checkpoint is reused only when every identity field matches. A mismatch discards the old
  evidence, names the field, and changes no verdict (a mismatch is never "unreachable" or "not adaptive").
* An attempt is complete only once it is in the file. The candidate that was running when the process died is
  recorded as `in_flight` and is run again from scratch.
* The deadline is persisted once (`started_at`, `deadline_at`) and never re-granted by a resume.
"""
from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from time import time

SCHEMA = 'rladpath-retry-checkpoint-v1'
IDENTITY_FIELDS = ('dataset_id', 'config_identity', 'graph_fingerprint', 'catalog_fingerprint', 'parser_version',
                   'action_model_version', 'selector_version', 'contract_version', 'analysis_profile', 'ladder',
                   'limits', 'source_zip_sha256', 'task_selection_mode', 'task', 'scenario',
                   # GD8: absent (None) for the legacy shortlist selector, so an old checkpoint never resumes under the exhaustive one.
                   'selection_strategy', 'candidate_universe',
                   # GD9: the resumable search engine; None for every checkpoint written before continuous search existed.
                   'search_engine')


class CheckpointError(Exception):
    """The checkpoint exists but cannot be trusted. `code`: unreadable | schema | digest."""

    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def _canonical(body):
    return json.dumps(body, sort_keys=True, ensure_ascii=False, separators=(',', ':'), default=str)


def _digest(body):
    return hashlib.sha256(_canonical(body).encode('utf-8')).hexdigest()


def atomic_write(path, body):
    path = Path(path)
    payload = json.dumps({'schema': SCHEMA, 'sha256': _digest(body), 'body': json.loads(_canonical(body))},
                         ensure_ascii=False, indent=1)
    temporary = path.with_name(path.name + '.tmp')
    with open(temporary, 'w', encoding='utf-8') as handle:
        handle.write(payload)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(temporary, path)


def read(path):
    """(body, None) when valid, else (None, reason): missing | unreadable | schema | digest."""
    path = Path(path)
    if not path.is_file():
        return None, 'missing'
    try:
        raw = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None, 'unreadable'
    if not isinstance(raw, dict) or raw.get('schema') != SCHEMA:
        return None, 'schema' if isinstance(raw, dict) and 'schema' in raw else 'unreadable'
    body = raw.get('body')
    if not isinstance(body, dict) or raw.get('sha256') != _digest(body):
        return None, 'digest'
    return body, None


def mismatches(stored, current):
    return [{'field': field, 'stored': stored.get(field), 'current': current.get(field), 'reason': 'identity_changed'}
            for field in IDENTITY_FIELDS if stored.get(field) != current.get(field)]


def public_row(row):
    """Only what a reader may keep: no private enumeration/audit objects."""
    return json.loads(json.dumps({k: v for k, v in row.items() if not k.startswith('_')}, default=str))


def _iso(epoch):
    return datetime.fromtimestamp(epoch, timezone.utc).isoformat()


class CheckpointStore:
    def __init__(self, path, identity, *, now=time):
        self.path, self.identity, self.now = Path(path), dict(identity), now
        self.state = None
        self.info = None

    # ---------------------------------------------------------------- opening
    def begin(self, *, workflow_deadline_seconds, selection_deadline_seconds):
        """Open the checkpoint for this run: fresh, resumed, or fresh after a fingerprint mismatch.
        A checkpoint that cannot be trusted raises CheckpointError (fail closed); it is left on disk untouched."""
        stored, problem = read(self.path)
        now = self.now()
        if problem not in (None, 'missing'):
            raise CheckpointError(problem, f'checkpoint không dùng được ({problem}): {self.path.name}')
        diffs = [] if stored is None else mismatches(stored['identity'], self.identity)
        if stored is not None and not diffs:
            self.state = stored
            self.state['resume_count'] = int(stored.get('resume_count', 0)) + 1
            mode = 'resumed'
        else:
            # A mismatch drops the old attempts but keeps the persisted clock: resuming never grants a new deadline.
            started = stored['started_at'] if stored is not None else now
            self.state = {'identity': self.identity, 'started_at': started,
                          # `None` = no absolute workflow deadline (exhaustive Auto): supervision is per attempt (heartbeat).
                          'deadline_at': stored['deadline_at'] if stored is not None else (
                              None if workflow_deadline_seconds is None else started + workflow_deadline_seconds),
                          'selection_deadline_at': (stored['selection_deadline_at'] if stored is not None else (
                              None if selection_deadline_seconds is None else started + selection_deadline_seconds)),
                          'no_absolute_deadline': (stored['no_absolute_deadline'] if stored is not None and 'no_absolute_deadline' in stored
                                                   else workflow_deadline_seconds is None),
                          'attempts': [], 'in_flight': None, 'status': 'running', 'stop_reason': None,
                          'resume_count': int(stored.get('resume_count', 0)) + 1 if stored is not None else 0}
            mode = 'fresh' if stored is None else 'fresh_after_mismatch'
        self.info = {'mode': mode, 'mismatches': diffs, 'resume_count': self.state['resume_count'],
                     'started_at': self.state['started_at'], 'deadline_at': self.state['deadline_at'],
                     'selection_deadline_at': self.state['selection_deadline_at'],
                     'deadline_exhausted': self.state['deadline_at'] is not None and now >= self.state['deadline_at']}
        self.state['status'] = 'running'
        self._save()
        return self.info

    # ---------------------------------------------------------------- clocks
    def remaining(self, which='workflow', *, now=None):
        at = self.state['deadline_at' if which == 'workflow' else 'selection_deadline_at']
        if at is None:
            return float('inf')
        return max(0.0, at - (self.now() if now is None else now))

    def elapsed(self, *, now=None):
        return round((self.now() if now is None else now) - self.state['started_at'], 3)

    @property
    def saved_at(self):
        return self.state.get('saved_at')

    # ---------------------------------------------------------------- attempts
    def attempt(self, digest, round_number, entry, target, goal_mode, horizon, base_signature):
        """A committed attempt for exactly this pair, round and starting state; otherwise None."""
        for record in self.state['attempts']:
            if (record['digest'], record['round'], record['entry'], record['target'], record['goal_mode'],
                    record['horizon'], list(record['base_signature'])) == (
                    digest, round_number, entry, target, goal_mode, horizon, list(base_signature)):
                return record
        return None

    def mark_in_flight(self, digest, round_number):
        self.state['in_flight'] = {'digest': digest, 'round': round_number, 'since': self.now()}
        self._save()

    def commit_attempt(self, record):
        record = {**record, 'row': public_row(record['row']), 'completed_at': self.now()}
        # Written to the file first; only a successful replace makes the attempt count as complete.
        pending = {**self.state, 'attempts': self.state['attempts'] + [record], 'in_flight': None}
        self._save(pending)
        self.state = pending

    def note(self, **fields):
        """Merge progress facts (phase, batch, pair, round, coverage, best-so-far, used time, stop reason) and save atomically."""
        self.state.setdefault('extra', {}).update(fields)
        self._save()

    def finish(self, stop_reason):
        self.state.update(status='finished', stop_reason=stop_reason, in_flight=None)
        self._save()

    def _save(self, state=None):
        state = self.state if state is None else state
        state['saved_at'] = _iso(self.now())
        atomic_write(self.path, state)
