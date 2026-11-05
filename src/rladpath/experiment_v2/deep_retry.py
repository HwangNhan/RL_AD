"""Deep retry ladder: re-run only the candidates whose verdict more exact work could still change.

The standard profile never builds this runner. The deep profile hands the selector one instance; the selector calls it
once with the pending rows in queue order and gets replacement survey rows back. Everything the runner does is
bounded by an absolute deadline, can be cancelled between candidates, and is written into `report` (rounds, explicit
limits per round, per-candidate before/after) so the receipt shows exactly what was and was not tried.

A candidate that stays unfinished after the ladder stays unknown: it is never turned into "unreachable", "no
adaptive opportunity" or "0 choke points" by running out of retries.
"""
from __future__ import annotations

from time import perf_counter

from rladpath.experiment_v2 import analysis_profiles
from rladpath.experiment_v2 import auto_task_selection as selection
from rladpath.experiment_v2 import candidate_classes as classes

# Result fields a fresh survey writes. They are dropped from the candidate before a retry so nothing computed under
# the old limits (including private `_enumeration`, `_audit`, `_timing`) can leak into the new row.
RESULT_KEYS = frozenset({
    'search_status', 'ground_truth_status', 'search_complete', 'reachable', 'route_count', 'choke_point_count',
    'hard_choke_point_count', 'has_hard_choke_point', 'choke_points_labelled', 'shared_branching_states',
    'adaptive_gate_pass', 'adaptive_gate_complete', 'adaptive_gate_reasons', 'budget_exhausted_stage'})
# What an answer that says nothing about a field means: unknown, never a negative.
UNKNOWN = {'ground_truth_status': 'inconclusive', 'search_complete': False, 'reachable': None, 'route_count': 0,
           'choke_point_count': None, 'hard_choke_point_count': None, 'has_hard_choke_point': False,
           'shared_branching_states': 0, 'adaptive_gate_pass': None, 'adaptive_gate_reasons': []}


def retryable(row, actions=None):
    """True when more exact work could change the verdict: a search cut off by a budget, a gate that did not finish,
    or adaptive potential. A failed replay is a different problem that a larger budget cannot fix."""
    status = str(row.get('search_status') or '')
    if status == 'replay_failed':
        return False
    budget_limited = not row.get('search_complete') and status.startswith('inconclusive_')
    gate_cut = bool(row.get('search_complete')) and row.get('reachable') is True and row.get('adaptive_gate_complete') is False
    return budget_limited or gate_cut or classes.classify(row, actions) == 'adaptive_potential'


def _base(row):
    return {k: v for k, v in row.items() if not k.startswith('_') and k not in RESULT_KEYS}


def base_signature(row):
    """What a retry started from. A committed attempt is reused only when it started from this same state."""
    return [row.get('search_status'), bool(row.get('search_complete')), row.get('adaptive_gate_complete'),
            row.get('adaptive_gate_pass')]


def _verified_adaptive(row):
    return bool(row.get('search_complete')) and row.get('reachable') is True and row.get('adaptive_gate_pass') is True


class DeepRetryRunner:
    def __init__(self, graph, actions, profile, *, gate, budgets, deadline, clock=perf_counter, cancel_check=None,
                 on_progress=None, survey_fn=None, store=None, resume_info=None):
        self.graph, self.actions, self.profile = graph, actions, profile
        self.gate, self.budgets, self.deadline, self.clock = gate, budgets, deadline, clock
        self.cancel_check, self.on_progress = cancel_check, on_progress
        self.survey = survey_fn or selection.survey
        self.store = store
        info = resume_info or (store.info if store is not None else None)
        self.report = {'profile': profile['depth'], 'ladder': [dict(r) for r in profile['ladder']], 'rounds': [],
                       'stop_reason': None, 'completed_ladder': False, 'cancelled': False,
                       'resumed': bool(info and info['mode'] == 'resumed'), 'resume': info, 'reused_attempts': 0}

    def _refresh(self):
        """Clocks and checkpoint stamp, read from the persisted run so a resume shows true elapsed/remaining."""
        if self.store is not None:
            self.report.update(checkpoint_at=self.store.saved_at, started_at=self.store.state['started_at'],
                               deadline_at=self.store.state['deadline_at'], elapsed_seconds=self.store.elapsed(),
                               remaining_seconds=self.store.remaining('workflow'))

    def _emit(self):
        self._refresh()
        if self.on_progress is not None:
            self.on_progress(self.report)

    def _stop(self, reason, *, completed=False):
        self.report['stop_reason'] = reason
        self.report['completed_ladder'] = completed
        self.report['cancelled'] = reason == 'cancelled'
        if self.store is not None:
            self.store.finish(reason)
        self._emit()

    def _record(self, record, old, new, digest, done, seconds, reused=False):
        record['candidates_attempted'] += 1
        record['resolved'] += int(done)
        record['still_inconclusive'] = record['candidates_attempted'] - record['resolved']
        record['candidates'].append({
            'digest': digest, 'entry': old.get('entry'), 'target': old.get('target'),
            'status_before': old.get('search_status'), 'status_after': new.get('search_status'),
            'gate_before': classes.classify(old, self.actions), 'class_after': classes.classify(new, self.actions),
            'seconds': seconds, 'resolved': done, 'reused_from_checkpoint': reused})

    def __call__(self, pending):
        rows = [dict(row) for row in pending]
        if not self.profile.get('deep_retry'):
            self._stop('not_retry_capable')
            return rows
        for spec in self.profile['ladder'][1:]:
            todo = [q['digest'] for q in classes.retry_queue(rows, self.actions)
                    if retryable(next(r for r in rows if r['digest'] == q['digest']), self.actions)]
            if not todo:
                self._stop('all_resolved', completed=True)
                return rows
            record = {'round': spec['round'], 'limits': analysis_profiles.limits_of(spec), 'candidates': [],
                      'candidates_attempted': 0, 'resolved': 0, 'still_inconclusive': 0, 'seconds': 0.0}
            self.report['rounds'].append(record)
            began = self.clock()
            for digest in todo:
                if self.cancel_check is not None and self.cancel_check():
                    record['seconds'] = round(self.clock() - began, 3)
                    self._stop('cancelled')
                    return rows
                index = next(i for i, r in enumerate(rows) if r['digest'] == digest)
                old = rows[index]
                signature = base_signature(old)
                cached = None if self.store is None else self.store.attempt(
                    digest, spec['round'], old.get('entry'), old.get('target'), old.get('goal_mode'),
                    old.get('horizon'), signature)
                if cached is not None:  # committed before the process died: not run again
                    new = {**UNKNOWN, **cached['row']}
                    rows[index] = new
                    done = not retryable(new, self.actions)
                    self.report['reused_attempts'] += 1
                    self._record(record, old, new, digest, done, cached.get('seconds', 0.0), reused=True)
                    self._emit()
                    if _verified_adaptive(new):
                        self._stop('adaptive_verified')
                        return rows
                    continue
                remaining = self.deadline - self.clock()
                if remaining <= 0:
                    record['seconds'] = round(self.clock() - began, 3)
                    self._stop('deadline')
                    return rows
                if self.store is not None:
                    self.store.mark_in_flight(digest, spec['round'])
                # Enumeration and the gate's DP may each use up to the round's seconds; no candidate gets more than
                # that, so one stubborn pair cannot eat the budget the other candidates are waiting for.
                share = min(remaining, 2.0 * float(spec['max_seconds']))
                t0 = self.clock()
                new = {**UNKNOWN, **self.survey(self.graph, self.actions, _base(old), budgets=self.budgets,
                                                gate=self.gate, remaining_seconds=share,
                                                limits=analysis_profiles.limits_of(spec))}
                rows[index] = new
                done = not retryable(new, self.actions)
                seconds = round(self.clock() - t0, 3)
                if self.store is not None:  # the attempt counts as complete only once this write has replaced the file
                    self.store.commit_attempt({
                        'digest': digest, 'round': spec['round'], 'entry': old.get('entry'), 'target': old.get('target'),
                        'goal_mode': old.get('goal_mode'), 'horizon': old.get('horizon'),
                        'base_signature': signature, 'row': new, 'seconds': seconds})
                self._record(record, old, new, digest, done, seconds)
                record['seconds'] = round(self.clock() - began, 3)
                self._emit()
                if _verified_adaptive(new):
                    self._stop('adaptive_verified')
                    return rows
        self._stop('ladder_exhausted', completed=True)
        return rows
