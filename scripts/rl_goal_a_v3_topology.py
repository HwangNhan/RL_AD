"""Fail-closed per-entry topology audit, independent of probability manifests."""
from __future__ import annotations

import json
import os
from pathlib import Path
import time

import psutil

from rl_goal_a_v3_memory import structural_closure_bounded_cache
from rladpath.env.goal_a_v3.model import V3Base
from rladpath.env.goal_a_v3.reachability import bounded_shortest_distance


def compute_topology(facts, entry, target, cap, phase=lambda *args, **kwargs: None):
    full = V3Base(facts, entry, target, cap, sliced=False)
    sliced = V3Base(facts, entry, target, cap, sliced=True)
    phase('bounded_dstar_full')
    full_d, full_states = bounded_shortest_distance(full, cap)
    phase('bounded_dstar_sliced', full_states=full_states)
    sliced_d, sliced_states = bounded_shortest_distance(sliced, cap)
    if full_d != sliced_d:
        raise RuntimeError('full/sliced shortest distance differs')
    if full_d is not None:
        return {'d_star': full_d, 'structurally_reachable': True, 'proof': 'bounded_successful_path',
                'full_states': full_states, 'sliced_states': sliced_states}
    phase('structural_closure_full', full_states=full_states, sliced_states=sliced_states)
    full_reach = structural_closure_bounded_cache(full)
    phase('structural_closure_sliced', full_effects=full_reach.effects_added)
    sliced_reach = structural_closure_bounded_cache(sliced)
    if full_reach.reachable != sliced_reach.reachable:
        raise RuntimeError('full/sliced structural reachability differs')
    return {'d_star': None, 'structurally_reachable': full_reach.reachable, 'proof': 'structural_closure',
            'full_states': full_states, 'sliced_states': sliced_states}


def cached_topology(cache_dir, entry_id, fingerprint, compute, timeout=4 * 3600):
    """Serialize first computation per entry; subsequent manifests reuse it."""
    if not str(entry_id).isdigit():
        raise ValueError('invalid entry ID')
    cache_dir = Path(cache_dir)
    cache_dir.mkdir(parents=True, exist_ok=True)
    path = cache_dir / f'{entry_id}.json'
    marker = path.with_suffix('.sha256')
    guard = path.with_suffix('.lock')
    import hashlib

    def read():
        if not path.exists() and not marker.exists():
            return None
        if not path.is_file() or not marker.is_file():
            raise RuntimeError('incomplete topology cache')
        data = path.read_bytes()
        if hashlib.sha256(data).hexdigest() != marker.read_text(encoding='ascii').strip():
            raise RuntimeError('topology cache SHA mismatch')
        item = json.loads(data)
        if item['fingerprint'] != fingerprint:
            raise RuntimeError('topology cache fingerprint mismatch')
        return item['result']

    start = time.monotonic()
    while True:
        try:
            fd = os.open(str(guard), os.O_WRONLY | os.O_CREAT | os.O_EXCL)
            break
        except FileExistsError:
            try:
                if time.time() - guard.stat().st_mtime > 5:
                    owner = json.loads(guard.read_text(encoding='utf-8'))
                    try:
                        process = psutil.Process(owner['pid'])
                        alive = abs(process.create_time() - owner['created']) < 0.1
                    except psutil.NoSuchProcess:
                        alive = False
                    except psutil.AccessDenied:
                        alive = True
                    if not alive:
                        archive = cache_dir / 'quarantine'
                        archive.mkdir(exist_ok=True)
                        guard.rename(archive / f'{entry_id}_{time.time_ns()}.lock')
                        continue
            except (FileNotFoundError, json.JSONDecodeError, KeyError):
                pass
            if time.monotonic() - start >= timeout:
                raise TimeoutError('waiting for entry topology lock')
            time.sleep(0.25)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as stream:
            json.dump({'pid': os.getpid(), 'created': psutil.Process().create_time()}, stream)
        found = read()
        if found is not None:
            return found, True
        result = compute()
        data = (json.dumps({'fingerprint': fingerprint, 'result': result}, sort_keys=True) + '\n').encode()
        tmp = path.with_name(path.name + f'.{os.getpid()}.tmp')
        with tmp.open('xb') as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(tmp, path)
        tmp_marker = marker.with_name(marker.name + f'.{os.getpid()}.tmp')
        with tmp_marker.open('x', encoding='ascii') as stream:
            stream.write(hashlib.sha256(data).hexdigest() + '\n')
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(tmp_marker, marker)
        return result, False
    finally:
        guard.unlink(missing_ok=True)
