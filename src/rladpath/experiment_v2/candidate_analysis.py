"""The full analysis of ONE candidate pair, as four resumable subtasks run in order, one slice at a time.

    reachability  (resumable_search)   -> exact yes/no for the pair; `no` ends the analysis (nothing else is defined for an unreachable pair)
    routes        (resumable_routes)   -> every minimal route CLASS (`representative_routes_v1`), enumerated to completion (a count is only a total when
                                          this is complete). The number of raw orderings is not computed: `raw_route_count` stays `None`
    choke points  (resumable_choke)    -> counterfactual labels for the candidates the contract requires
    adaptive gate (resumable_gate)     -> the locked audit's verdict, only when the caller supplied the gate's inputs

Completion is kept apart on purpose: `reachability_complete`, `routes_complete`, `adaptive_gate_complete`, `choke_complete` and
`candidate_analysis_complete`. A pair whose path is proven but whose routes, gate or choke analysis is still running has `reachable=True` and everything
else `None`; it stays in the analysis queue and is NOT called complete. Nothing a slice limit does is ever read as a negative: counts and verdicts are `None`
until the subtask that owns them has completed.
Every subtask keeps its own checkpoint under `<directory>/<subtask>/`; the stage a restarted analysis is in is derived from those checkpoints. No learned
quantity of any kind is read.
"""
from __future__ import annotations

from pathlib import Path

from rladpath.env.attack_path_env import AttackPathEnv
from rladpath.experiment_v2 import auto_task_selection as sel
from rladpath.evaluation import choke_point_ground_truth as gt
from rladpath.experiment_v2 import resumable_choke as rc
from rladpath.experiment_v2 import resumable_gate as rg
from rladpath.experiment_v2 import resumable_routes as rr
from rladpath.experiment_v2 import resumable_search as rs

STAGES = ('reachability', 'routes', 'choke_points', 'adaptive_gate')


class CandidateAnalysis:
    def __init__(self, graph, actions, pair, directory, *, task, priority_band=None, gate_context=None, cancel_check=None, on_expand=None, hooks=None,
                 resources=None, clock=None, counterfactual=None, catalog=None):
        self.graph, self.actions, self.pair, self.directory = graph, actions, pair, Path(directory)
        self.task, self.band, self.gate_context = task, priority_band, gate_context
        self.choke_kw = {'counterfactual': counterfactual, 'catalog': catalog}
        self.kw = {'cancel_check': cancel_check, 'on_expand': on_expand, 'hooks': hooks, 'resources': resources}
        if clock is not None:
            self.kw['clock'] = clock
        self.env = AttackPathEnv(graph, actions, pair['entry'], pair['target'], pair['horizon'], pair['goal_mode'], action_model_version='a3-capabilities-v2')
        self.reach = rs.ResumableSearch(self.env, self.directory / 'reachability', task=task, priority_band=priority_band,
                                        **{k: v for k, v in self.kw.items() if k != 'hooks' or v})
        self.routes = self.gate = self.choke = None
        self._reopen()
        self.resumed = self.reach.resumed

    # ------------------------------------------------------------------ the subtasks that already have a checkpoint are reopened
    def _make_routes(self):
        if self.routes is None:
            witness = self.reach.head.get('witness') or {}
            actions = witness.get('actions')
            shortest_depth = len(actions) if isinstance(actions, list) and actions else None
            self.routes = rr.ResumableRoutes(self.env, self.directory / 'routes', task=self.task, priority_band=self.band,
                                             shortest_depth=shortest_depth, **self.kw)
        return self.routes

    def _make_gate(self):
        if self.gate is None and self.gate_context:
            ctx = self.gate_context
            gate_task = {'entry': self.pair['entry'], 'target': self.pair['target'], 'horizon': self.pair['horizon'], 'goal_mode': self.pair['goal_mode'],
                         'task_id': 'candidate_analysis'}
            self.gate = rg.ResumableGate(ctx['cfg'], ctx['table'], ctx['p_max'], self.graph, self.actions, gate_task, ctx.get('dataset_id'),
                                         self.directory / 'adaptive_gate', parser_version=self.task.get('parser_version'), routes=self._routes_result(), **self.kw)
        return self.gate

    def _make_choke(self):
        if self.choke is None:
            self.choke = rc.ResumableChoke(self.env, self.directory / 'choke_points', base=self._routes_result(), task=self.task, priority_band=self.band,
                                           **self.kw, **self.choke_kw)
        return self.choke

    def _reopen(self):
        if (self.directory / 'routes' / 'head.json').is_file():
            self._make_routes()

    def _routes_result(self):
        return self.routes._summary(self.routes.head['status']) if self.routes is not None and self.routes.head['terminal'] else None

    # ------------------------------------------------------------------ state
    def stage(self):
        if not self.reach.head['terminal']:
            return 'reachability'
        if self.reach.head['status'] == 'complete_unreachable':
            return 'done'
        if self.routes is None or not self.routes.head['terminal']:
            return 'routes'
        if self.choke is None or not self.choke.head['terminal']:
            return 'choke_points'
        if self.gate_context and (self.gate is None or self.gate.result is None):
            return 'adaptive_gate'
        return 'done'

    def _cumulative(self):
        total = self.reach.head['cumulative_states']
        if self.routes is not None:
            total += self.routes.head['cumulative_states']
        if self.gate is not None:
            total += self.gate.dp.head['cumulative_states'] + (self.gate.routes_engine.head['cumulative_states'] if self.gate.routes_engine else 0)
        if self.choke is not None:
            total += self.choke.head['cumulative_states']
        return total

    def _slices(self):
        total = self.reach.head['slice'] + (self.routes.head['slice'] if self.routes is not None else 0)
        total += (self.gate.dp.head['slice'] if self.gate is not None else 0) + (self.choke.head['slice'] if self.choke is not None else 0)
        return total

    def summary(self, status=None, **extra):
        reach_done = self.reach.head['terminal']
        reachable = None if not reach_done else self.reach.head['status'] == 'complete_reachable'
        routes_done = bool(self.routes is not None and self.routes.head['terminal']) or (reach_done and reachable is False)
        routes = self._routes_result() if reachable else None
        verdict = self.gate.result if self.gate is not None and self.gate.result is not None else None
        choke_done = bool(self.choke is not None and self.choke.head['terminal'])
        choke = self.choke._summary('complete') if choke_done else None
        gate_requested = bool(self.gate_context) and reachable is True
        analysis_done = reach_done and (reachable is False or (routes_done and (verdict is not None or not gate_requested) and choke_done))
        stage = self.stage()
        rc = routes or {}
        contract = {'reachability': ('exact' if reach_done else None),
                    'routes': ('not_applicable' if reachable is False else rc.get('route_coverage') if routes_done else None),
                    'adaptive_gate': ('exact' if verdict is not None else None) if gate_requested else 'not_requested',
                    'choke_points': ('exact' if choke_done else None) if reachable else ('not_applicable' if reachable is False else None),
                    'raw_route_enumeration': 'complete' if rc.get('raw_route_enumeration_complete') else 'not_performed' if routes_done else None}
        out = {
            'status': status or ('complete_unreachable' if reachable is False and analysis_done else 'complete_reachable' if analysis_done else 'paused_for_next_slice'),
            'stage': stage, 'slice': self._slices(), 'cumulative_states': self._cumulative(), 'frontier_size': self.reach.head['frontier_size'],
            'reachability_complete': reach_done, 'reachable': reachable, 'routes_complete': routes_done if reachable is not False else True,
            'route_count': (routes or {}).get('route_count') if reachable else (0 if reachable is False else None),
            'adaptive_gate_complete': (verdict is not None) if gate_requested else None, 'adaptive_gate_pass': None if verdict is None else verdict['pass'],
            'adaptive_gate_reasons': [] if verdict is None else list(verdict['reasons']),
            'choke_complete': choke_done if reachable else None,
            'choke_point_count': None if choke is None else choke['choke_point_count'],
            'hard_choke_point_count': None if choke is None else choke['hard_choke_point_count'],
            'shared_branching_states': sel._shared_branching_states({'paths': routes['routes']}) if routes and routes.get('routes') else None,
            'representative_route_count': rc.get('representative_route_count') if reachable else (0 if reachable is False else None),
            'raw_route_count': rc.get('raw_route_count'), 'raw_route_enumeration_complete': bool(rc.get('raw_route_enumeration_complete')),
            'equivalence_contract_version': rc.get('equivalence_contract_version'),
            'route_coverage': 'not_applicable' if reachable is False else (rc.get('route_coverage') or 'partial'), 'completion_contract': contract,
            'candidate_analysis_complete': bool(analysis_done), 'terminal': bool(analysis_done), 'resumable': not analysis_done,
            'claims': {'path_proven': reachable if reach_done else None, 'adaptive_gate_pass': None if verdict is None else verdict['pass'],
                       'choke_points': None if choke is None else choke['choke_point_count']},
            'route': self.reach.head['witness'], 'states_in_slice': 0, 'slice_stop': None}
        if self.choke is not None:
            out['choke_candidates_done'], out['choke_candidates_total'] = self.choke.head['candidates_done'], self.choke.head['candidates_total']
        if choke is not None:
            out['choke_label'] = choke['label']
        if verdict is not None:
            out['adaptive_gate_audit'] = verdict.get('audit')
        out.update(extra)
        return out

    # ------------------------------------------------------------------ one slice of the current subtask
    def run_slice(self, max_states, max_seconds):
        stage = self.stage()
        if stage == 'done':
            return self.summary()
        if stage == 'reachability':
            out = self.reach.run_slice(max_states, max_seconds)
        elif stage == 'routes':
            out = self._make_routes().run_slice(max_states, max_seconds)
            if out['status'] == 'replay_failed':
                return self.summary('replay_failed', subtask='routes', claims={'path_proven': None, 'adaptive_gate_pass': None, 'choke_points': None})
        elif stage == 'adaptive_gate':
            gate = self._make_gate()
            out = gate.run_slice(max_states, max_seconds)
            out.setdefault('states_in_slice', 0)
        elif stage == 'choke_points':
            out = self._make_choke().run_slice(max_states, max_seconds)
        if out['status'] in ('resource_error', 'cancelled_by_user'):
            return self.summary(out['status'], code=out.get('code'), action=out.get('action'), last_valid_checkpoint=out.get('last_valid_checkpoint'),
                                subtask=stage, states_in_slice=out.get('states_in_slice', 0), resumable=True, terminal=False)
        return self.summary(subtask=stage, states_in_slice=out.get('states_in_slice', 0), slice_stop=out.get('slice_stop'))
