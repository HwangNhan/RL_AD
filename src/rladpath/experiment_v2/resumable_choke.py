"""Choke-point counterfactuals that continue across slices (`resumable-choke-v1`), equivalent to the labelling in `choke_point_ground_truth.label_task`.

`label_task` takes the minimal routes of the task, builds the candidate dependencies (`_candidate_rows`), and for every candidate whose coverage is at
least `HIGH_IMPACT_COVERAGE` removes that one dependency, re-enumerates ALL minimal routes of the clone and labels the candidate from the route count that
is left. Each removal is an independent job and the labelling of a candidate depends on nothing but its own removal. This module keeps the job list, the
finished results and a pointer to the current job on disk; the current job is a `ResumableRoutes` engine with its own checkpoint, so a removal that needs
many slices simply continues, and a removal that finished is never run again. The locked module's helpers (`_candidate_rows`, `counterfactual_env`, the
thresholds) are imported read-only, so the labels are the ground truth's labels.

Tri-state: while any required removal is unfinished `choke_point_count` and `hard_choke_point_count` are `None` and `label` is `None`. A removal that
reaches a slice limit is not "no effect" and is not "unknown forever": it continues. `negative` (`not_choke_point`) exists only from a COMPLETE
re-enumeration. No learned quantity of any kind is read.
"""
from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path
from time import perf_counter

from rladpath.evaluation import choke_point_ground_truth as gt
from rladpath.experiment_v2 import resumable_routes as rr
from rladpath.experiment_v2 import resumable_search as rs
from rladpath.experiment_v2.choke_reporting import summarize_candidates

ENGINE_VERSION = 'resumable-choke-v1'


def _digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':')).encode('utf-8')).hexdigest()


class ResumableChoke:
    def __init__(self, env, directory, *, base, task, priority_band=None, clock=perf_counter, cancel_check=None, on_expand=None, hooks=None,
                 resources=None, check_every=rs.CHECK_EVERY, counterfactual=None, catalog=None):
        # `counterfactual(env, identity)` replaces `gt.counterfactual_env` when the analysis uses another (proven-equivalent) action catalogue; `catalog` names it
        # and becomes part of the checkpoint identity, so a checkpoint is never resumed under a different catalogue.
        if base.get('status') != 'complete_reachable' or base.get('routes_complete') is not True or not base.get('routes'):
            raise ValueError('choke-point analysis needs a COMPLETE route enumeration of a reachable task')
        self.env, self.directory, self.base, self.task = env, Path(directory), base, task
        self.priority_band, self.clock, self.cancel_check, self.on_expand = priority_band, clock, cancel_check, on_expand
        self.hooks, self.resources, self.check_every = hooks or {}, resources or {}, check_every
        self.rows = gt._candidate_rows(base['routes'], env.target_node)
        self.todo = [i for i, row in enumerate(self.rows) if row['coverage'] >= gt.HIGH_IMPACT_COVERAGE]
        self.identity = {'graph_fingerprint': gt.graph_fingerprint(env.G), 'catalog_fingerprint': gt.catalog_fingerprint(env.actions_dict),
                         'parser_version': task.get('parser_version'), 'action_model_version': task.get('action_model_version'),
                         'dataset_id': task.get('dataset_id'), 'entry': env.entry_node, 'target': env.target_node, 'goal_mode': env.goal_mode,
                         'horizon': env.max_steps, 'base_routes_sha256': _digest(base['routes']),
                         'candidates_sha256': _digest([self.rows[i]['identity']['key'] for i in self.todo])}
        self.counterfactual = counterfactual or gt.counterfactual_env
        if catalog is not None:
            self.identity['catalog'] = catalog
        self.directory.mkdir(parents=True, exist_ok=True)
        for stale in self.directory.glob('*.tmp'):
            stale.unlink(missing_ok=True)
        self.results, self.engine, self.engine_index = {}, None, None
        self.resumed = (self.directory / 'head.json').is_file()
        if self.resumed:
            self._load()
        else:
            self.head = self._head(0, [], 0, 0.0, 'not_started', False)

    # ------------------------------------------------------------------ persistence
    def _head(self, number, committed, states, elapsed, status, terminal):
        return {'schema': rs.SCHEMA, 'engine_version': ENGINE_VERSION, **self.identity, 'task_fingerprint': _digest(self.identity),
                'priority_band': self.priority_band, 'slice': number, 'committed_slices': committed, 'cumulative_states': states,
                'cumulative_elapsed_seconds': elapsed, 'status': status, 'terminal': terminal, 'candidates_total': len(self.todo),
                'candidates_done': len(self.results), 'results': dict(self.results)}

    def _load(self):
        head, _ = rs.read_sealed(self.directory / 'head.json')
        if head.get('engine_version') != ENGINE_VERSION or head.get('schema') != rs.SCHEMA:
            raise rs.SearchError('checkpoint_upgrade_required', f"checkpoint dùng engine {head.get('engine_version')}; cần nâng cấp, không resume âm thầm")
        differing = [f for f in (*rs.IDENTITY_FIELDS, 'base_routes_sha256', 'candidates_sha256', 'catalog') if head.get(f) != self.identity.get(f)]
        if differing:
            raise rs.SearchError('fingerprint_mismatch', 'checkpoint không khớp dữ liệu hiện tại (' + ', '.join(differing) + ')', differing)
        self.head, self.results = head, {int(k): v for k, v in head['results'].items()}

    def _save(self, number, states, elapsed, status, terminal):
        head = self._head(number, self.head['committed_slices'] + [number], states, elapsed, status, terminal)
        head['results'] = {str(k): v for k, v in sorted(self.results.items())}
        if self.hooks.get('before_head_replace'):
            self.hooks['before_head_replace']()
        rs.write_sealed(self.directory / 'head.json', head, after_replace=self.hooks.get('after_head_replace'))
        self.head = head

    # ------------------------------------------------------------------ the candidate being worked on
    def _pending(self):
        return [i for i in self.todo if i not in self.results]

    def _engine_for(self, i):
        if self.engine_index == i:
            return self.engine
        identity = self.rows[i]['identity']
        try:
            clone = self.counterfactual(self.env, identity)
        except ValueError as error:
            self.results[i] = {'status': 'removal_not_applicable', 'detail': str(error)}
            return None
        self.engine = rr.ResumableRoutes(clone, self.directory / 'cf' / _digest(identity['key'])[:16], task=self.task, priority_band=self.priority_band,
                                         clock=self.clock, cancel_check=self.cancel_check, on_expand=self.on_expand, hooks=None,
                                         resources=self.resources, check_every=self.check_every)
        self.engine_index = i
        return self.engine

    def _cumulative(self):
        return sum(r.get('states', 0) for r in self.results.values()) + (self.engine.head['cumulative_states'] if self.engine is not None
                                                                        and self.engine_index not in self.results else 0)

    def _label(self):
        total, candidates = len(self.base['routes']), []
        for i, row in enumerate(self.rows):
            row = dict(row)
            row['label'], row['counterfactual'] = 'not_choke_point', None
            if i in self.results:
                after = self.results[i]
                if after['status'] == 'removal_not_applicable':
                    continue                                    # the locked labeller drops such a row; so do we
                reduction = 1 - after['paths_after_removal'] / total if after['paths_after_removal'] is not None else None
                row['counterfactual'] = {'status': after['status'], 'paths_after_removal': after['paths_after_removal'], 'success_path_reduction': reduction}
                if after['status'] not in ('complete_reachable', 'complete_unreachable'):
                    row['label'] = 'inconclusive'
                elif after['status'] == 'complete_unreachable' and row['coverage'] == 1.0:
                    row['label'] = 'hard_internal_choke_point' if row['scope'] == gt.INTERNAL else 'hard_terminal_transition'
                elif reduction >= gt.HIGH_IMPACT_REDUCTION:
                    row['label'] = 'high_impact_dependency'
            candidates.append(row)
        return {'candidates': candidates, 'ground_truth_status': 'complete', 'successful_path_count': total}

    # ------------------------------------------------------------------ one slice
    def _summary(self, status, **extra):
        done = self.head['terminal']
        base = {'status': status, 'slice': self.head['slice'], 'terminal': done, 'resumable': not done, 'choke_complete': done,
                'candidates_total': len(self.todo), 'candidates_done': len(self.results), 'cumulative_states': self.head['cumulative_states'],
                'current_candidate': (self._pending() or [None])[0], 'states_in_slice': 0, 'label': None, 'choke_point_count': None,
                'hard_choke_point_count': None, 'claims': {'choke_points': None, 'hard_choke_points': None}}
        if done:
            label = self._label()
            counts = summarize_candidates(label['candidates'], self.env.entry_node)
            base.update(label=label, choke_point_count=counts['candidate_count'], hard_choke_point_count=counts['hard_choke_point_count'],
                        not_choke_point_count=counts['not_choke_point_count'], inconclusive_choke_point_count=counts['inconclusive_choke_point_count'],
                        claims={'choke_points': counts['candidate_count'], 'hard_choke_points': counts['hard_choke_point_count']})
        base.update(extra)
        return base

    def run_slice(self, max_states, max_seconds):
        if self.head['terminal']:
            return self._summary(self.head['status'])
        started = self.clock()
        while True:
            pending = self._pending()
            if not pending:
                break
            engine = self._engine_for(pending[0])
            if engine is None:
                continue
            out = engine.run_slice(max_states, max_seconds)
            if out['status'] == 'resource_error':
                return self._summary('resource_error', code=out['code'], action=out.get('action'), resumable=True, terminal=False)
            if out['status'] == 'cancelled_by_user':
                return self._summary('cancelled_by_user', resumable=True)
            if out['status'] == 'paused_for_next_slice':
                self._save(self.head['slice'] + 1, self._cumulative(), self.head['cumulative_elapsed_seconds'] + self.clock() - started,
                           'paused_for_next_slice', False)
                return self._summary('paused_for_next_slice', states_in_slice=out['states_in_slice'], slice_stop=out['slice_stop'])
            paths = out.get('routes')
            self.results[pending[0]] = {'status': out['status'], 'paths_after_removal': None if paths is None else len(paths),
                                        'states': engine.head['cumulative_states']}
            self.engine, self.engine_index = None, None
            if len(self._pending()) > 0:
                self._save(self.head['slice'] + 1, self._cumulative(), self.head['cumulative_elapsed_seconds'] + self.clock() - started,
                           'paused_for_next_slice', False)
                return self._summary('paused_for_next_slice', states_in_slice=out['states_in_slice'], slice_stop='candidate_finished')
        self._save(self.head['slice'] + 1, self._cumulative(), self.head['cumulative_elapsed_seconds'] + self.clock() - started, 'complete', True)
        return self._summary('complete')

    def run(self, max_states, max_seconds, max_slices=None):
        taken, outcome = 0, self._summary(self.head['status'])
        while not self.head['terminal'] and (max_slices is None or taken < max_slices):
            outcome = self.run_slice(max_states, max_seconds)
            taken += 1
            if outcome['status'] != 'paused_for_next_slice':
                return outcome
        return outcome
