"""The exhaustive Auto survey: every pair of the candidate universe is examined, best first, none dropped.

* The whole universe is prescreened structurally (graph only, bounded, no training) and ordered into priority waves.
* Round 1 of the retry ladder visits every pair in that order; each later round revisits only the pairs whose exact search was cut
  off. A complete answer is final for that pair; a cut-off answer is never read as unreachable, false or zero.
* Every attempt is finite (its own state and time budget). The run has no absolute workflow deadline: a supervisor watches the
  attempt that is running (heartbeat), the user can cancel, and an optional session limit stops at a checkpoint.
* Durability: committed attempts live in sealed journal segments (atomic temp -> fsync -> replace). A resume replays the journal and
  runs only what was never committed. A changed queue order, a corrupt segment or a foreign checkpoint fails closed.

The best result is `best_so_far` until the queue is complete. Nothing here reads a learned quantity.
"""
from __future__ import annotations

import os
import time
from collections import Counter, OrderedDict, defaultdict
from pathlib import Path

from rladpath.evaluation.adsynth_discovery import lower_bound_action_distances, stable_digest
from rladpath.experiment_v2 import analysis_profiles
from rladpath.experiment_v2 import auto_task_selection as sel
from rladpath.experiment_v2 import candidate_classes as classes
from rladpath.env.attack_path_env import AttackPathEnv
from rladpath.experiment_v2 import candidate_universe as cu
from rladpath.experiment_v2 import resumable_search as rs
from rladpath.experiment_v2 import shared_search as sh
from rladpath.experiment_v2 import retry_checkpoint as ck

FEATURE_KEYS = ('prescreen_status', 'bounded_path_count', 'shared_branching_actions', 'shortest_path_length', 'dependency_slice_size',
                'topology_score', 'lower_bound_distance')
# What an attempt keeps of a survey row. The enumeration/audit objects are private and never persisted.
ROW_KEYS = ('search_status', 'ground_truth_status', 'search_complete', 'reachable', 'route_count', 'choke_point_count',
            'hard_choke_point_count', 'has_hard_choke_point', 'shared_branching_states', 'adaptive_gate_pass', 'adaptive_gate_complete',
            'adaptive_gate_reasons', 'choke_points_labelled', 'budget_exhausted_stage',
            # continuous mode: where the candidate's resumable search stands
            'slice', 'states_in_slice', 'cumulative_states', 'frontier_size', 'classification_unfinished', 'search_engine',
            # full analysis of a candidate, kept apart on purpose: a proven path is not an analysed candidate
            'reachability_complete', 'routes_complete', 'choke_complete', 'candidate_analysis_complete', 'analysis_stage', 'proof_reason',
            # what the route result is: classes, never a raw count unless every ordering was really enumerated (GD10.1)
            'representative_route_count', 'raw_route_count', 'raw_route_enumeration_complete', 'equivalence_contract_version', 'route_coverage',
            'completion_contract')
SHORT_ID = 24           # hex characters of a candidate digest used as its directory name: 96 bits, and short enough for any run location
MAX_ENGINES_IN_MEMORY = 4  # restored searches kept between passes; the rest are reopened from their checkpoint
NEVER = 10 ** 9            # continuous mode: no round number is a ceiling
TERMINAL = ('complete_reachable', 'complete_unreachable', 'ladder_exhausted')
SCORE = {'not_evaluated': 0.0, 'inconclusive': 0.5, 'complete_reachable': 1.0, 'complete_unreachable': 1.0, 'ladder_exhausted': 1.0}
PRESCREEN_CHUNK = 25
PRESCREEN_CHUNK_BUDGET_SECONDS = 120.0
BEAT_ALLOWANCE_SECONDS = 120.0  # how long a beat that announces no attempt promises the worker will stay silent at most
START_BUDGET_SECONDS = 600.0  # building the lower-bound tables before the first prescreen chunk
PARK_AFTER_SLICES = 24     # a candidate that has used this many slices in the current epoch is parked, so it cannot hold the queue
PARK_GROWTH = 4            # every later epoch multiplies the quantum, so a parked candidate always comes back with more room
SCHEDULER_FILE = 'scheduler.json'
COMPLETION_BURST_SLICES = 3  # steady state: keep the general queue moving
FIRST_COMPLETION_BURST_SLICES = 96  # bounded bootstrap (~13 min at 8 s/slice), then it must yield to the universe queue
MAX_BOOTSTRAP_TOTAL_SLICES = 128    # across resumes/epochs; a hard candidate cannot monopolise bootstrap forever
COMPLETION_STAGES = frozenset(('adaptive_gate', 'choke_points'))


def quantum(base, epoch):
    return None if base is None else int(base) * PARK_GROWTH ** int(epoch)


class QueueOrderMismatch(Exception):
    """The structural prescreen no longer reproduces the queue that the checkpoint recorded."""


def default_prescreen(graph, actions, budgets, pairs):
    """The production prescreen: lower-bound distance plus the bounded forward search of `auto_task_selection.prescreen`."""
    targets = defaultdict(set)
    for pair in pairs:
        targets[pair['goal_mode']].add(pair['target'])
    distances = {mode: lower_bound_action_distances(graph, actions, sorted(nodes), horizon=int(budgets['max_distance']), goal_mode=mode)
                 for mode, nodes in sorted(targets.items())}
    slices = {}

    def run(candidate):
        reach = distances.get(candidate['goal_mode'], {}).get(candidate['target'], {})
        screened = sel.prescreen(graph, actions, {**candidate, 'lower_bound_distance': reach.get(candidate['entry'])},
                                 budgets=budgets, slice_cache=slices)
        return {key: screened.get(key) for key in FEATURE_KEYS}
    return run


def compact(row):
    return {key: row.get(key) for key in ROW_KEYS if key in row}


def outcome_of(row, gate_present, continuous=False):
    """complete_reachable | complete_unreachable | inconclusive. An unfinished gate on a reachable pair is inconclusive, except in
    continuous mode where reachability is already proven by the search itself and only the classification (gate) stays unknown."""
    if row.get('search_complete') and row.get('reachable') is False:
        return 'complete_unreachable'
    if row.get('search_complete') and row.get('reachable') is True:
        if row.get('candidate_analysis_complete') is False:
            return 'inconclusive'            # path proven; routes / gate / choke points still running
        if gate_present and not continuous and row.get('adaptive_gate_pass') is None:
            return 'inconclusive'
        return 'complete_reachable'
    return 'inconclusive'


def conclusion_of(row):
    if row.get('reachable') is False:
        return 'unreachable'
    gate = row.get('adaptive_gate_pass')
    return 'reachable_adaptive' if gate is True else 'reachable_not_adaptive' if gate is False else 'reachable'


class _View:
    """Incrementally maintained counters over a set of attempts, so a 100k-pair queue never costs O(N) per attempt."""

    def __init__(self, pairs, max_round, gate_present, continuous=False):
        self.pairs, self.max_round, self.gate_present, self.continuous = pairs, max_round, gate_present, continuous
        self.unfinished = self.slices = self.states = self.shared_proofs = 0
        self.proven = self.analysed = 0
        self.sub = Counter()
        self.state = {digest: 'not_evaluated' for digest in pairs}
        self.last = {}
        self.count = Counter(not_evaluated=len(pairs))
        self.adaptive = Counter()
        self.attempts = self.retry = 0
        self.by_round = defaultdict(Counter)
        self.score = 0.0
        self.best = None
        self.park_threshold, self.parked = None, set()

    def _park(self, digest):
        record = self.last.get(digest)
        parked = (self.park_threshold is not None and record is not None and self.state[digest] == 'inconclusive'
                  and int(record['row'].get('slice') or 0) >= self.park_threshold)
        (self.parked.add if parked else self.parked.discard)(digest)

    def set_threshold(self, threshold):
        self.park_threshold, self.parked = threshold, set()
        for digest in self.last:
            self._park(digest)

    def apply(self, record):
        digest, row = record['digest'], record['row']
        if digest not in self.state:
            raise ck.CheckpointError('schema', f'journal attempt for a pair outside the universe: {digest}')
        old = self.state[digest]
        before = self.last[digest]['row'] if digest in self.last else {}
        self.proven += _proven(row) - _proven(before)
        self.analysed += bool(row.get('candidate_analysis_complete')) - bool(before.get('candidate_analysis_complete'))
        for flag in SUBTASK_FLAGS:
            self.sub[flag] += bool(row.get(flag)) - bool(before.get(flag))
        outcome = outcome_of(row, self.gate_present, self.continuous)
        new = outcome if outcome != 'inconclusive' else ('ladder_exhausted' if record['round'] >= self.max_round else 'inconclusive')
        self.count[old] -= 1
        self.count[new] += 1
        self.score += SCORE[new] - SCORE[old]
        if old == 'complete_reachable':
            self.adaptive[row_tag(self.last[digest]['row'])] -= 1
            self.unfinished -= 1 if self.last[digest]['row'].get('classification_unfinished') else 0
        if new == 'complete_reachable':
            self.adaptive[row_tag(row)] += 1
            self.unfinished += 1 if row.get('classification_unfinished') else 0
        self.slices += 1 if row.get('slice') else 0
        self.shared_proofs += bool(row.get('proof_reason')) - bool(before.get('proof_reason'))
        self.states += int(row.get('states_in_slice') or 0)
        self.state[digest], self.last[digest] = new, record
        self._park(digest)
        self.attempts += 1
        self.retry += 1 if record['round'] > 1 else 0
        self.by_round[record['round']]['attempts'] += 1
        self.by_round[record['round']][outcome] += 1
        if new == 'complete_reachable':
            full = {**self.pairs[digest], **row}
            rankable = {**full, 'route_count': full.get('route_count') or 0, 'shared_branching_states': full.get('shared_branching_states') or 0,
                        'has_hard_choke_point': bool(full.get('hard_choke_point_count') or full.get('has_hard_choke_point'))}
            key = (tuple(-x for x in sel._rank(rankable)), digest)
            if self.best is None or key < self.best[0]:
                self.best = (key, full)

    @property
    def fraction(self):
        return round(min(1.0, self.score / max(1, len(self.pairs))), 6)


SUBTASK_FLAGS = ('reachability_complete', 'routes_complete', 'choke_complete', 'adaptive_gate_complete')


def _proven(row):
    return int(bool(row.get('reachability_complete')) and row.get('reachable') is True)


def hashlib_digest(text):
    import hashlib
    return hashlib.sha256(text.encode('utf-8')).hexdigest()[:16]


def row_tag(row):
    return 'verified' if row.get('adaptive_gate_pass') is True else 'not_eligible' if row.get('adaptive_gate_pass') is False else 'plain'


def _coverage(view, features, *, status, running=0, reused=0, current_round=None):
    n, c = len(view.pairs), view.count
    visited = n - c['not_evaluated']
    pending = c['not_evaluated'] + c['inconclusive']
    unconcluded = c['inconclusive'] + c['ladder_exhausted'] + view.unfinished
    fully = pending == 0 and c['not_evaluated'] == 0 and running == 0
    if status == 'complete':
        state = 'complete' if unconcluded == 0 else 'complete_with_unconcluded'
    else:
        state = status if status in ('cancelled', 'paused', 'resource_error') else 'running'
    return {'universe_pairs': n, 'prescreened': len(features), 'exact_checked': visited,
            'complete_reachable': c['complete_reachable'], 'complete_unreachable': c['complete_unreachable'],
            'inconclusive': c['inconclusive'], 'ladder_exhausted': c['ladder_exhausted'], 'not_evaluated': c['not_evaluated'],
            'pending': pending, 'running': running, 'adaptive_verified': view.adaptive['verified'],
            'adaptive_not_eligible': view.adaptive['not_eligible'], 'attempts_committed': view.attempts,
            'retry_attempts': view.retry, 'reused_attempts': reused, 'current_round': current_round,
            'fully_surveyed': bool(fully and status == 'complete'), 'survey_state': state,
            'classification_unfinished': view.unfinished, 'slices_committed': view.slices, 'cumulative_states': view.states,
            'paused': c['inconclusive'] if view.continuous else 0, 'continuous': view.continuous, 'parked_heavy': len(view.parked),
            'path_proven': view.proven, 'analysis_complete': view.analysed, 'shared_proofs': view.shared_proofs,
            'analysis_in_progress': max(0, view.proven - c['complete_reachable']),
            'subtasks': {'reachability': view.sub['reachability_complete'], 'routes': view.sub['routes_complete'],
                         'choke_points': view.sub['choke_complete'], 'adaptive_gate': view.sub['adaptive_gate_complete']}}


class ExhaustiveSurvey:
    def __init__(self, graph, actions, profile, *, universe, gate=None, budgets, survey_fn=None, prescreen_fn=None, batch_size=20,
                 commit_every=10, store=None, workdir=None, resume_info=None, cancel_check=None, on_progress=None, heartbeat=None,
                 clock=None, session_seconds=None, detail_limit=None, wall=time.time, search_factory=None, classify_fn=None, persist=False, shared=False, shared_task=None, shared_slices=4,
                 park_after_slices=None, settle_on_parked=False, epoch=0):
        self.search_factory, self.classify_fn = search_factory, classify_fn
        # Fair scheduling: a candidate that has used `quantum(park_after_slices, epoch)` slices is PARKED (kept, resumable, never concluded); when only parked
        # candidates remain the epoch ends. `settle_on_parked` hands the next epoch to the caller (the windowed survey); otherwise this survey runs it itself.
        self.park_after_slices, self.settle_on_parked, self.epoch = park_after_slices, bool(settle_on_parked), int(epoch)
        self.continuous = search_factory is not None
        self.shared, self.shared_task, self.shared_slices = bool(shared and search_factory is not None), shared_task, max(1, int(shared_slices))
        self._slice_cache = {}
        self._persist = store is not None or bool(persist)
        self._engines, self._last_search, self._resource_error = OrderedDict(), None, None
        self._short_ids = {}
        self._bootstrap_digest = None
        self.graph, self.actions, self.profile, self.universe = graph, actions, profile, universe
        self.gate, self.budgets = gate, budgets
        self.survey_fn = survey_fn or sel.survey
        if self.continuous and workdir is None:
            raise ValueError('continuous search keeps one resumable state per candidate and needs a work directory')
        self.prescreen_fn = prescreen_fn
        self.batch_size, self.commit_every = max(1, int(batch_size)), max(1, int(commit_every))
        self.store, self.workdir = store, (Path(workdir) if workdir is not None else None)
        self.resume_info = resume_info or {}
        self.cancel_check, self.on_progress, self.heartbeat = cancel_check, on_progress, heartbeat
        self.clock, self.session_seconds, self.detail_limit, self.wall = clock or time.monotonic, session_seconds, detail_limit, wall
        self.ladder = [dict(r) for r in profile['ladder']]
        self.pairs = {p['digest']: p for p in universe['pairs']}
        self._features = {}

    # ------------------------------------------------------------------ plumbing
    def _beat(self, **fields):
        if self.heartbeat is not None:
            now = self.wall()
            # Every beat carries a finite deadline. A beat that announces no attempt (a commit, an idle moment) still promises the next beat within
            # BEAT_ALLOWANCE_SECONDS, so it can never replace an attempt deadline with "no deadline" and leave a live worker to the start-up grace.
            fields.setdefault('attempt_budget_seconds', BEAT_ALLOWANCE_SECONDS)
            fields.setdefault('attempt_deadline_epoch', now + float(fields['attempt_budget_seconds']))
            self.heartbeat({'at': now, **fields})

    def _journal_dir(self):
        return None if self.workdir is None or not self._persist else self.workdir / 'attempts'

    def _search_dir(self):
        return None if self.workdir is None or not self.continuous else self.workdir / 'search'

    def _cache_path(self):
        return None if self.workdir is None or not self._persist else self.workdir / 'prescreen_cache.json'

    def _set_stale_aside(self):
        """A run that is not a clean resume must never see the attempts or prescreen of an earlier identity."""
        if self.workdir is None:
            return
        for path in (self._journal_dir(), self._cache_path(), self._search_dir()):
            if path is None:
                continue
            if path.exists():
                n = 0
                while True:
                    target = path.with_name(f'{path.name}.stale-{n}')
                    if not target.exists():
                        break
                    n += 1
                os.replace(path, target)

    def _load_journal(self):
        directory = self._journal_dir()
        if directory is None or not directory.is_dir():
            return [], 0
        records, segments = [], 0
        for path in sorted(directory.glob('seg_*.json')):
            body, problem = ck.read(path)
            if problem is not None:
                raise ck.CheckpointError(problem, f'đoạn nhật ký không dùng được ({problem}): {path.name}')
            records.extend(body['attempts'])
            segments = max(segments, int(body['index']) + 1)
        return records, segments

    def _flush(self):
        if not self._buffer:
            return
        if self._journal_dir() is None:
            for record in self._buffer:
                self.committed.apply(record)
            self._buffer.clear()
            return
        directory = self._journal_dir()
        directory.mkdir(parents=True, exist_ok=True)
        ck.atomic_write(directory / f'seg_{self._segments:06d}.json', {'index': self._segments, 'attempts': list(self._buffer)})
        self._segments += 1
        for record in self._buffer:
            self.committed.apply(record)
        self._buffer.clear()

    def _cancelled(self):
        return bool(self.cancel_check and self.cancel_check())

    # ------------------------------------------------------------------ prescreen and queue
    def _prescreen(self, resumed):
        recorded = (self.store.state.get('extra') or {}) if (self.store is not None and resumed) else {}
        cache = self._cache_path()
        features = None
        if cache is not None and resumed and cache.exists():
            body, problem = ck.read(cache)
            if problem is not None:
                raise ck.CheckpointError(problem, f'bộ nhớ sàng lọc không dùng được ({problem}): {cache.name}')
            if body.get('universe_fingerprint') == self.universe['fingerprint']:
                features = body['items']
        if features is None:
            fn = self.prescreen_fn or default_prescreen(self.graph, self.actions, self.budgets, self.universe['pairs'])
            features, total = {}, len(self.universe['pairs'])
            for index, pair in enumerate(self.universe['pairs']):
                if index % PRESCREEN_CHUNK == 0:
                    self._beat(phase='prescreen', done=index, total=total, attempt_budget_seconds=PRESCREEN_CHUNK_BUDGET_SECONDS,
                               attempt_deadline_epoch=self.wall() + PRESCREEN_CHUNK_BUDGET_SECONDS)
                    if self._cancelled():
                        return features, None
                features[pair['digest']] = {key: value for key, value in fn(pair).items() if str(key)[:1] != '_'}
            if cache is not None:
                ck.atomic_write(cache, {'universe_fingerprint': self.universe['fingerprint'], 'items': features})
        digest = stable_digest(features)
        rows = [{**pair, **features[pair['digest']]} for pair in self.universe['pairs']]
        queue = cu.order_queue(rows)
        order = cu.order_sha256(queue)
        for field, value in (('prescreen_sha256', digest), ('order_sha256', order)):
            if recorded.get(field) is not None and recorded[field] != value:
                raise QueueOrderMismatch(f'{field} khác với checkpoint: {recorded[field]} != {value}')
        return features, (queue, order, digest)

    # ------------------------------------------------------------------ result
    def _record(self, row, view):
        digest = row['digest']
        last = view.last.get(digest)
        merged = {**row, **(last['row'] if last else {})}
        state = view.state[digest]
        return {'digest': digest, 'entry': row['entry'], 'target': row['target'], 'entry_name': row.get('entry_name'),
                'target_name': row.get('target_name'), 'goal_mode': row['goal_mode'], 'horizon': row['horizon'],
                'target_scope': row.get('target_scope'), 'candidate_class': classes.classify(merged),
                'structural_signals': classes.adaptive_signals(merged), 'priority_band': row['priority_band'],
                'priority_reasons': list(row['priority_reasons']), 'prescreen_status': row.get('prescreen_status'),
                'current_round': last['round'] if last else 0, 'state': state, 'terminal': state in TERMINAL,
                'exact_conclusion': conclusion_of(last['row']) if state == 'complete_reachable' or state == 'complete_unreachable' else None}

    def _result(self, view, queue, features, status, stop_reason, order, resumed, reused, current_round):
        best = None if view.best is None else {k: v for k, v in view.best[1].items() if k[:1] != '_'}
        shown = queue if self.detail_limit is None else queue[:int(self.detail_limit)]
        final = status == 'complete'
        return {'status': status, 'stop_reason': stop_reason,
                'coverage': _coverage(view, features, status=status, reused=reused, current_round=current_round),
                'queue': [self._record(row, view) for row in shown], 'queue_truncated': len(shown) < len(queue),
                'states': {r['digest']: {**view.last[r['digest']]['row'], 'status': view.state[r['digest']],
                                         'round': view.last[r['digest']]['round']}
                           for r in shown if r['digest'] in view.last},
                'rounds': [{'round': n, **dict(view.by_round[n])} for n in sorted(view.by_round)],
                'best': best, 'best_is_final': final, 'best_label': 'final' if final else 'best_so_far',
                'order_sha256': order, 'resumed': resumed, 'strategy': cu.STRATEGY, 'strategy_version': cu.STRATEGY_VERSION,
                'universe_version': cu.UNIVERSE_VERSION, 'universe_fingerprint': self.universe['fingerprint'],
                'best_so_far_is_provisional': not final, 'resource_error': self._resource_error, 'last_search': self._last_search,
                'search': {'engine_version': rs.ENGINE_VERSION if self.continuous else None, 'continuous': self.continuous,
                           'slice_limits': [dict(r) for r in self.ladder]} if self.continuous else None}

    def _note(self, view, features, status, stop_reason, order, prescreen_sha, started, previous_used, *, phase, batch=0, pair=None,
              current_round=None, reused=0):
        if self.store is None:
            return
        self.store.note(strategy=cu.STRATEGY, strategy_version=cu.STRATEGY_VERSION, universe_fingerprint=self.universe['fingerprint'],
                        total_pairs=len(self.pairs), order_sha256=order, prescreen_sha256=prescreen_sha, phase=phase, round=current_round,
                        batch=batch, pair=pair, attempts_committed=self.committed.attempts,
                        coverage=_coverage(self.committed, features, status=status, reused=reused, current_round=current_round),
                        best=None if self.committed.best is None else self.committed.best[1]['digest'],
                        used_seconds=round(previous_used + (self.clock() - started), 3), status=status, stop_reason=stop_reason,
                        cancel_requested=stop_reason == 'cancelled', search_engine=rs.ENGINE_VERSION if self.continuous else None,
                        continuous=self.continuous, last_search=self._last_search, resource_error=self._resource_error)

    def _progress(self, view, phase, **fields):
        if self.on_progress is not None:
            best = view.best[1] if view.best is not None else None
            self.on_progress({'phase': phase, 'fraction': self.committed.fraction,
                              'coverage': _coverage(view, self._features, status='running'),
                              'best_so_far': None if best is None else {
                                  'digest': best['digest'], 'entry_name': best.get('entry_name'), 'target_name': best.get('target_name'),
                                  'adaptive_gate_pass': best.get('adaptive_gate_pass')}, **fields})

    # ------------------------------------------------------------------ run
    def run(self):
        started = self.clock()
        resumed = self.resume_info.get('mode') == 'resumed'
        previous_used = float(((self.store.state.get('extra') or {}).get('used_seconds') or 0.0)) if (self.store is not None and resumed) else 0.0
        if not resumed:
            self._set_stale_aside()
        if self.workdir is not None and self._persist:
            self.workdir.mkdir(parents=True, exist_ok=True)
        max_round = int(self.ladder[-1]['round'])
        gate_present = self.gate is not None
        records, self._segments = self._load_journal() if resumed else ([], 0)
        if self.continuous:
            max_round = NEVER
        self.live = _View(self.pairs, max_round, gate_present, self.continuous)
        self.committed = _View(self.pairs, max_round, gate_present, self.continuous)
        if self.park_after_slices is not None and not self.settle_on_parked:
            self.epoch = max(self.epoch, self._load_epoch() if resumed else 0)
        for view in (self.live, self.committed):
            view.set_threshold(quantum(self.park_after_slices, self.epoch))
        for record in records:
            self.live.apply(record)
            self.committed.apply(record)
        reused = len(records)
        self._buffer = []
        self._beat(phase='start', attempt_budget_seconds=START_BUDGET_SECONDS,
                   attempt_deadline_epoch=self.wall() + START_BUDGET_SECONDS)
        self._progress(self.live, 'prescreen', resumed=resumed)
        features, built = self._prescreen(resumed)
        self._features = features
        if built is None:
            return self._finish_early(self.live, features, 'cancelled', 'cancelled', resumed, reused, started, previous_used)
        queue, order, prescreen_sha = built
        self._note(self.live, features, 'running', None, order, prescreen_sha, started, previous_used, phase='survey', reused=reused)
        batch, stop, failure = 0, None, None
        if self.shared:
            stop, failure = self._shared_prepass(queue, started, features, order, prescreen_sha, previous_used, reused)
        for number, spec in (self._passes() if not stop else ()):
            self._restore_bootstrap_candidate(queue)
            todo = [row for row in queue if self._needs(row['digest'], number)]
            if self._bootstrap_digest is not None and self.live.state.get(self._bootstrap_digest) == 'inconclusive':
                bootstrap = next((row for row in queue if row['digest'] == self._bootstrap_digest), None)
                if bootstrap is not None:
                    todo = [bootstrap] + [row for row in todo if row['digest'] != self._bootstrap_digest]
            if not todo:
                if self.continuous and self.live.count['not_evaluated'] + self.live.count['inconclusive'] == 0:
                    break
                if self.continuous and self.live.parked and len(self.live.parked) == self.live.count['inconclusive'] and self.live.count['not_evaluated'] == 0:
                    if self.settle_on_parked:
                        break                                           # every candidate that can move has moved; the caller starts the next epoch
                    self._next_epoch()
                continue
            limits = analysis_profiles.limits_of(spec)
            budget = 2.0 * float(spec['max_seconds'])
            for offset in range(0, len(todo), self.batch_size):
                batch += 1
                for row in todo[offset:offset + self.batch_size]:
                    stop = self._stop_reason(started)
                    if stop:
                        break
                    self._beat(phase='attempt', digest=row['digest'], round=number, batch=batch, attempt_budget_seconds=budget,
                               attempt_deadline_epoch=self.wall() + budget)
                    self._progress(self.live, 'attempt', pair=self._pair_info(row), round=number, batch=batch)
                    if self.continuous:
                        record, failure = self._slice_attempt(row, number, spec, batch)
                        if failure is not None or record is None:
                            stop = failure['code'] if failure else 'cancelled'
                            break
                    else:
                        result = self.survey_fn(self.graph, self.actions, self.pairs[row['digest']], budgets=self.budgets, gate=self.gate,
                                                remaining_seconds=budget, limits=limits)
                        record = {'digest': row['digest'], 'round': number, 'row': compact(result)}
                    self.live.apply(record)
                    self._buffer.append(record)
                    # A candidate that already has exact reachability and representative routes should not wait a full
                    # universe round between gate/choke slices.  The lane is deliberately bounded, so it cannot starve
                    # the general queue; every extra slice is journalled exactly like an ordinary one.
                    if self.continuous:
                        # Before the survey has one reachable candidate with all four subtasks complete, a bounded bootstrap lane
                        # keeps the nearest candidate warm.  Otherwise hundreds of eight-second DP slices are each separated by a
                        # full universe round.  Once the first end-to-end result exists the lane drops to the small steady-state
                        # quantum, preserving exhaustive fairness.
                        latest = self.live.last[row['digest']]['row']
                        if (self.live.count['complete_reachable'] == 0 and self._bootstrap_digest is None
                                and latest.get('analysis_stage') in COMPLETION_STAGES):
                            self._bootstrap_digest = row['digest']
                        if self.live.count['complete_reachable'] == 0 and row['digest'] == self._bootstrap_digest:
                            remaining = max(1, MAX_BOOTSTRAP_TOTAL_SLICES - int(latest.get('slice') or 0))
                            burst = min(FIRST_COMPLETION_BURST_SLICES, remaining)
                        else:
                            burst = COMPLETION_BURST_SLICES
                        for _ in range(burst - 1):
                            latest = self.live.last[row['digest']]['row']
                            if latest.get('candidate_analysis_complete') or latest.get('analysis_stage') not in COMPLETION_STAGES:
                                break
                            stop = self._stop_reason(started)
                            if stop:
                                break
                            # Every slice owns a fresh finite watchdog window.  Reusing the first slice's heartbeat
                            # makes a healthy bounded burst look hung once that original window plus commit margin expires.
                            self._beat(phase='attempt', digest=row['digest'], round=number, batch=batch,
                                       subtask='completion_lane', attempt_budget_seconds=budget,
                                       attempt_deadline_epoch=self.wall() + budget)
                            extra, failure = self._slice_attempt(row, number, spec, batch)
                            if failure is not None or extra is None:
                                stop = failure['code'] if failure else 'cancelled'
                                break
                            self.live.apply(extra)
                            self._buffer.append(extra)
                        completed_now = bool(self.live.last[row['digest']]['row'].get('candidate_analysis_complete'))
                        if completed_now and self._buffer:
                            # An end-to-end candidate is materially stronger evidence than an ordinary slice.  Seal it
                            # immediately instead of leaving it in RAM until the generic batch threshold is reached.
                            self._flush()
                            self._note(self.live, features, 'running', None, order, prescreen_sha, started, previous_used,
                                       phase='survey', batch=batch,
                                       pair={'digest': row['digest'], 'entry': row['entry'], 'target': row['target']},
                                       current_round=number, reused=reused)
                            self._beat(phase='commit', attempts_committed=self.committed.attempts)
                    if len(self._buffer) >= self.commit_every:
                        self._flush()
                        self._note(self.live, features, 'running', None, order, prescreen_sha, started, previous_used, phase='survey',
                                   batch=batch, pair={'digest': row['digest'], 'entry': row['entry'], 'target': row['target']},
                                   current_round=number, reused=reused)
                        self._beat(phase='commit', attempts_committed=self.committed.attempts)
                    self._progress(self.live, 'committed', pair=self._pair_info(row), round=number, batch=batch, search=self._last_search)
                if stop:
                    break
            if stop:
                break
        self._flush()
        status = ('complete' if not stop else 'cancelled' if stop == 'cancelled' else 'resource_error' if failure else 'paused')
        reason = 'queue_exhausted' if not stop else stop
        self._resource_error = None if failure is None else {
            'code': failure['code'], 'resumable': True, 'action': failure['outcome'].get('action'),
            'last_valid_checkpoint': failure['outcome'].get('last_valid_checkpoint'), 'committed': failure['outcome'].get('committed'),
            'digest': failure['digest'], 'claims': {'reachable': None, 'search_complete': False}}
        last = self.live.last.get(queue[-1]['digest']) if queue else None
        pair = {'digest': last['digest']} if last else {'digest': queue[0]['digest']} if queue else None
        self._note(self.live, features, status, reason, order, prescreen_sha, started, previous_used, phase='survey', batch=batch,
                   pair=pair, current_round=max((r for r in self.live.by_round), default=1), reused=reused)
        result = self._result(self.live, queue, features, status, reason, order, resumed, reused,
                              max((r for r in self.live.by_round), default=None))
        self._progress(self.live, 'done', status=status)
        return result

    def _shared_prepass(self, queue, started, features, order, prescreen_sha, previous_used, reused):
        """One shared traversal per entry (see `shared_search`) settles, EXACTLY, every pair of the group it can prove unreachable. Those pairs get their
        record now, with the reason code; every other pair is left for its own analysis. Bounded (a few slices per entry) and resumable like any search."""
        spec = self.ladder[0]
        todo = [self.pairs[row['digest']] for row in queue if self.live.state[row['digest']] == 'not_evaluated']
        groups, _ = sh.group_pairs(todo)
        for entry, members in groups.items():
            if len(members) < 2:
                continue
            directory = self._search_dir() / '_shared' / hashlib_digest(entry)
            search = sh.SharedEntrySearch(self.graph, self.actions, entry, members, directory, task=self.shared_task or {}, slice_cache=self._slice_cache)
            reason = self._stop_reason(started)
            if reason:
                return reason, None
            for _ in range(self.shared_slices):
                reason = self._stop_reason(started)
                if reason:
                    return reason, None
                if search.finished():
                    break
                budget = 2.0 * float(spec['max_seconds'])
                self._beat(phase='attempt', subtask='shared_traversal', attempt_budget_seconds=budget, attempt_deadline_epoch=self.wall() + budget)
                out = search.run_slice(int(spec['max_states']), float(spec['max_seconds']))
                if out['status'] == 'resource_error':
                    return out['code'], {'code': out['code'], 'outcome': out, 'digest': None}
            for pair in members:
                verdict = search.verdicts()[pair['digest']]
                if verdict['verdict'] != 'unreachable' or self.live.state[pair['digest']] != 'not_evaluated':
                    continue
                row = {'search_status': 'complete_unreachable', 'ground_truth_status': 'complete', 'search_complete': True, 'reachable': False,
                       'reachability_complete': True, 'routes_complete': True, 'candidate_analysis_complete': True, 'route_count': 0,
                       'choke_point_count': None, 'hard_choke_point_count': None, 'has_hard_choke_point': False, 'adaptive_gate_pass': None,
                       'adaptive_gate_reasons': [], 'proof_reason': verdict['reason'], 'cumulative_states': verdict['traversal_states'],
                       'shared_by': verdict['traversal']}
                record = {'digest': pair['digest'], 'round': 1, 'row': compact(row)}
                self.live.apply(record)
                self._buffer.append(record)
                if len(self._buffer) >= self.commit_every:
                    self._flush()
        self._flush()
        return None, None

    def _pair_info(self, row):
        return {'digest': row['digest'], 'entry_name': row.get('entry_name'), 'target_name': row.get('target_name'),
                'priority_band': row.get('priority_band')}

    def _passes(self):
        """(pass number, slice budget). Without continuous search the ladder is a list of rounds; with it the last rung repeats forever."""
        if not self.continuous:
            for spec in self.ladder:
                yield int(spec['round']), spec
            return
        number = 0
        while True:
            number += 1
            yield number, self.ladder[min(number, len(self.ladder)) - 1]

    def _restore_bootstrap_candidate(self, queue):
        """Resume the most advanced end-to-end candidate before opening another long bootstrap lane.

        Parking protects universe fairness, but before the first reachable result it must not strand a gate that already
        owns hundreds of thousands of exact DP states. Only one digest is exempted, and only until one candidate completes.
        """
        if self.live.count['complete_reachable']:
            self._bootstrap_digest = None
            return
        eligible = []
        exhausted = False
        for row in queue:
            record = self.live.last.get(row['digest'])
            result = record['row'] if record else {}
            slices = int(result.get('slice') or 0)
            exhausted = exhausted or bool(result.get('analysis_stage') in COMPLETION_STAGES
                                           and not result.get('candidate_analysis_complete')
                                           and slices >= MAX_BOOTSTRAP_TOTAL_SLICES)
            if (result.get('analysis_stage') in COMPLETION_STAGES and result.get('reachable') is True
                    and result.get('routes_complete') and not result.get('candidate_analysis_complete')
                    and slices < MAX_BOOTSTRAP_TOTAL_SLICES):
                eligible.append((slices, int(result.get('cumulative_states') or 0), row['digest']))
        if eligible and not exhausted:
            self._bootstrap_digest = max(eligible)[2]
            self.live.parked.discard(self._bootstrap_digest)
        else:
            self._bootstrap_digest = None

    def _engine(self, pair, row):
        digest = pair['digest']
        if digest in self._engines:
            self._engines.move_to_end(digest)
            return self._engines[digest]
        short = digest[:SHORT_ID]
        owner = self._short_ids.setdefault(short, digest)
        if owner != digest:
            raise ValueError(f'short id {short} is shared by two candidates ({owner[:12]}…, {digest[:12]}…); refusing to share a checkpoint directory')
        engine = self.search_factory(pair, self._search_dir() / short, row.get('priority_band'))
        self._engines[digest] = engine
        while len(self._engines) > MAX_ENGINES_IN_MEMORY:
            self._engines.popitem(last=False)
        return engine

    def _slice_attempt(self, row, number, spec, batch):
        """One more slice of this candidate's own resumable search. (record, failure): (None, None) means a cancel with no progress."""
        pair = self.pairs[row['digest']]
        engine = self._engine(pair, row)
        outcome = engine.run_slice(int(spec['max_states']), float(spec['max_seconds']))
        status = outcome['status']
        if status in ('resource_error', 'replay_failed'):
            code = outcome.get('code') or 'search_replay_failed'
            self._engines.pop(row['digest'], None)
            return None, {'code': code, 'outcome': outcome, 'digest': row['digest']}
        if status == 'cancelled_by_user' and not outcome.get('states_in_slice'):
            return None, None
        info = {'digest': row['digest'], 'slice': outcome['slice'], 'states_in_slice': outcome.get('states_in_slice', 0),
                'cumulative_states': outcome['cumulative_states'], 'frontier_size': outcome['frontier_size'], 'status': status,
                'priority_band': row.get('priority_band')}
        self._last_search = info
        base = {'slice': outcome['slice'], 'states_in_slice': outcome.get('states_in_slice', 0), 'cumulative_states': outcome['cumulative_states'],
                'frontier_size': outcome['frontier_size'], 'search_engine': rs.ENGINE_VERSION, 'choke_point_count': None,
                'hard_choke_point_count': None, 'has_hard_choke_point': False, 'choke_points_labelled': False, 'adaptive_gate_pass': None,
                'adaptive_gate_reasons': [], 'shared_branching_states': 0, 'route_count': 0}
        if 'candidate_analysis_complete' in outcome:
            reach, hard = outcome['reachable'], outcome['hard_choke_point_count']
            result = {**base, 'search_status': ('complete_reachable' if reach is True else 'complete_unreachable' if reach is False else 'inconclusive_slice'),
                      'ground_truth_status': 'complete' if outcome['candidate_analysis_complete'] else 'inconclusive',
                      'search_complete': outcome['reachability_complete'], 'reachable': reach, 'route_count': outcome['route_count'],
                      'choke_point_count': outcome['choke_point_count'], 'hard_choke_point_count': hard, 'has_hard_choke_point': bool(hard),
                      'choke_points_labelled': outcome['choke_complete'] is True, 'shared_branching_states': outcome.get('shared_branching_states'),
                      'adaptive_gate_pass': outcome['adaptive_gate_pass'], 'adaptive_gate_complete': outcome['adaptive_gate_complete'],
                      'adaptive_gate_reasons': outcome['adaptive_gate_reasons'], 'reachability_complete': outcome['reachability_complete'],
                      'routes_complete': outcome['routes_complete'], 'choke_complete': outcome['choke_complete'],
                      'candidate_analysis_complete': outcome['candidate_analysis_complete'], 'analysis_stage': outcome['stage'],
                      **{key: outcome.get(key) for key in ('representative_route_count', 'raw_route_count', 'raw_route_enumeration_complete',
                                                           'equivalence_contract_version', 'route_coverage', 'completion_contract')}}
            info['stage'] = outcome['stage']
            info['choke_done'], info['choke_total'] = outcome.get('choke_candidates_done'), outcome.get('choke_candidates_total')
        elif status == 'complete_unreachable':
            result = {**base, 'search_status': 'complete_unreachable', 'ground_truth_status': 'complete', 'search_complete': True, 'reachable': False}
        elif status == 'complete_reachable':
            budget = 2.0 * float(self.ladder[-1]['max_seconds'])
            self._beat(phase='attempt', digest=row['digest'], round=number, batch=batch, subtask='classification', attempt_budget_seconds=budget,
                       attempt_deadline_epoch=self.wall() + budget)
            extra = self.classify_fn(pair, outcome) if self.classify_fn else {}
            unfinished = bool(extra.get('classification_unfinished'))
            result = {**base, 'route_count': 1, **extra, 'search_status': 'complete_reachable',
                      'ground_truth_status': 'inconclusive' if unfinished else 'complete', 'search_complete': True, 'reachable': True}
        else:  # paused_for_next_slice, or a cancel that kept some progress: not a conclusion of any kind
            result = {**base, 'search_status': 'inconclusive_slice', 'ground_truth_status': 'inconclusive', 'search_complete': False,
                      'reachable': None, 'budget_exhausted_stage': 'slice'}
        return {'digest': row['digest'], 'round': number, 'row': compact(result)}, None

    def _needs(self, digest, number):
        """Round `number` is owed by a pair that has not had it yet and whose previous round was cut off. A parked pair waits for the next epoch."""
        state, last = self.live.state[digest], self.live.last.get(digest)
        if state == 'not_evaluated':
            return number == int(self.ladder[0]['round'])
        return state == 'inconclusive' and int(last['round']) < number and digest not in self.live.parked

    def _scheduler_path(self):
        return None if self.workdir is None or not self._persist else self.workdir / SCHEDULER_FILE

    def _load_epoch(self):
        path = self._scheduler_path()
        if path is None or not path.exists():
            return 0
        body, problem = ck.read(path)
        if problem is not None:
            raise ck.CheckpointError(problem, f'con trỏ lập lịch không dùng được ({problem}): {path.name}')
        return int(body.get('epoch', 0))

    def _next_epoch(self):
        self.epoch += 1
        for view in (self.live, self.committed):
            view.set_threshold(quantum(self.park_after_slices, self.epoch))
        path = self._scheduler_path()
        if path is not None:
            ck.atomic_write(path, {'epoch': self.epoch, 'park_after_slices': self.park_after_slices, 'window': None, 'windows_total': 1})

    def _stop_reason(self, started):
        if self._cancelled():
            return 'cancelled'
        if self.session_seconds is not None and (self.clock() - started) >= float(self.session_seconds):
            return 'session_limit'
        return None

    def _finish_early(self, view, features, status, reason, resumed, reused, started, previous_used):
        self._flush()
        return {'status': status, 'stop_reason': reason, 'coverage': _coverage(view, features, status=status, reused=reused),
                'queue': [], 'queue_truncated': False, 'states': {}, 'rounds': [], 'best': None, 'best_is_final': False,
                'best_label': 'best_so_far', 'order_sha256': None, 'resumed': resumed, 'strategy': cu.STRATEGY,
                'strategy_version': cu.STRATEGY_VERSION, 'universe_version': cu.UNIVERSE_VERSION,
                'universe_fingerprint': self.universe['fingerprint']}


# ------------------------------------------------------------------------------------- production builders for continuous mode


def default_search_factory(graph, actions, task, cancel_check=None, *, analysis=False, gate_context=None, **options):
    """(pair, directory, priority band) -> a resumable search over the action model for that pair. With `analysis=True` the object is a full
    `CandidateAnalysis`: reachability, then routes, the adaptive gate (when `gate_context` is given) and the choke points, each one resumable."""
    def make(pair, directory, band):
        if analysis:
            from rladpath.experiment_v2 import candidate_analysis
            return candidate_analysis.CandidateAnalysis(graph, actions, pair, directory, task=task, priority_band=band, gate_context=gate_context,
                                                        cancel_check=cancel_check, **{k: v for k, v in options.items() if k in ('on_expand', 'hooks', 'resources', 'clock')})
        env = AttackPathEnv(graph, actions, pair['entry'], pair['target'], pair['horizon'], pair['goal_mode'],
                            action_model_version=sel.ACTION_MODEL_VERSION)
        return rs.ResumableSearch(env, directory, task=task, priority_band=band, cancel_check=cancel_check,
                                  selector_version=cu.STRATEGY_VERSION, universe_version=cu.UNIVERSE_VERSION, **options)
    return make


def default_classify(graph, actions, budgets, gate, ladder):
    """Once the search has PROVEN reachability: count the routes and run the adaptive gate under the largest rung. If that does not finish,
    the pair stays reachable with every classification claim `null` (it is flagged, never read as non-adaptive)."""
    last = ladder[-1]
    limits, seconds = analysis_profiles.limits_of(last), 2.0 * float(last['max_seconds'])

    def run(pair, outcome):
        row = sel.survey(graph, actions, pair, budgets=budgets, gate=gate, remaining_seconds=seconds, limits=limits)
        if row.get('search_status') != 'complete_reachable':
            return {'route_count': 1, 'shared_branching_states': 0, 'adaptive_gate_pass': None, 'adaptive_gate_complete': False,
                    'adaptive_gate_reasons': ['classification_not_finished'], 'classification_unfinished': True}
        unfinished = gate is not None and row.get('adaptive_gate_pass') is None
        return {'route_count': row['route_count'], 'shared_branching_states': row['shared_branching_states'],
                'adaptive_gate_pass': row.get('adaptive_gate_pass'), 'adaptive_gate_complete': row.get('adaptive_gate_complete'),
                'adaptive_gate_reasons': list(row.get('adaptive_gate_reasons') or []), 'classification_unfinished': unfinished}
    return run
