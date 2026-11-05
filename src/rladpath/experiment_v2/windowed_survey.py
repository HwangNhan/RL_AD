"""Exhaustive Auto over a universe too large to hold as a list (~1 500 nodes means about a million and a half pairs).

Scheduling (GD10.1): a window is settled when every candidate in it is either concluded or PARKED (it has used its quantum of slices in this EPOCH). The
survey then moves on, so no candidate holds a window -- or the windows after it -- for ever. When every window is settled and some candidates are parked,
the next epoch starts with a larger quantum and revisits only the windows that still hold parked candidates; a parked candidate resumes from its own
checkpoint and is never dropped or read as a negative. The epoch and the window cursor are written to `scheduler.json`.

The pairs come from the lazy universe in structural order (shortest lower bound first) and are surveyed one WINDOW at a time. A window is a
complete `ExhaustiveSurvey` of its own -- prescreen cache, attempt journal and one resumable search per candidate under `windows/<universe>/wNNNNNN`
-- and when it is complete a sealed `window_done.json` records its coverage and best pair, so it is never run again. The windows partition the
whole universe: nothing is dropped, and the survey is complete only when the last window is. Priority waves order work inside a window; across
windows the order is the structural one. The result keeps the same shape as an `ExhaustiveSurvey` result, plus a `windowing` block.
"""
from __future__ import annotations

import math
import time
from collections import Counter
from pathlib import Path

from rladpath.evaluation.adsynth_discovery import stable_digest
from rladpath.experiment_v2 import auto_exhaustive as ex
from rladpath.experiment_v2 import auto_task_selection as sel
from rladpath.experiment_v2 import candidate_universe as cu
from rladpath.experiment_v2 import resumable_search as rs
from rladpath.experiment_v2 import retry_checkpoint as ck

DEFAULT_WINDOW = 500
SUM_KEYS = ('prescreened', 'exact_checked', 'complete_reachable', 'complete_unreachable', 'inconclusive', 'ladder_exhausted', 'not_evaluated',
            'pending', 'running', 'adaptive_verified', 'adaptive_not_eligible', 'attempts_committed', 'retry_attempts', 'reused_attempts',
            'classification_unfinished', 'slices_committed', 'cumulative_states', 'paused', 'path_proven', 'analysis_in_progress', 'analysis_complete',
            'parked_heavy')


def _better(a, b):
    """The better of two best-so-far rows by the selector's own structural rank, ties by digest (never by name)."""
    if a is None or b is None:
        return b if a is None else a
    key = lambda row: (tuple(-x for x in sel._rank(row)), row['digest'])  # noqa: E731
    return a if key(a) <= key(b) else b


def flat(coverage):
    """The additive part of a coverage record: the counters, and the per-subtask counters under `sub:<name>` so they sum like the rest."""
    out = {k: v for k, v in coverage.items() if k in SUM_KEYS}
    out.update({f'sub:{name}': value for name, value in (coverage.get('subtasks') or {}).items()})
    return out


def aggregate(done, current, total, windows_done, windows_total, status, covered_pairs):
    cov = Counter(done)
    cov.update(flat(current or {}))
    subtasks = {key[4:]: value for key, value in cov.items() if key.startswith('sub:')}
    unreached = max(0, total - covered_pairs)
    cov['not_evaluated'] += unreached
    cov['pending'] += unreached
    unconcluded = cov['inconclusive'] + cov['ladder_exhausted'] + cov['classification_unfinished']
    finished = status == 'complete' and windows_done == windows_total
    state = ('complete' if not unconcluded else 'complete_with_unconcluded') if finished else (
        status if status in ('cancelled', 'paused', 'resource_error') else 'running')
    return {**{key: cov[key] for key in SUM_KEYS}, 'universe_pairs': total, 'current_round': (current or {}).get('current_round'),
            'fully_surveyed': bool(finished and cov['pending'] == 0 and cov['not_evaluated'] == 0), 'survey_state': state, 'continuous': True,
            'subtasks': subtasks,
            'windows_done': windows_done, 'windows_total': windows_total}


def score_of(coverage):
    """What a window's coverage is worth on the progress bar: concluded pairs count fully, paused ones half (the survey's own scoring)."""
    return (coverage.get('complete_reachable', 0) + coverage.get('complete_unreachable', 0) + coverage.get('ladder_exhausted', 0)
            + 0.5 * coverage.get('inconclusive', 0))


def concluded_windows(per_window):
    """Windows in which every candidate is concluded (a window that still holds a parked or paused candidate is settled for its epoch, not done)."""
    return sum(1 for cov in per_window.values() if not cov.get('pending', 0) and not cov.get('not_evaluated', 0))


class WindowedSurvey:
    def __init__(self, graph, actions, profile, *, universe, window_size=DEFAULT_WINDOW, gate=None, budgets, search_factory, classify_fn=None,
                 prescreen_fn=None, store=None, workdir, resume_info=None, cancel_check=None, on_progress=None, heartbeat=None, clock=None,
                 session_seconds=None, detail_limit=None, wall=time.time, batch_size=20, commit_every=1, shared=False, shared_task=None,
                 park_after_slices=None):
        self.graph, self.actions, self.profile, self.universe = graph, actions, profile, universe
        self.window_size, self.gate, self.budgets = max(1, int(window_size)), gate, budgets
        self.search_factory, self.classify_fn, self.prescreen_fn = search_factory, classify_fn, prescreen_fn
        self.store, self.workdir, self.resume_info = store, Path(workdir), resume_info or {}
        self.cancel_check, self.on_progress, self.heartbeat = cancel_check, on_progress, heartbeat
        self.clock, self.session_seconds, self.detail_limit, self.wall = clock or time.monotonic, session_seconds, detail_limit, wall
        self.batch_size, self.commit_every = batch_size, commit_every
        self.shared, self.shared_task = shared, shared_task
        self.park_after_slices = park_after_slices

    @staticmethod
    def _marker(directory, epoch=0):
        return directory / ('window_done.json' if not epoch else f'window_done.e{epoch}.json')

    def _latest_marker(self, directory):
        """(epoch, path) of the newest marker of a window, or None. Epoch 0 is the original `window_done.json`, so markers of older runs stay valid."""
        found = []
        for candidate in directory.glob('window_done*.json') if directory.is_dir() else ():
            name = candidate.name
            if name == 'window_done.json':
                found.append((0, candidate))
            elif name.startswith('window_done.e') and name.endswith('.json') and name[len('window_done.e'):-len('.json')].isdigit():
                found.append((int(name[len('window_done.e'):-len('.json')]), candidate))
        return max(found, key=lambda item: item[0]) if found else None

    def _sub_universe(self, window, positions):
        pairs = [self.universe.pair_at(int(p)) for p in positions]
        return {'version': self.universe.version, 'pairs': pairs, 'fingerprint': f'{self.universe.fingerprint}:w{window}:{self.window_size}',
                'counts': {'pairs': len(pairs)}, 'pair_exclusions': {}, 'excluded_entries': {}, 'excluded_targets': {}}

    def _write_cursor(self, base, epoch, window, windows_total):
        base.mkdir(parents=True, exist_ok=True)
        ck.atomic_write(base / ex.SCHEDULER_FILE, {'epoch': epoch, 'window': window, 'windows_total': windows_total, 'park_after_slices': self.park_after_slices,
                                                   'universe_fingerprint': self.universe.fingerprint})

    def _read_cursor(self, base):
        path = base / ex.SCHEDULER_FILE
        if not path.exists():
            return 0
        body, problem = ck.read(path)
        if problem is not None:
            raise ck.CheckpointError(problem, f'con trỏ lập lịch không dùng được ({problem}): {path.name}')
        return int(body['epoch']) if body.get('universe_fingerprint') == self.universe.fingerprint else 0

    def run(self):
        started = self.clock()
        lazy = self.universe
        total = len(lazy)
        cap = int(self.budgets.get('max_distance', 10))
        order = lazy.structural_index(cap).order
        windows_total = max(1, math.ceil(total / self.window_size)) if total else 0
        base = self.workdir / 'windows' / lazy.fingerprint[:16]
        previous_used = float(((self.store.state.get('extra') or {}).get('used_seconds') or 0.0)) if self.store is not None and self.resume_info.get('mode') == 'resumed' else 0.0
        done, per_window, best, resumed = Counter(), {}, None, False
        order_hashes, last, stop, failure, final = {}, None, None, None, None
        search_info = None
        epoch = self._read_cursor(base) if self.park_after_slices is not None else 0
        windows_settled = 0
        while True:
            windows_settled, parked_left = 0, 0
            for window in range(windows_total):
                directory = base / f'w{window:06d}'
                positions = order[window * self.window_size:(window + 1) * self.window_size]
                window_pairs = len(positions)
                newest = self._latest_marker(directory)
                if newest is not None:
                    marker_epoch, marker = newest
                    body, problem = ck.read(marker)
                    if problem is not None or body.get('universe_fingerprint') != lazy.fingerprint or body.get('window') != window:
                        raise ck.CheckpointError(problem or 'schema', f'dấu hoàn tất của cửa sổ {window} không dùng được')
                    if window not in per_window:
                        per_window[window] = body['coverage']
                        done.update(body['coverage'])
                        best, resumed = _better(best, body['best']), True
                        order_hashes[window] = body['order_sha256']
                    parked_here = int(body['coverage'].get('parked_heavy', 0))
                    if marker_epoch >= epoch or parked_here == 0:
                        windows_settled += 1
                        parked_left += parked_here
                        continue
                prior = per_window.pop(window, None)
                if prior is not None:
                    done.subtract(prior)
                sub = self._sub_universe(window, positions)
                reuse = (directory / 'attempts').exists()
                others = sum(score_of(c) for c in per_window.values())
                snapshot, windows_done_now = Counter(done), concluded_windows(per_window)
                self._write_cursor(base, epoch, window, windows_total)

                def progress(report, window_pairs=window_pairs, snapshot=snapshot, others=others, settled=windows_done_now):
                    if self.on_progress is None:
                        return
                    fraction = (others + report['fraction'] * window_pairs) / max(1, total)
                    covered_now = sum(len(order[w * self.window_size:(w + 1) * self.window_size]) for w in range(windows_total) if w in per_window) + window_pairs
                    self.on_progress({**report, 'fraction': round(min(1.0, fraction), 6),
                                      'coverage': aggregate(snapshot, report['coverage'], total, settled, windows_total, 'running', covered_now),
                                      'window': {'index': window, 'of': windows_total, 'epoch': epoch}})
                remaining = None if self.session_seconds is None else max(0.0, float(self.session_seconds) - (self.clock() - started))
                inner = ex.ExhaustiveSurvey(
                    self.graph, self.actions, self.profile, universe=sub, gate=self.gate, budgets=self.budgets, store=None, persist=True, workdir=directory,
                    resume_info={'mode': 'resumed' if reuse else 'fresh'}, cancel_check=self.cancel_check, on_progress=progress, heartbeat=self.heartbeat,
                    clock=self.clock, session_seconds=remaining, detail_limit=self.detail_limit, wall=self.wall, search_factory=self.search_factory,
                    classify_fn=self.classify_fn, prescreen_fn=self.prescreen_fn, batch_size=self.batch_size, commit_every=self.commit_every,
                    shared=self.shared, shared_task=self.shared_task, park_after_slices=self.park_after_slices, settle_on_parked=True, epoch=epoch)
                last = inner.run()
                resumed = resumed or bool(last['resumed'])
                search_info = last.get('last_search') or search_info
                best = _better(best, last['best'])
                if last['status'] != 'complete':
                    stop, failure, current = last['stop_reason'], last.get('resource_error'), last['coverage']
                    covered = sum(len(order[w * self.window_size:(w + 1) * self.window_size]) for w in range(windows_total) if w in per_window)
                    final = aggregate(done, current, total, concluded_windows(per_window), windows_total, last['status'], covered + window_pairs)
                    break
                directory.mkdir(parents=True, exist_ok=True)
                coverage = flat(last['coverage'])
                ck.atomic_write(self._marker(directory, epoch), {'universe_fingerprint': lazy.fingerprint, 'window': window, 'pairs': window_pairs,
                                                                  'order_sha256': last['order_sha256'], 'coverage': coverage, 'best': last['best'],
                                                                  'epoch': epoch})
                per_window[window] = coverage
                done.update(coverage)
                windows_settled += 1
                parked_left += int(coverage.get('parked_heavy', 0))
                order_hashes[window] = last['order_sha256']
                if self.store is not None:
                    self.store.note(window=window, windows_done=concluded_windows(per_window), windows_total=windows_total, epoch=epoch)
            if stop or not parked_left:
                break
            epoch += 1                                              # every window is settled for this epoch; the parked candidates come back with more room
            self._write_cursor(base, epoch, None, windows_total)
        windows_done = concluded_windows(per_window)
        covered = sum(len(order[w * self.window_size:(w + 1) * self.window_size]) for w in range(windows_total) if w in per_window)
        status = last['status'] if (last is not None and last['status'] != 'complete') else 'complete'
        coverage = final or aggregate(done, None, total, windows_done, windows_total, 'complete', covered)
        reason = stop or 'queue_exhausted'
        is_final = status == 'complete'
        hashes = [order_hashes[w] for w in sorted(order_hashes)]
        result = {'status': status, 'stop_reason': reason, 'coverage': coverage, 'queue': (last or {}).get('queue', []), 'queue_truncated': True,
                  'states': (last or {}).get('states', {}), 'rounds': [], 'best': best, 'best_is_final': is_final,
                  'best_label': 'final' if is_final else 'best_so_far', 'best_so_far_is_provisional': not is_final,
                  'order_sha256': stable_digest(hashes) if hashes else None, 'resumed': resumed, 'strategy': cu.STRATEGY,
                  'strategy_version': cu.STRATEGY_VERSION, 'universe_version': lazy.version, 'universe_fingerprint': lazy.fingerprint,
                  'resource_error': failure, 'last_search': search_info,
                  'search': {'engine_version': rs.ENGINE_VERSION, 'continuous': True, 'slice_limits': [dict(r) for r in self.profile['ladder']]},
                  'windowing': {'window_size': self.window_size, 'windows_total': windows_total, 'windows_done': windows_done,
                                **({'windows_settled': windows_settled, 'epoch': epoch, 'park_after_slices': self.park_after_slices}
                                   if self.park_after_slices is not None else {})}}
        if self.store is not None:
            self.store.note(strategy=cu.STRATEGY, strategy_version=cu.STRATEGY_VERSION, universe_fingerprint=lazy.fingerprint, total_pairs=total,
                            coverage=coverage, status=status, stop_reason=reason, windowing=result['windowing'], search_engine=rs.ENGINE_VERSION,
                            continuous=True, resource_error=failure, used_seconds=round(previous_used + (self.clock() - started), 3),
                            cancel_requested=reason == 'cancelled', last_search=search_info)
        return result
