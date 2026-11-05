"""Continuous exact reachability search: a limit is the size of ONE slice, never a ceiling.

A layer-by-layer search over the action model's states, written as a resumable state machine. After every slice the frontier (open set),
the visited set (closed + queued state identities), the cumulative counters and the witness are committed to disk; the next slice starts
from that frontier. It never searches again from the initial state.

* State identity: the sorted controlled principals, sorted added memberships and sorted obtained tickets, hashed (sha256, first 128 bits).
  Two states with the same identity have the same available actions and the same future, so the first (shallowest) arrival dominates.
* A frontier entry is stored as its action sequence. On restore the state is rebuilt by replaying that sequence through the same
  deterministic transition function, so no object is ever deserialised and no memory address enters a file.
* `complete_unreachable` only when the frontier is exhausted. `max_states`/`max_seconds` of a slice only end the slice.
* Termination: every path has at most `horizon` actions, the action set is finite, transitions are deterministic and a state is queued at
  most once, so the search is finite. `termination_analysis` records that per goal mode; an unrecognised goal mode is reported as
  `termination_not_proven` and still runs, slice by slice.
* Files (all sealed with a sha256 and written temp -> flush/fsync -> atomic replace): `slice_NNNNNN.json` (frontier snapshot + the state
  identities first seen in that slice) and `head.json` (identity, counters, witness, the list of committed segments). The head is replaced
  only after its segment exists, so a crash before the replace keeps the previous checkpoint and a crash after it keeps the new one.
No learned quantity of any kind is read.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import sys
from collections import deque
from pathlib import Path
from time import perf_counter

from rladpath.evaluation import choke_point_ground_truth as gt

ENGINE_VERSION = 'resumable-layered-v1'
SCHEMA = 'rladpath-search-checkpoint-v1'
METHOD, DIRECTION = 'layered_frontier', 'forward'
MIN_FREE_BYTES = 64 * 1024 * 1024
MIN_MEMORY_FRACTION = 0.05
CHECK_EVERY = 256
COMPACT_AFTER = 16      # committed segments after which they are folded into one snapshot segment
IDENTITY_FIELDS = ('graph_fingerprint', 'catalog_fingerprint', 'parser_version', 'action_model_version', 'dataset_id', 'entry', 'target',
                   'goal_mode', 'horizon')
ERROR_ACTION = {
    'insufficient_disk': 'Giải phóng dung lượng đĩa rồi tiếp tục; checkpoint cuối vẫn hợp lệ và sẽ được dùng.',
    'memory_pressure': 'Giải phóng bộ nhớ (đóng ứng dụng khác) rồi tiếp tục; checkpoint cuối vẫn hợp lệ.',
    'checkpoint_write_failed': 'Kiểm tra quyền ghi và dung lượng thư mục run rồi tiếp tục; checkpoint cũ không bị thay.'}


class SearchError(Exception):
    """The checkpoint cannot be trusted or used. `code`: checkpoint_corrupt | fingerprint_mismatch | checkpoint_upgrade_required |
    unsupported_state_serialization. Raised (fail closed); the files on disk are left untouched."""

    def __init__(self, code, message, fields=None):
        super().__init__(message)
        self.code, self.fields = code, list(fields or [])


# ------------------------------------------------------------------------------------- sealed files


def _canonical(body):
    return json.dumps(body, sort_keys=True, ensure_ascii=False, separators=(',', ':'))


def body_digest(body):
    return hashlib.sha256(_canonical(body).encode('utf-8')).hexdigest()


def write_sealed(path, body, before_replace=None, after_replace=None):
    path = Path(path)
    payload = _canonical({'schema': SCHEMA, 'sha256': body_digest(body), 'body': body})
    temporary = path.with_name(path.name + '.tmp')
    with open(temporary, 'w', encoding='utf-8') as handle:
        handle.write(payload)
        handle.flush()
        os.fsync(handle.fileno())
    if before_replace is not None:
        before_replace()
    os.replace(temporary, path)
    if after_replace is not None:
        after_replace()
    return len(payload)


def read_sealed(path):
    path = Path(path)
    try:
        raw = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError) as error:
        raise SearchError('checkpoint_corrupt', f'checkpoint không đọc được: {path.name}') from error
    body = raw.get('body') if isinstance(raw, dict) else None
    if not isinstance(body, dict) or raw.get('schema') != SCHEMA or raw.get('sha256') != body_digest(body):
        raise SearchError('checkpoint_corrupt', f'checkpoint sai schema hoặc checksum: {path.name}')
    return body, raw['sha256']


# ------------------------------------------------------------------------------------- segments: reading, folding, cleaning


def check_segment(body, digest, record, expected_first):
    """A segment must be the one the head names (checksum) and must continue the slice numbering. A snapshot folds slices `covers = [first, last]`; a plain
    segment covers exactly its own slice (older heads carry no `covers`). Returns the slice number the next segment must start at."""
    first, last = record.get('covers') or [expected_first, expected_first]
    if digest != record['sha256'] or first != expected_first or body.get('slice') != last:
        raise SearchError('checkpoint_corrupt', f"đoạn {record['file']} không khớp head")
    return last + 1


def drop_unreferenced(directory, head):
    """Segment files the head does not name were never committed (a crash before the head was replaced) or were already folded into a snapshot (a crash after);
    either way nothing reads them."""
    keep = {record['file'] for record in head.get('segments', [])}
    for pattern in ('slice_*.json', 'snap_*.json'):
        for path in Path(directory).glob(pattern):
            if path.name not in keep:
                path.unlink(missing_ok=True)


def compact_segments(directory, head, merge, hooks=None):
    """Fold every committed segment into ONE snapshot segment. Order: write the snapshot, replace the head so it names only the snapshot, and only then delete the
    folded segments. The previous head and its segments stay valid until the replace; a crash after it leaves the new head valid. Returns the new head or None."""
    directory, hooks = Path(directory), hooks or {}
    records = head['segments']
    if len(records) < 2:
        return None
    bodies, expected = [], 1
    for record in records:
        body, digest = read_sealed(directory / record['file'])
        expected = check_segment(body, digest, record, expected)
        bodies.append(body)
    merged = merge(bodies)
    merged['slice'] = bodies[-1]['slice']
    name = f"snap_{merged['slice']:06d}.json"
    write_sealed(directory / name, merged)
    new_head = {**head, 'segments': [{'file': name, 'sha256': body_digest(merged), 'covers': [1, merged['slice']]}]}
    if hooks.get('before_compact_replace'):
        hooks['before_compact_replace']()
    write_sealed(directory / 'head.json', new_head, after_replace=hooks.get('after_compact_replace'))
    for record in records:
        (directory / record['file']).unlink(missing_ok=True)
    return new_head


def merge_search_bodies(bodies):
    last = bodies[-1]
    return {'slice': last['slice'], 'frontier': last['frontier'], 'depth_of_frontier': last['depth_of_frontier'],
            'new_visited': sorted(set().union(*[set(b['new_visited']) for b in bodies])), 'expanded': sum(b.get('expanded', 0) for b in bodies)}


# ------------------------------------------------------------------------------------- state identity and termination


def state_key(core):
    """Deterministic identity of a state core: sorted components, hashed. Anything that is not a collection of strings (or string
    tuples) is refused rather than guessed at."""
    parts = []
    for component in core:
        if not isinstance(component, (frozenset, set, tuple, list)):
            raise SearchError('unsupported_state_serialization', f'thành phần trạng thái không tuần tự hóa được: {type(component).__name__}')
        items = []
        for item in component:
            if isinstance(item, str):
                items.append(item)
            elif isinstance(item, (tuple, list)) and all(isinstance(x, str) for x in item):
                items.append(list(item))
            else:
                raise SearchError('unsupported_state_serialization', f'phần tử trạng thái không tuần tự hóa được: {type(item).__name__}')
        parts.append(sorted(items, key=lambda x: _canonical(x)))
    return hashlib.sha256(_canonical(parts).encode('utf-8')).hexdigest()[:32]


def termination_analysis(env):
    horizon, mode = getattr(env, 'max_steps', None), getattr(env, 'goal_mode', None)
    proven = isinstance(horizon, int) and horizon >= 1 and mode in getattr(env, 'GOAL_MODES', ())
    return {'status': 'termination_proven' if proven else 'termination_not_proven', 'goal_mode': mode, 'horizon': horizon,
            'basis': ('finite horizon: a path has at most `horizon` actions, the action set is finite, transitions are deterministic and a '
                      'state identity is queued at most once' if proven else
                      'goal mode or horizon not covered by the finite-horizon argument; the search still runs slice by slice'),
            'state_identity': 'sha256[:128 bits] of sorted controlled_principals, sorted added_memberships, sorted obtained_tickets',
            'deterministic_transitions': True, 'monotone_state': True,
            'cycle_handling': 'visited set keyed by state identity; a repeated state is never queued again'}


# ------------------------------------------------------------------------------------- resources


def available_memory_fraction():
    """Free physical memory / total, without any dependency; None when the platform gives no reliable answer."""
    try:
        if sys.platform == 'win32':
            import ctypes

            class Status(ctypes.Structure):
                _fields_ = [('length', ctypes.c_ulong), ('load', ctypes.c_ulong), ('total', ctypes.c_ulonglong),
                            ('avail', ctypes.c_ulonglong), ('tpf', ctypes.c_ulonglong), ('apf', ctypes.c_ulonglong),
                            ('tv', ctypes.c_ulonglong), ('av', ctypes.c_ulonglong), ('ext', ctypes.c_ulonglong)]
            status = Status()
            status.length = ctypes.sizeof(Status)
            if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
                return None
            return status.avail / status.total if status.total else None
        values = {}
        with open('/proc/meminfo', encoding='utf-8') as handle:
            for line in handle:
                key, _, rest = line.partition(':')
                values[key] = int(rest.split()[0])
        return values['MemAvailable'] / values['MemTotal']
    except Exception:  # noqa: BLE001 - an unreadable probe is "unknown", never "pressure"
        return None


class ResumableSearch:
    def __init__(self, env, directory, *, task, priority_band=None, clock=perf_counter, cancel_check=None, check_every=CHECK_EVERY,
                 on_expand=None, hooks=None, resources=None, selector_version=None, universe_version=None, watch=None, use_slice=True,
                 compact_after=COMPACT_AFTER):
        self.env, self.directory, self.clock = env, Path(directory), clock
        self.compact_after = max(2, int(compact_after))
        self.cancel_check, self.check_every, self.on_expand = cancel_check, max(1, int(check_every)), on_expand
        self.hooks, self.resources = hooks or {}, resources or {}
        # `watch` ({target: horizon}) turns the search into a SHARED traversal: no goal ends it; the first depth at which each watched principal becomes
        # controlled is recorded instead. It is then used with `use_slice=False` over a catalogue the caller has filtered.
        self.watch = dict(watch or {})
        self.found = {}
        self.sliced = (env.clone(actions_dict=gt.dependency_slice(env.G, env.actions_dict, env.target_node, goal_mode=env.goal_mode)) if use_slice
                       else env.clone())
        self.identity = {'graph_fingerprint': gt.graph_fingerprint(env.G), 'catalog_fingerprint': gt.catalog_fingerprint(env.actions_dict),
                         'parser_version': task.get('parser_version'), 'action_model_version': task.get('action_model_version'),
                         'dataset_id': task.get('dataset_id'), 'entry': env.entry_node, 'target': env.target_node,
                         'goal_mode': env.goal_mode, 'horizon': env.max_steps}
        self.static = {'schema': SCHEMA, 'engine_version': ENGINE_VERSION, 'selector_version': selector_version, 'universe_version': universe_version,
                       **self.identity, 'task_fingerprint': hashlib.sha256(_canonical(self.identity).encode()).hexdigest(),
                       'method': METHOD, 'direction': DIRECTION, 'priority_band': priority_band, 'termination': termination_analysis(env),
                       'watch': sorted([t, h] for t, h in self.watch.items()), 'sliced': bool(use_slice)}
        self.directory.mkdir(parents=True, exist_ok=True)
        for stale in self.directory.glob('*.tmp'):  # a write that never reached its replace is not a checkpoint
            stale.unlink(missing_ok=True)
        self.visited, self.frontier = set(), deque()
        self.resumed = (self.directory / 'head.json').is_file()
        if self.resumed:
            self._load()
        else:
            self.head = {**self.static, 'slice': 0, 'frontier_size': 1, 'visited_count': 1, 'cumulative_states': 0, 'cumulative_transitions': 0,
                         'cumulative_elapsed_seconds': 0.0, 'committed_slices': [], 'witness': None, 'terminal': False, 'status': 'not_started',
                         'pause_reason': None, 'segments': []}
            initial = self.sliced.initial_state()
            self.visited.add(state_key(gt._core(initial)))
            self.frontier.append(((), initial))

    # ------------------------------------------------------------------ restore
    def _load(self):
        head, _ = read_sealed(self.directory / 'head.json')
        if head.get('engine_version') != ENGINE_VERSION or head.get('schema') != SCHEMA:
            raise SearchError('checkpoint_upgrade_required',
                              f"checkpoint dùng engine {head.get('engine_version')}; cần nâng cấp, không resume âm thầm bằng {ENGINE_VERSION}")
        differing = [field for field in IDENTITY_FIELDS if head.get(field) != self.identity.get(field)]
        if head.get('watch', []) != self.static['watch']:
            differing.append('watch')
        if head.get('sliced', True) != self.static['sliced']:
            differing.append('sliced')
        if differing:
            raise SearchError('fingerprint_mismatch', 'checkpoint không khớp dữ liệu hiện tại (' + ', '.join(differing) + ')', differing)
        frontier_paths, expected = [], 1
        for record in head['segments']:
            body, digest = read_sealed(self.directory / record['file'])
            expected = check_segment(body, digest, record, expected)
            self.visited.update(body['new_visited'])
            frontier_paths = body['frontier']
        drop_unreferenced(self.directory, head)
        self.head = head
        self.found = {t: d for t, d in head.get('watch_found', {}).items()}
        if head['segments']:
            for path, state in self._restore(frontier_paths):
                self.frontier.append((path, state))
        else:
            initial = self.sliced.initial_state()
            self.visited.add(state_key(gt._core(initial)))
            self.frontier.append(((), initial))

    def _restore(self, paths):
        """Rebuild the state of every frontier entry by replaying its action sequence. Layer-by-layer frontier entries share long prefixes,
        so each prefix is replayed once (transient cache) instead of once per entry."""
        cache = {(): self.sliced.initial_state()}
        restored = []
        for path in paths:
            path = tuple(path)
            known = len(path)
            while path[:known] not in cache:
                known -= 1
            state = cache[path[:known]]
            for depth in range(known, len(path)):
                state = self.sliced.transition(state, path[depth], depth)[0]
                cache[path[:depth + 1]] = state
            restored.append((path, state))
        return restored

    # ------------------------------------------------------------------ one slice
    def _claims(self):
        status = self.head['status']
        return {'reachable': True if status == 'complete_reachable' else False if status == 'complete_unreachable' else None,
                'search_complete': status in ('complete_reachable', 'complete_unreachable')}

    def _summary(self, status, **extra):
        head = self.head
        return {'status': status, 'slice': head['slice'], 'cumulative_states': head['cumulative_states'],
                'cumulative_transitions': head['cumulative_transitions'], 'frontier_size': head['frontier_size'], 'visited_count': head['visited_count'],
                'terminal': head['terminal'], 'claims': self._claims(), 'route': head['witness'], 'states_in_slice': 0, 'slice_stop': None,
                'resumable': not head['terminal'], 'termination': head['termination']['status'], **extra}

    def _resource_error(self, code):
        done = bool(self.head['committed_slices'])
        return self._summary('resource_error', code=code, action=ERROR_ACTION[code], claims={'reachable': None, 'search_complete': False},
                             resumable=True, terminal=False,
                             last_valid_checkpoint=({'slice': self.head['slice'], 'cumulative_states': self.head['cumulative_states'],
                                                     'status': self.head['status']} if done else None),
                             committed={'slices': list(self.head['committed_slices'])})

    def _free_bytes(self, needed):
        probe = self.resources.get('free_bytes')
        try:
            free = probe() if probe else shutil.disk_usage(self.directory).free
        except OSError:
            return True
        return free >= needed

    def _memory_ok(self):
        probe = self.resources.get('available_memory_fraction', available_memory_fraction)
        fraction = probe()
        return fraction is None or fraction >= MIN_MEMORY_FRACTION

    def run_slice(self, max_states, max_seconds):
        if self.head['terminal']:
            return self._summary(self.head['status'])
        if not self._free_bytes(MIN_FREE_BYTES):
            return self._resource_error('insufficient_disk')
        if not self._memory_ok():
            return self._resource_error('memory_pressure')
        if self.cancel_check and self.cancel_check():
            return self._summary('cancelled_by_user', resumable=True, claims={'reachable': None, 'search_complete': False})
        started, expanded, transitions = self.clock(), 0, 0
        goal, stop, new_visited = None, None, []
        while self.frontier and goal is None:
            if expanded >= max_states:
                stop = 'max_states'
                break
            if expanded and self.clock() - started >= max_seconds:
                stop = 'max_seconds'
                break
            if expanded and expanded % self.check_every == 0 and self.cancel_check and self.cancel_check():
                stop = 'cancelled'
                break
            path, state = self.frontier.popleft()
            depth = len(path)
            here = gt._core(state)
            expanded += 1
            if self.on_expand is not None:
                self.on_expand(state_key(here))
            for action_id in self.sliced.get_available_actions(state):
                transitions += 1
                following, _, terminated, truncated, info = self.sliced.transition(state, action_id, depth)
                if not info['valid_action'] or gt._core(following) == here:
                    continue
                if self.watch:
                    for principal in getattr(following, 'controlled_principals', ()):
                        if principal in self.watch and principal not in self.found and principal not in state.controlled_principals:
                            self.found[principal] = depth + 1
                if info['reached_target']:
                    goal = path + (action_id,)
                    break
                if not (terminated or truncated) and depth + 1 < self.env.max_steps:
                    key = state_key(gt._core(following))
                    if key not in self.visited:
                        self.visited.add(key)
                        new_visited.append(key)
                        self.frontier.append((path + (action_id,), following))
        elapsed = self.clock() - started
        if expanded == 0 and goal is None and self.frontier:
            return self._summary('cancelled_by_user' if stop == 'cancelled' else 'paused_for_next_slice', slice_stop=stop)
        witness = None
        if goal is not None:
            replay = self._verify(goal)
            if not replay:
                return self._summary('replay_failed', claims={'reachable': None, 'search_complete': False}, resumable=False)
            witness = {'actions': list(goal), 'replay_valid': True, 'minimality_proven': False, 'hops': len(goal),
                       'note': 'tuyến đã replay trên môi trường đầy đủ; chưa chứng minh tối thiểu'}
            status = 'complete_reachable'
        elif not self.frontier:
            status = 'complete_unreachable'
        else:
            status = 'paused_for_next_slice'
        outcome = self._commit(status, stop, witness, expanded, transitions, elapsed, new_visited)
        if outcome is not None:
            return outcome
        return self._summary('cancelled_by_user' if stop == 'cancelled' else status, states_in_slice=expanded, slice_stop=stop,
                             resumable=not self.head['terminal'])

    def _verify(self, actions):
        try:
            return bool(gt._succeeds(self.env, list(actions)))
        except (KeyError, ValueError):
            return False

    def _commit(self, status, stop, witness, expanded, transitions, elapsed, new_visited):
        """Segment first, head second. Returns a resource-error summary when the checkpoint could not be written (nothing changes then)."""
        number = self.head['slice'] + 1
        segment = {'slice': number, 'frontier': [list(path) for path, _ in self.frontier], 'depth_of_frontier': [len(path) for path, _ in self.frontier],
                   'new_visited': sorted(new_visited), 'expanded': expanded}
        estimate = len(_canonical(segment)) * 3
        if not self._free_bytes(MIN_FREE_BYTES + estimate):
            self._rollback(new_visited)
            return self._resource_error('insufficient_disk')
        name = f'slice_{number:06d}.json'
        terminal = status in ('complete_reachable', 'complete_unreachable')
        try:
            write_sealed(self.directory / name, segment)
            record = {'file': name, 'sha256': body_digest(segment)}
            head = {**self.head, 'slice': number, 'frontier_size': len(self.frontier), 'visited_count': len(self.visited),
                    'cumulative_states': self.head['cumulative_states'] + expanded,
                    'cumulative_transitions': self.head['cumulative_transitions'] + transitions,
                    'cumulative_elapsed_seconds': round(self.head['cumulative_elapsed_seconds'] + elapsed, 6),
                    'committed_slices': self.head['committed_slices'] + [number], 'witness': witness, 'terminal': terminal, 'status': status,
                    'pause_reason': None if terminal else (stop or 'slice_complete'), 'segments': self.head['segments'] + [record],
                    'watch_found': dict(self.found)}
            if self.hooks.get('before_head_replace'):
                self.hooks['before_head_replace']()
            write_sealed(self.directory / 'head.json', head, after_replace=self.hooks.get('after_head_replace'))
        except OSError:
            self._rollback(new_visited)
            return self._resource_error('checkpoint_write_failed')
        self.head = head
        if len(head['segments']) >= self.compact_after:
            self._compact()
        return None

    def _compact(self):
        """Best effort: a failure here leaves the committed checkpoint exactly as it was."""
        try:
            folded = compact_segments(self.directory, self.head, merge_search_bodies, self.hooks)
        except (OSError, SearchError):
            return
        if folded is not None:
            self.head = folded

    def _rollback(self, new_visited):
        """The slice never committed: forget its work in memory by reloading the last valid checkpoint (or the initial state)."""
        self.visited, self.frontier = set(), deque()
        if (self.directory / 'head.json').is_file():
            self._load()
        else:
            initial = self.sliced.initial_state()
            self.visited.add(state_key(gt._core(initial)))
            self.frontier.append(((), initial))

    def frontier_min_depth(self):
        """The shallowest depth still to be expanded (the frontier is layer-by-layer), or None when the frontier is empty."""
        return len(self.frontier[0][0]) if self.frontier else None

    def run(self, max_states, max_seconds, max_slices=None):
        """Slices until a terminal, a cancel, a resource error, or `max_slices` (a session bound, never a verdict)."""
        taken, outcome = 0, self._summary(self.head['status'])
        while not self.head['terminal'] and (max_slices is None or taken < max_slices):
            outcome = self.run_slice(max_states, max_seconds)
            taken += 1
            if outcome['status'] != 'paused_for_next_slice':
                return outcome
        return outcome
