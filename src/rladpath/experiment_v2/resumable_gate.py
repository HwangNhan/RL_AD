"""The adaptive-opportunity gate that continues across slices (`resumable-gate-v1`).

`v22.audit_task22` is one call: (1) exact enumeration of the task's minimal routes, (2) an exact finite-horizon DP with action values over the
security-aware MDP (`adaptive_gate.solve_with_action_values`, a recursive memoised backward induction), (3) a handful of cheap exact post-steps (occupancy, static
Dijkstra value, policy switches, witness lengths). Only (1) and (2) can be long. Neither the audit nor the DP can resume, and both are locked.

This module splits the gate into the same exact steps without editing them:
* stage `routes`  : the resumable route engine (or a COMPLETE enumeration the candidate already has, when its identity matches);
* stage `dp`      : `ResumableDP`, an explicit-stack re-statement of the DP. Its frames are rebuilt by replaying the (action, success, detected) outcomes that led
                    to them, and the memo is committed per slice, so a restart continues and never recomputes a stored state. Floats are accumulated in
                    exactly the order of the recursive original, so the table is identical, bit for bit;
* stage `audit`   : the locked `audit_task22` itself, run once with the COMPLETE enumeration and the COMPLETE DP table injected (`enumeration=` is its own
                    documented reuse parameter; the DP table goes in through a temporary replacement of `adaptive_gate.solve_with_action_values`, undone in a
                    `finally`). Thresholds, switches and the verdict are therefore the gate's own.

Tri-state: `pass` is `None` until all three stages are complete. A slice limit, a resource error or a restart never produces `False`. There is no RNG anywhere in
this gate (the DP is exact and deterministic), so a resume cannot change a seed. No learned quantity of any kind is read.
"""
from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path
from time import perf_counter

from rladpath.env.attack_path_env import AttackPathEnv
from rladpath.evaluation import choke_point_ground_truth as gt
from rladpath.experiment_v2 import adaptive_gate, v22
from rladpath.experiment_v2 import resumable_routes as rr
from rladpath.experiment_v2 import resumable_search as rs

ENGINE_VERSION = 'resumable-gate-v1'
DP_ENGINE_VERSION = 'resumable-dp-v1'


def _digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':'), default=str).encode('utf-8')).hexdigest()


def _tuplify(value):
    return tuple(_tuplify(v) for v in value) if isinstance(value, list) else value


def merge_dp_bodies(bodies):
    return {'slice': bodies[-1]['slice'], 'new_memo': [m for b in bodies for m in b['new_memo']], 'frames': bodies[-1]['frames']}


class ResumableDP:
    """`adaptive_gate.solve_with_action_values` as a state machine; `table` equals the original's table exactly once `done`."""

    def __init__(self, env, directory, *, identity, clock=perf_counter, cancel_check=None, check_every=rs.CHECK_EVERY, hooks=None, resources=None,
                 compact_after=rs.COMPACT_AFTER):
        self.env, self.directory, self.clock, self.cancel_check = env, Path(directory), clock, cancel_check
        self.compact_after = max(2, int(compact_after))
        self.check_every, self.hooks, self.resources, self.identity = max(1, int(check_every)), hooks or {}, resources or {}, identity
        self.directory.mkdir(parents=True, exist_ok=True)
        for stale in self.directory.glob('*.tmp'):
            stale.unlink(missing_ok=True)
        self.memo, self.table, self.frames = {}, {}, []
        self.resumed = (self.directory / 'head.json').is_file()
        self.head = {'schema': rs.SCHEMA, 'engine_version': DP_ENGINE_VERSION, **identity, 'slice': 0, 'committed_slices': [], 'cumulative_states': 0,
                     'cumulative_elapsed_seconds': 0.0, 'done': False, 'segments': [], 'memo_count': 0}
        if self.resumed:
            self._load()
        else:
            self.frames = [self._frame([])]

    def _state_of(self, history):
        state = self.env.initial_state()
        for action_id, success, detected in history:
            state = self.env.outcome(state, action_id, success, detected)[0]
        return state

    def _frame(self, history, state=None):
        state = self._state_of(history) if state is None else state
        return {'history': history, 'state': state, 'key': self.env.decision_key(state), 'actions': sorted(self.env.legal_actions(state)), 'ai': 0, 'oi': 0,
                'total': 0.0, 'values': {}, 'dist': None, 'pend': None}

    def _load(self):
        head, _ = rs.read_sealed(self.directory / 'head.json')
        if head.get('engine_version') != DP_ENGINE_VERSION or head.get('schema') != rs.SCHEMA:
            raise rs.SearchError('checkpoint_upgrade_required', 'checkpoint DP dùng engine khác; cần nâng cấp, không resume âm thầm')
        differing = [k for k, v in self.identity.items() if head.get(k) != v]
        if differing:
            raise rs.SearchError('fingerprint_mismatch', 'checkpoint DP không khớp dữ liệu hiện tại (' + ', '.join(differing) + ')', differing)
        frames, expected = [], 1
        for record in head['segments']:
            body, digest = rs.read_sealed(self.directory / record['file'])
            expected = rs.check_segment(body, digest, record, expected)
            for entry in body['new_memo']:
                key = _tuplify(entry['k'])
                self.memo[key] = entry['value']
                self.table[key] = {'best': entry['best'], 'value': entry['value'], 'values': entry['values']}
            frames = body['frames']
        rs.drop_unreferenced(self.directory, head)
        self.head = head
        self.frames = [] if head['done'] else self._restore(frames)

    def _restore(self, data):
        out = []
        for f in data:
            history = [tuple(h) for h in f['history']]
            frame = self._frame(history)
            frame.update(ai=f['ai'], oi=f['oi'], total=f['total'], values=dict(f['values']), pend=f['pend'])
            if frame['ai'] < len(frame['actions']) and frame['oi'] > 0 or f['pend'] is not None:
                frame['dist'] = self.env.outcome_distribution(frame['state'], frame['actions'][frame['ai']])
            out.append(frame)
        return out

    @property
    def done(self):
        return self.head['done']

    def run_slice(self, max_states, max_seconds):
        if self.head['done']:
            return {'status': 'complete', 'done': True, 'cumulative_states': self.head['cumulative_states'], 'states_in_slice': 0, 'slice': self.head['slice']}
        probe = self.resources.get('free_bytes')
        if (probe() if probe else shutil.disk_usage(self.directory).free) < rs.MIN_FREE_BYTES:
            return {'status': 'resource_error', 'code': 'insufficient_disk', 'action': rs.ERROR_ACTION['insufficient_disk'], 'done': False}
        fraction = self.resources.get('available_memory_fraction', rs.available_memory_fraction)()
        if fraction is not None and fraction < rs.MIN_MEMORY_FRACTION:
            return {'status': 'resource_error', 'code': 'memory_pressure', 'action': rs.ERROR_ACTION['memory_pressure'], 'done': False}
        started, solved, tick, new_memo, stop = self.clock(), 0, 0, [], None
        env = self.env
        while self.frames:
            if solved >= max_states:
                stop = 'max_states'
                break
            if self.clock() - started >= max_seconds:
                stop = 'max_seconds'
                break
            tick += 1
            if tick % self.check_every == 0 and self.cancel_check and self.cancel_check():
                stop = 'cancelled'
                break
            top = self.frames[-1]
            if top['ai'] >= len(top['actions']):
                values = top['values']
                if values:
                    best = max(values.values())
                    best_action = next(a for a in sorted(values) if values[a] == best)
                else:
                    best, best_action = env.abandon(top['state'])[0], None
                self.memo[top['key']] = best
                self.table[top['key']] = {'best': best_action, 'value': best, 'values': values}
                new_memo.append({'k': top['key'], 'best': best_action, 'value': best, 'values': values})
                solved += 1
                self.frames.pop()
                if self.frames:
                    parent = self.frames[-1]
                    p, reward = parent['pend']
                    parent['total'] += p * (reward + best)
                    parent['pend'], parent['oi'] = None, parent['oi'] + 1
                continue
            action_id = top['actions'][top['ai']]
            if top['dist'] is None:
                top['dist'], top['total'] = env.outcome_distribution(top['state'], action_id), 0.0
            if top['oi'] >= len(top['dist']):
                top['values'][action_id] = top['total']
                top['ai'], top['oi'], top['dist'] = top['ai'] + 1, 0, None
                continue
            probability, success, detected = top['dist'][top['oi']]
            if probability == 0.0:
                top['oi'] += 1
                continue
            nxt, reward, done, _ = env.outcome(top['state'], action_id, success, detected)
            if done:
                top['total'] += probability * (reward + 0.0)
                top['oi'] += 1
                continue
            nkey = env.decision_key(nxt)
            if nkey in self.memo:
                top['total'] += probability * (reward + self.memo[nkey])
                top['oi'] += 1
                continue
            top['pend'] = (probability, reward)
            self.frames.append(self._frame(top['history'] + [(action_id, success, detected)], nxt))
        elapsed = self.clock() - started
        failure = self._commit(solved, elapsed, new_memo, finished=not self.frames)
        if failure is not None:
            return failure
        return {'status': 'complete' if self.head['done'] else 'paused_for_next_slice', 'done': self.head['done'], 'slice': self.head['slice'],
                'states_in_slice': solved, 'cumulative_states': self.head['cumulative_states'], 'slice_stop': stop, 'stack_depth': len(self.frames)}

    def _commit(self, solved, elapsed, new_memo, finished):
        number = self.head['slice'] + 1
        segment = {'slice': number, 'new_memo': [{**m, 'k': m['k']} for m in new_memo],
                   'frames': [{'history': [list(h) for h in f['history']], 'ai': f['ai'], 'oi': f['oi'], 'total': f['total'], 'values': f['values'],
                               'pend': list(f['pend']) if f['pend'] else None} for f in self.frames]}
        probe = self.resources.get('free_bytes')
        if (probe() if probe else shutil.disk_usage(self.directory).free) < rs.MIN_FREE_BYTES + len(rs._canonical(segment)) * 3:
            self._reload()
            return {'status': 'resource_error', 'code': 'insufficient_disk', 'action': rs.ERROR_ACTION['insufficient_disk'], 'done': False}
        name = f'slice_{number:06d}.json'
        try:
            rs.write_sealed(self.directory / name, segment)
            head = {**self.head, 'slice': number, 'committed_slices': self.head['committed_slices'] + [number],
                    'cumulative_states': self.head['cumulative_states'] + solved,
                    'cumulative_elapsed_seconds': round(self.head['cumulative_elapsed_seconds'] + elapsed, 6), 'done': finished, 'memo_count': len(self.memo),
                    'segments': self.head['segments'] + [{'file': name, 'sha256': rs.body_digest(segment)}]}
            if self.hooks.get('before_head_replace'):
                self.hooks['before_head_replace']()
            rs.write_sealed(self.directory / 'head.json', head, after_replace=self.hooks.get('after_head_replace'))
        except OSError:
            self._reload()
            return {'status': 'resource_error', 'code': 'checkpoint_write_failed', 'action': rs.ERROR_ACTION['checkpoint_write_failed'], 'done': False}
        self.head = head
        if len(head['segments']) >= self.compact_after:
            try:
                folded = rs.compact_segments(self.directory, self.head, merge_dp_bodies, self.hooks)
            except (OSError, rs.SearchError):
                folded = None
            if folded is not None:
                self.head = folded
        return None

    def _reload(self):
        self.memo, self.table, self.frames = {}, {}, []
        if (self.directory / 'head.json').is_file():
            self._load()
        else:
            self.frames = [self._frame([])]


class _Substituted:
    """Temporarily answers `adaptive_gate.solve_with_action_values` with an already complete table, then restores the original."""

    def __init__(self, table):
        self.table, self.calls = table, 0

    def __enter__(self):
        self.original = adaptive_gate.solve_with_action_values

        def replacement(env, max_states=300000, deadline=None):
            self.calls += 1
            return self.table
        adaptive_gate.solve_with_action_values = replacement
        return self

    def __exit__(self, *exc):
        adaptive_gate.solve_with_action_values = self.original
        return False


class ResumableGate:
    def __init__(self, cfg, table, p_max, graph, actions, task, dataset_id, directory, *, parser_version=None, routes=None, clock=perf_counter,
                 cancel_check=None, hooks=None, resources=None, on_expand=None):
        self.cfg, self.table, self.p_max, self.graph, self.actions = cfg, table, p_max, graph, actions
        self.task, self.dataset_id, self.directory, self.clock = dict(task), dataset_id, Path(directory), clock
        self.cancel_check, self.hooks, self.resources, self.on_expand = cancel_check, hooks, resources, on_expand
        self.env = v22.make_env22(cfg, table, p_max, graph, actions, self.task)
        self.plain = AttackPathEnv(graph, self.env.actions_dict, self.task['entry'], self.task['target'], self.task['horizon'],
                                   self.task.get('goal_mode', 'OBJECT_CONTROL'), action_model_version='a3-capabilities-v2')
        self.expected = {'graph_fingerprint': gt.graph_fingerprint(self.plain.G), 'catalog_fingerprint': gt.catalog_fingerprint(self.plain.actions_dict),
                         'entry': self.task['entry'], 'target': self.task['target'], 'horizon': int(self.task['horizon']),
                         'goal_mode': self.task.get('goal_mode', 'OBJECT_CONTROL')}
        # the parameter table has tuple keys, so it is fingerprinted through its repr (deterministic: loaded from file in a fixed order)
        self.identity = {'gate_engine': ENGINE_VERSION, 'input': _digest({**self.expected, 'parameters': hashlib.sha256(repr((cfg, table, p_max)).encode('utf-8')).hexdigest(),
                                                                            'parser_version': parser_version})}
        self.directory.mkdir(parents=True, exist_ok=True)
        task_meta = {'dataset_id': dataset_id, 'parser_version': parser_version, 'action_model_version': 'a3-capabilities-v2'}
        self.routes_result = None
        if routes is not None and routes.get('status') == 'complete_reachable' and routes.get('routes_complete') and routes.get('identity') == self.expected:
            self.routes_result = routes
        self.routes_engine = None if self.routes_result else rr.ResumableRoutes(self.plain, self.directory / 'routes', task=task_meta, clock=clock,
                                                                              cancel_check=cancel_check, on_expand=on_expand, hooks=hooks, resources=resources)
        self.dp = ResumableDP(self.env, self.directory / 'dp', identity=self.identity, clock=clock, cancel_check=cancel_check, hooks=hooks, resources=resources)
        self.result = None
        self.verdict_path = self.directory / 'verdict.json'
        if self.verdict_path.is_file():
            body, _ = rs.read_sealed(self.verdict_path)
            if body.get('input') != self.identity['input']:
                raise rs.SearchError('fingerprint_mismatch', 'verdict của gate không khớp đầu vào hiện tại', ['input'])
            self.result = body['verdict']

    def stage(self):
        if self.result is not None:
            return 'done'
        if self.routes_result is None and not (self.routes_engine and self.routes_engine.head['terminal']):
            return 'routes'
        return 'dp' if not self.dp.done else 'audit'

    def _pending(self, stage, **extra):
        return {'status': 'paused_for_next_slice', 'gate_complete': False, 'pass': None, 'stage': stage, 'reasons': [], 'audit': None, **extra}

    def run_slice(self, max_states, max_seconds):
        stage = self.stage()
        if stage == 'done':
            return self._done()
        if stage == 'routes':
            out = self.routes_engine.run_slice(max_states, max_seconds)
            if out['status'] in ('resource_error', 'cancelled_by_user'):
                return self._pending('routes', status=out['status'], code=out.get('code'), action=out.get('action'))
            if out['terminal'] and out['status'] != 'complete_reachable':
                return self._finish_unreachable(out)
            return self._pending('routes', states_in_slice=out['states_in_slice'], cumulative_states=out['cumulative_states'])
        if stage == 'dp':
            out = self.dp.run_slice(max_states, max_seconds)
            if out['status'] == 'resource_error':
                return self._pending('dp', status='resource_error', code=out['code'], action=out.get('action'))
            return self._pending('dp', states_in_slice=out.get('states_in_slice', 0), cumulative_states=out.get('cumulative_states', 0))
        return self._audit()

    def _routes(self):
        if self.routes_result is not None:
            return self.routes_result
        out = self.routes_engine._summary(self.routes_engine.head['status'])
        return {'status': out['status'], 'routes_complete': out['routes_complete'], 'routes': out['routes'], 'identity': out.get('identity')}

    def _finish_unreachable(self, out):
        verdict = {'pass': False, 'reasons': [f"enumeration_{out['status']}"], 'audit': {'enumeration_status': out['status'], 'rejection_reason': f"enumeration_{out['status']}"}}
        return self._seal(verdict)

    def _audit(self):
        found = self._routes()
        enumeration = {'status': found['status'], 'paths': found['routes'], 'identity': found.get('identity') or self.expected}
        with _Substituted(self.dp.table) as swap:
            row = v22.audit_task22(self.cfg, self.table, self.p_max, self.graph, self.actions, self.task, self.dataset_id, enumeration=enumeration)
        if swap.calls != 1:
            row['audit_note'] = f'DP substitution used {swap.calls} times'
        passed = bool(row['eligible_primary'] or row['eligible_secondary'])
        return self._seal({'pass': passed, 'reasons': [] if passed else [row['rejection_reason'] or 'adaptive_gate_not_eligible'], 'audit': row})

    def _seal(self, verdict):
        rs.write_sealed(self.verdict_path, {'input': self.identity['input'], 'verdict': verdict})
        self.result = verdict
        return self._done()

    def _done(self):
        return {'status': 'complete', 'gate_complete': True, 'terminal': True, 'stage': 'done', **self.result}

    def run(self, max_states, max_seconds, max_slices=None):
        taken, out = 0, self._pending(self.stage())
        while self.result is None and (max_slices is None or taken < max_slices):
            out = self.run_slice(max_states, max_seconds)
            taken += 1
            if out.get('status') in ('resource_error', 'cancelled_by_user'):
                return out
        return self._done() if self.result is not None else out
