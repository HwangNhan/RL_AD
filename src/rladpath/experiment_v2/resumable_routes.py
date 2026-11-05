"""Route enumeration that continues across slices.

The enumerator of record is a recursive depth-first search that collects every first-goal action sequence (skipping states already known to lead
nowhere) and then canonicalises them: replay, subsequence-minimality, one route per normalised dependency sequence. It is hash-locked and has no way to
resume. This module is an external re-statement of the same algorithm as an explicit-stack state machine, so the stack, the dead-state set, the raw
paths and the canonicalisation cursor can be committed after every slice. It imports the locked module's own helpers (read-only) for the dependency and
minimality semantics, so the routes it returns are the enumerator's routes, in the enumerator's order -- the tests compare them on seeded graphs.

* Phase `enumerating`: the stack is at most `horizon` frames; only (path, next action index, found flag) per frame is stored and the states are rebuilt by
  replaying the path through the same deterministic transition. The dead set grows by digests per slice.
* Phase `canonical`: raw paths sorted as the enumerator sorts them; a cursor says how many were processed; kept routes are stored with their dedupe key.
* A route count exists only when the enumeration is complete (`routes_complete`). Before that `route_count` and `routes` are `None`.

Three compatible generations of the search:
* `representative` on a fresh checkpoint (engine `resumable-routes-v4`, GD10.2) canonicalises every successful route immediately and persists only a
  subsequence-minimal equivalence-class entry. Raw path arrays are never written. The shortest-depth certificate is retained as provenance and as a
  lower bound, never as an upper bound: the locked contract explicitly keeps longer routes when they are not redundant.
* `representative` (default, engine `resumable-routes-v2`, contract `representative_routes_v1`): the DFS carries a SLEEP SET. When action `a` is explored after
  action `b` at the same state and swapping the two adjacent steps provably changes nothing observable -- successor state, goal outcome, the cost and
  risk the transition reports, the dependencies each step consumes, and which actions stay applicable -- the ordering `b..a` already covers `a..b`, so `b`
  is not tried again inside `a`'s subtree. One lexicographically least ordering per equivalence class is kept, which is exactly the ordering the enumerator of
  record keeps for the class. The number of ORDERINGS is therefore never computed: `raw_route_count` is `None` and `raw_route_enumeration_complete` is
  `False`, and `route_count` counts equivalence classes of routes (the enumerator's own `route_count`), never raw sequences.
* `raw` (engine `resumable-routes-v1`, also what an old checkpoint resumes as): every ordering is enumerated and counted, as before.
A state is marked dead only when it was entered with an empty sleep set, i.e. when every class below it was really explored.
* Files and failure handling are those of `resumable_search`: sealed segments + a head replaced last, fail-closed on corruption/fingerprint/engine.
No learned quantity of any kind is read.
"""
from __future__ import annotations

import hashlib
import json
import shutil
from collections import OrderedDict, deque
from pathlib import Path
from time import perf_counter

from rladpath.evaluation import choke_point_ground_truth as gt
from rladpath.experiment_v2 import resumable_search as rs

ENGINE_VERSION = 'resumable-routes-v4'
SHORTEST_ONLY_ENGINE_VERSION = 'resumable-routes-v3'
PREVIOUS_ENGINE_VERSION = 'resumable-routes-v2'
LEGACY_ENGINE_VERSION = 'resumable-routes-v1'
EQUIVALENCE_CONTRACT = 'representative_routes_v1'
RAW_CONTRACT = 'raw_orderings_v1'
POSITION_KEYS = ('step_count', 'available_action_count', 'dead_end', 'terminated', 'truncated', 'termination_reason', 'reached_target')
SCHEMA = rs.SCHEMA
IDENTITY_FIELDS = rs.IDENTITY_FIELDS


def _digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':')).encode('utf-8')).hexdigest()


def merge_route_bodies(bodies):
    last = bodies[-1]
    return {'slice': last['slice'], 'frames': last['frames'], 'cursor': last['cursor'], 'replay_failures': last['replay_failures'],
            'new_dead': sorted(set().union(*[set(b['new_dead']) for b in bodies])), 'new_raw': [p for b in bodies for p in b['new_raw']],
            'new_entries': [e for b in bodies for e in b['new_entries']], 'expanded': sum(b.get('expanded', 0) for b in bodies)}


class ResumableRoutes:
    def __init__(self, env, directory, *, task, priority_band=None, clock=perf_counter, cancel_check=None, check_every=rs.CHECK_EVERY, on_expand=None,
                 hooks=None, resources=None, selector_version=None, universe_version=None, reduction=None, shortest_depth=None,
                 compact_after=rs.COMPACT_AFTER):
        self.env, self.directory, self.clock = env, Path(directory), clock
        self.compact_after = max(2, int(compact_after))
        self.resumed = (self.directory / 'head.json').is_file()
        existing = rs.read_sealed(self.directory / 'head.json')[0] if self.resumed else None
        if existing is not None:
            version = existing.get('engine_version')
            if version == SHORTEST_ONLY_ENGINE_VERSION:
                raise rs.SearchError('checkpoint_upgrade_required', 'checkpoint shortest-only v3 khong du contract route toi thieu; khong resume am tham')
            if version not in (LEGACY_ENGINE_VERSION, PREVIOUS_ENGINE_VERSION, ENGINE_VERSION):
                raise rs.SearchError('checkpoint_upgrade_required', f'checkpoint d\u00f9ng engine {version}; kh\u00f4ng resume \u00e2m th\u1ea7m')
            self.engine_version = version
            self.mode = 'raw' if version == LEGACY_ENGINE_VERSION else 'representative'
        else:
            self.mode = 'raw' if reduction == 'raw' else 'representative'
            self.engine_version = LEGACY_ENGINE_VERSION if self.mode == 'raw' else ENGINE_VERSION
        self.cancel_check, self.check_every, self.on_expand = cancel_check, max(1, int(check_every)), on_expand
        self.hooks, self.resources = hooks or {}, resources or {}
        self.sliced = env.clone(actions_dict=gt.dependency_slice(env.G, env.actions_dict, env.target_node, goal_mode=env.goal_mode))
        # V3 receives the shortest depth already proved by CandidateAnalysis' search.  Stand-alone callers use a small exact search here.
        # Older checkpoints retain their old enumeration semantics and are never silently reinterpreted.
        self.shortest_depth = (existing.get('shortest_depth') if existing is not None else shortest_depth)
        if self.engine_version == ENGINE_VERSION and self.shortest_depth is None:
            self.shortest_depth = self._find_shortest_depth()
        self.streaming_classes = self.engine_version == ENGINE_VERSION
        self.identity = {'graph_fingerprint': gt.graph_fingerprint(env.G), 'catalog_fingerprint': gt.catalog_fingerprint(env.actions_dict),
                         'parser_version': task.get('parser_version'), 'action_model_version': task.get('action_model_version'),
                         'dataset_id': task.get('dataset_id'), 'entry': env.entry_node, 'target': env.target_node, 'goal_mode': env.goal_mode,
                         'horizon': env.max_steps}
        self.static = {'schema': SCHEMA, 'engine_version': self.engine_version, 'shortest_depth': self.shortest_depth,
                       'selector_version': selector_version, 'universe_version': universe_version,
                       **self.identity, 'task_fingerprint': _digest(self.identity), 'method': 'dfs_minimal_routes', 'direction': 'forward',
                       'priority_band': priority_band, 'termination': rs.termination_analysis(env)}
        self.directory.mkdir(parents=True, exist_ok=True)
        for stale in self.directory.glob('*.tmp'):
            stale.unlink(missing_ok=True)
        self.dead, self.raw, self.entries, self.frames = set(), [], OrderedDict(), []
        self.cursor = self.failures = 0
        if self.resumed:
            self._load()
        else:
            self._fresh()

    # ------------------------------------------------------------------ state
    def _fresh(self):
        self.dead, self.raw, self.entries, self.frames, self.cursor, self.failures = set(), [], OrderedDict(), [], 0, 0
        self.head = {**self.static, 'slice': 0, 'phase': 'enumerating', 'begun': False, 'cumulative_states': 0, 'cumulative_transitions': 0,
                     'cumulative_elapsed_seconds': 0.0, 'committed_slices': [], 'terminal': False, 'status': 'not_started', 'pause_reason': None,
                     'raw_count': 0, 'dead_count': 0, 'cursor': 0, 'kept_routes': 0, 'replay_failures': 0, 'segments': [], 'stack_depth': 0,
                     'shortest_depth': self.shortest_depth}

    def _load(self):
        head, _ = rs.read_sealed(self.directory / 'head.json')
        if head.get('engine_version') != self.static['engine_version'] or head.get('schema') != SCHEMA:
            raise rs.SearchError('checkpoint_upgrade_required', f"checkpoint dùng engine {head.get('engine_version')}; cần nâng cấp, không resume âm thầm")
        differing = [f for f in IDENTITY_FIELDS if head.get(f) != self.identity.get(f)]
        if differing:
            raise rs.SearchError('fingerprint_mismatch', 'checkpoint không khớp dữ liệu hiện tại (' + ', '.join(differing) + ')', differing)
        frames = []
        expected = 1
        for record in head['segments']:
            body, digest = rs.read_sealed(self.directory / record['file'])
            expected = rs.check_segment(body, digest, record, expected)
            self.dead.update(body['new_dead'])
            self.raw.extend(tuple(p) for p in body['new_raw'])
            for entry in body['new_entries']:
                self.entries.setdefault(entry['key'], (tuple(entry['path']), [tuple(s) for s in entry['steps']]))
            frames, self.cursor, self.failures = body['frames'], body['cursor'], body['replay_failures']
        rs.drop_unreferenced(self.directory, head)
        self.head = head
        self.frames = self._restore_frames(frames)

    def _find_shortest_depth(self):
        """Exact finite search used only when no upstream reachability certificate was supplied."""
        root = self.sliced.initial_state()
        queue = deque([(root, 0)])
        seen = {rs.state_key(gt._core(root))}
        while queue:
            state, depth = queue.popleft()
            if depth >= self.env.max_steps:
                continue
            for action_id in self.sliced.get_available_actions(state):
                following, _, terminated, truncated, info = self.sliced.transition(state, action_id, depth)
                if not info['valid_action'] or gt._core(following) == gt._core(state):
                    continue
                if info['reached_target']:
                    return depth + 1
                if terminated or truncated or depth + 1 >= self.env.max_steps:
                    continue
                key = rs.state_key(gt._core(following))
                if key not in seen:
                    seen.add(key)
                    queue.append((following, depth + 1))
        return None

    def _restore_frames(self, data):
        """Rebuild the live stack. Frames are nested, so the deepest path replays once and every shallower frame reads its state on the way."""
        if not data:
            return []
        deepest = max(data, key=lambda f: len(f['path']))['path']
        states = [self.sliced.initial_state()]
        for depth, action_id in enumerate(deepest):
            states.append(self.sliced.transition(states[-1], action_id, depth)[0])
        frames = []
        for f in data:
            state = states[len(f['path'])]
            frames.append({'path': tuple(f['path']), 'state': state, 'depth': len(f['path']), 'key': f['key'], 'here': gt._core(state),
                           'actions': list(self.sliced.get_available_actions(state)), 'i': f['i'], 'found': f['found'],
                           'sleep': frozenset(f.get('sleep', ())), 'explored': list(f.get('explored', ()))})
        return frames

    # ------------------------------------------------------------------ summaries
    def _summary(self, status, **extra):
        h = self.head
        done = h['terminal']
        out = {'status': status, 'slice': h['slice'], 'phase': h['phase'], 'cumulative_states': h['cumulative_states'],
               'cumulative_transitions': h['cumulative_transitions'], 'terminal': done, 'resumable': not done, 'states_in_slice': 0, 'slice_stop': None,
               'raw_paths_so_far': h['raw_count'] if self.mode == 'raw' else None,
               'reduced_paths_so_far': h['kept_routes'] if self.streaming_classes else h['raw_count'],
               'canonical_cursor': h['cursor'], 'route_count': None, 'routes': None, 'routes_complete': False,
               'claims': {'reachable': None, 'routes_complete': False}, 'termination': h['termination']['status'], **self._contract(False, None)}
        if done:
            out.update(self._result())
        out.update(extra)
        return out

    def _contract(self, complete, paths):
        """What the route result is, and is not. The count of ORDERINGS exists only when they were all enumerated (`raw` mode, finished)."""
        representative = self.mode == 'representative'
        return {'equivalence_contract_version': EQUIVALENCE_CONTRACT if representative else RAW_CONTRACT,
                'raw_route_enumeration_complete': bool(complete and not representative),
                'raw_route_count': len(self.raw) if complete and not representative else None,
                'route_coverage': ('representative_complete' if representative else 'raw_complete') if complete else 'partial',
                'representative_route_count': None if paths is None else len(paths), 'representative_routes': paths}

    def _result(self):
        paths = [{'actions': list(path), 'dependency_steps': [list(step) for step in steps]} for path, steps in self.entries.values()]
        status = 'replay_failed' if self.failures else ('complete_reachable' if paths else 'complete_unreachable')
        if self.failures:
            return {'status': status, 'routes': None, 'route_count': None, 'routes_complete': False, 'replay_failures': self.failures,
                    'claims': {'reachable': None, 'routes_complete': False}, **self._contract(False, None)}
        return {'status': status, 'routes': paths, 'route_count': len(paths), 'routes_complete': True,
                'raw_path_count': len(self.raw) if self.mode == 'raw' else None,
                'reduced_path_count': len(self.entries) if self.streaming_classes else len(self.raw), 'replay_failures': 0,
                **self._contract(True, paths),
                'slice_action_count': len(self.sliced.actions_dict), 'counters': {'expanded': self.head['cumulative_states'], 'transitions': self.head['cumulative_transitions']},
                'identity': {**{k: self.identity[k] for k in ('graph_fingerprint', 'catalog_fingerprint', 'entry', 'target', 'goal_mode')},
                             'horizon': int(self.identity['horizon'])},
                'minimality': {'proven': True,
                               'method': 'subsequence_check',
                               'scope': 'each returned route'},
                'claims': {'reachable': bool(paths), 'routes_complete': True}}

    def _resource_error(self, code):
        done = bool(self.head['committed_slices'])
        return self._summary('resource_error', code=code, action=rs.ERROR_ACTION[code], resumable=True, terminal=False,
                             last_valid_checkpoint=({'slice': self.head['slice'], 'cumulative_states': self.head['cumulative_states']} if done else None))

    def _has_room(self, needed):
        probe = self.resources.get('free_bytes')
        try:
            free = probe() if probe else shutil.disk_usage(self.directory).free
        except OSError:
            return True
        return free >= needed

    def _memory_ok(self):
        fraction = self.resources.get('available_memory_fraction', rs.available_memory_fraction)()
        return fraction is None or fraction >= rs.MIN_MEMORY_FRACTION

    # ------------------------------------------------------------------ one slice
    def run_slice(self, max_states, max_seconds):
        if self.head['terminal']:
            return self._summary(self.head['status'])
        if not self._has_room(rs.MIN_FREE_BYTES):
            return self._resource_error('insufficient_disk')
        if not self._memory_ok():
            return self._resource_error('memory_pressure')
        if self.cancel_check and self.cancel_check():
            return self._summary('cancelled_by_user', resumable=True)
        started = self.clock()
        units, transitions, stop, new_dead, new_raw, new_entries = 0, 0, None, [], [], []
        if self.head['phase'] == 'enumerating':
            units, transitions, stop = self._enumerate(max_states, max_seconds, started, new_dead, new_raw, new_entries)
        if self.head['phase'] == 'canonical' and stop is None:
            units += self._canonicalise(max_states - units if max_states > units else 1, max_seconds, started, new_entries)
            stop = None if self.head['phase'] == 'done' else 'max_states_or_seconds'
        elif self.head['phase'] == 'canonical':
            pass
        if units == 0 and not new_dead and not new_raw and not new_entries and self.head['phase'] != 'done' and stop == 'cancelled':
            return self._summary('cancelled_by_user', resumable=True)
        failed = self._commit(units, transitions, self.clock() - started, new_dead, new_raw, new_entries, stop)
        if failed is not None:
            return failed
        status = self.head['status']
        return self._summary('cancelled_by_user' if stop == 'cancelled' else status, states_in_slice=units, slice_stop=stop)

    def _enumerate(self, max_states, max_seconds, started, new_dead, new_raw, new_entries):
        expanded = transitions = tick = 0
        stop = None
        if not self.head['begun']:
            root = self.sliced.initial_state()
            self.frames = [self._frame((), root, 0)]
            self.head = {**self.head, 'begun': True}
            expanded += 1
            if self.on_expand:
                self.on_expand(self.frames[0]['key'])
        while self.frames:
            if expanded >= max_states:
                stop = 'max_states'
                break
            if expanded and self.clock() - started >= max_seconds:
                stop = 'max_seconds'
                break
            tick += 1
            if tick % self.check_every == 0 and self.cancel_check and self.cancel_check():
                stop = 'cancelled'
                break
            top = self.frames[-1]
            if top['i'] >= len(top['actions']):
                self.frames.pop()
                if not top['found'] and not top['sleep']:               # a frame entered with a sleep set did not explore every class below it
                    self.dead.add(top['key'])
                    new_dead.append(top['key'])
                if self.frames:
                    self.frames[-1]['found'] = self.frames[-1]['found'] or top['found']
                continue
            action_id = top['actions'][top['i']]
            top['i'] += 1
            if action_id in top['sleep']:
                continue                                                # an ordering that an earlier sibling already covers
            transitions += 1
            following, _, terminated, truncated, info = self._successor(top, action_id)
            if not info['valid_action'] or gt._core(following) == top['here']:
                continue
            if info['reached_target']:
                path = top['path'] + (action_id,)
                if self.streaming_classes:
                    self._canonical_entry(path, new_entries, check_minimal=True)
                else:
                    self.raw.append(path)
                    new_raw.append(list(path))
                top['found'] = True
                top['explored'].append(action_id)
            elif not (terminated or truncated) and top['depth'] + 1 < self.env.max_steps:
                asleep = self._child_sleep(top, action_id) if self.mode == 'representative' else frozenset()
                top['explored'].append(action_id)
                child = self._frame(top['path'] + (action_id,), following, top['depth'] + 1, sleep=asleep)
                if child['key'] in self.dead:
                    continue
                expanded += 1
                if self.on_expand:
                    self.on_expand(child['key'])
                self.frames.append(child)
            else:
                top['explored'].append(action_id)
        if not self.frames:
            if self.streaming_classes:
                self.head = {**self.head, 'phase': 'done'}
            else:
                self.head = {**self.head, 'phase': 'canonical'}
                self._sorted = sorted(self.raw)
        return expanded, transitions, stop

    def _frame(self, path, state, depth, sleep=frozenset()):
        return {'path': path, 'state': state, 'depth': depth, 'key': f'{rs.state_key(gt._core(state))}:{depth}', 'here': gt._core(state),
                'actions': list(self.sliced.get_available_actions(state)), 'i': 0, 'found': False, 'sleep': frozenset(sleep), 'explored': []}

    # ------------------------------------------------------------------ equivalence of orderings
    def _successor(self, frame, action_id):
        """The transition of `action_id` from the frame's state, computed once per frame (an independence test asks for it many times)."""
        cache = frame.setdefault('succ', {})
        if action_id not in cache:
            cache[action_id] = self.sliced.transition(frame['state'], action_id, frame['depth'])
        return cache[action_id]

    def _child_sleep(self, frame, action_id):
        """Actions that stay asleep below `action_id`: those already covered at this state (asleep or explored earlier) that commute with it."""
        return frozenset(b for b in sorted(frame['sleep'] | set(frame['explored'])) if self._independent(frame, b, action_id))

    def _dependencies(self, action_id, state):
        return tuple(c['key'] for c in gt._step_dependencies(self.env.G, self.env.actions_dict[action_id], state))

    def _independent(self, frame, b, a):
        memo = frame.setdefault('independent', {})
        if (b, a) not in memo:
            memo[(b, a)] = self._commute(frame, b, a)
        return memo[(b, a)]

    def _commute(self, frame, b, a):
        """True only if taking `a` then `b` and taking `b` then `a` from this state are indistinguishable in everything the analysis reads."""
        if a == b or a not in frame['actions'] or b not in frame['actions'] or frame['depth'] + 1 >= self.env.max_steps:
            return False
        state, depth = frame['state'], frame['depth']
        try:
            sa, _, a_done, a_cut, a_info = self._successor(frame, a)
            sb, _, b_done, b_cut, b_info = self._successor(frame, b)
            if not (a_info['valid_action'] and b_info['valid_action']) or a_info['reached_target'] or b_info['reached_target']:
                return False
            if a_done or a_cut or b_done or b_cut or gt._core(sa) == frame['here'] or gt._core(sb) == frame['here']:
                return False
            sab, _, ab_done, ab_cut, ab_info = self.sliced.transition(sa, b, depth + 1)
            sba, _, ba_done, ba_cut, ba_info = self.sliced.transition(sb, a, depth + 1)
        except ValueError:
            return False
        if not (ab_info['valid_action'] and ba_info['valid_action']) or gt._core(sab) != gt._core(sba):
            return False
        if (ab_done, ab_cut, ab_info['reached_target']) != (ba_done, ba_cut, ba_info['reached_target']):
            return False
        if ab_info['dead_end'] != ba_info['dead_end'] or ab_info['available_action_count'] != ba_info['available_action_count']:
            return False
        if self._observable(a_info) != self._observable(ba_info) or self._observable(b_info) != self._observable(ab_info):
            return False                                            # the same action must cost, risk and report the same whichever step it is
        return self._dependencies(a, state) == self._dependencies(a, sb) and self._dependencies(b, state) == self._dependencies(b, sa)

    @staticmethod
    def _observable(info):
        """Everything a transition reports about the action itself (its cost and risk included); only the position in the sequence is left out."""
        return {k: v for k, v in info.items() if k not in POSITION_KEYS}

    def _canonicalise(self, budget, max_seconds, started, new_entries):
        """The enumerator's `_canonical_paths`, one raw path at a time; the cursor is committed with the slice."""
        sorted_raw = getattr(self, '_sorted', None) or sorted(self.raw)
        done = 0
        while self.cursor < len(sorted_raw):
            if done and (done >= budget or self.clock() - started >= max_seconds):
                return done
            path = sorted_raw[self.cursor]
            self.cursor += 1
            done += 1
            self._canonical_entry(path, new_entries, check_minimal=True)
        self.head = {**self.head, 'phase': 'done'}
        return done

    def _canonical_entry(self, path, new_entries, check_minimal=False):
        """Replay one shortest representative and persist only its equivalence class."""
        state, steps = self.env.initial_state(), []
        try:
            for depth, action_id in enumerate(path):
                action = self.env.actions_dict[action_id]
                steps.append(tuple(c['key'] for c in gt._step_dependencies(self.env.G, action, state)))
                state, _, _, _, info = self.env.transition(state, action_id, depth)
                if not info['valid_action']:
                    raise ValueError('invalid action')
            ok = self.env.is_goal(state)
        except (KeyError, ValueError):
            ok = False
        if not ok:
            self.failures += 1
            return False
        if check_minimal and not gt.is_subsequence_minimal(self.env, path, None):
            return False
        steps.append(tuple(c['key'] for c in gt._goal_dependencies(self.env, state)))
        signature = sorted([self.env.actions_dict[a]['type'], list(step)] for a, step in zip(path, steps))
        key = _digest([signature, list(steps[-1])])
        if key in self.entries:
            return False
        self.entries[key] = (tuple(path), [tuple(s) for s in steps])
        new_entries.append({'key': key, 'path': list(path), 'steps': [list(s) for s in steps]})
        return True

    def _commit(self, units, transitions, elapsed, new_dead, new_raw, new_entries, stop):
        number = self.head['slice'] + 1
        segment = {'slice': number, 'frames': [{'path': list(f['path']), 'i': f['i'], 'found': f['found'], 'key': f['key'],
                                                **({'sleep': sorted(f['sleep']), 'explored': list(f['explored'])} if self.mode == 'representative' else {})}
                                               for f in self.frames],
                   'new_dead': sorted(new_dead), 'new_raw': new_raw, 'new_entries': new_entries, 'cursor': self.cursor, 'replay_failures': self.failures,
                   'expanded': units}
        if not self._has_room(rs.MIN_FREE_BYTES + len(rs._canonical(segment)) * 3):
            self._reload()
            return self._resource_error('insufficient_disk')
        name = f'slice_{number:06d}.json'
        terminal = self.head['phase'] == 'done'
        try:
            rs.write_sealed(self.directory / name, segment)
            head = {**self.head, 'slice': number, 'cumulative_states': self.head['cumulative_states'] + units,
                    'cumulative_transitions': self.head['cumulative_transitions'] + transitions,
                    'cumulative_elapsed_seconds': round(self.head['cumulative_elapsed_seconds'] + elapsed, 6),
                    'committed_slices': self.head['committed_slices'] + [number], 'terminal': terminal,
                    'status': ('replay_failed' if self.failures else 'complete_reachable' if self.entries else 'complete_unreachable') if terminal
                    else 'paused_for_next_slice', 'pause_reason': None if terminal else (stop or 'slice_complete'), 'raw_count': len(self.raw),
                    'dead_count': len(self.dead), 'cursor': self.cursor, 'kept_routes': len(self.entries), 'replay_failures': self.failures,
                    'stack_depth': len(self.frames), 'shortest_depth': self.shortest_depth,
                    'segments': self.head['segments'] + [{'file': name, 'sha256': rs.body_digest(segment)}]}
            if self.hooks.get('before_head_replace'):
                self.hooks['before_head_replace']()
            rs.write_sealed(self.directory / 'head.json', head, after_replace=self.hooks.get('after_head_replace'))
        except OSError:
            self._reload()
            return self._resource_error('checkpoint_write_failed')
        self.head = head
        if len(head['segments']) >= self.compact_after:
            self._compact()
        return None

    def _compact(self):
        try:
            folded = rs.compact_segments(self.directory, self.head, merge_route_bodies, self.hooks)
        except (OSError, rs.SearchError):
            return
        if folded is not None:
            self.head = folded

    def _reload(self):
        self.dead, self.raw, self.entries, self.frames, self.cursor, self.failures = set(), [], OrderedDict(), [], 0, 0
        if (self.directory / 'head.json').is_file():
            self._load()
        else:
            self._fresh()

    def run(self, max_states, max_seconds, max_slices=None):
        taken, outcome = 0, self._summary(self.head['status'])
        while not self.head['terminal'] and (max_slices is None or taken < max_slices):
            outcome = self.run_slice(max_states, max_seconds)
            taken += 1
            if outcome['status'] != 'paused_for_next_slice':
                return outcome
        return outcome
