"""One-case diagnostic: observe the locked runner without writing a smoke row."""
from __future__ import annotations

import _thread
import argparse
from collections import Counter
import csv
import functools
import json
import os
from pathlib import Path
import sys
import threading
import time
import tracemalloc

import psutil

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / 'src'), str(ROOT / 'scripts')]
import rl_goal_a_v3_runner as runner  # noqa: E402

OUT = ROOT / 'outputs/review3/rl_goal_a_v3_memory'
CSV = OUT / 'PROFILE_1026_20261104.csv'
TOP = OUT / 'ALLOCATION_TOP.json'
LIMIT = int(2.9 * 1024 ** 3)
THRESHOLDS = [int(x * 1024 ** 3) for x in (1.5, 2.0, 2.5, 2.8)]
stage = 'process_start'
started = time.monotonic()
samples = []
allocations = []
stopping = threading.Event()
trace_lock = threading.Lock()
main_id = threading.main_thread().ident


def local_sizes():
    frame = sys._current_frames().get(main_id)
    selected = {}
    while frame:
        filename = frame.f_code.co_filename.replace('\\', '/')
        if '/rladpath/' in filename or filename.endswith('/rl_goal_a_v3_runner.py'):
            item = {'location': f'{filename}:{frame.f_lineno}', 'function': frame.f_code.co_name}
            for key in ('seen', 'frontier', 'nxt', 'work', 'acts', 'actions_dict', 'memo', 'best', 'top', 'q_table'):
                value = frame.f_locals.get(key)
                if isinstance(value, (dict, list, set, tuple, frozenset)):
                    item[key + '_count'] = len(value)
                    item[key + '_shallow_bytes'] = sys.getsizeof(value)
            selected.setdefault(frame.f_code.co_name, item)
        frame = frame.f_back
    return list(selected.values())


def record(event='sample'):
    process = psutil.Process()
    mem = process.memory_info()
    row = {'time': time.monotonic() - started, 'phase': stage, 'event': event, 'rss_bytes': mem.rss,
           'peak_rss_bytes': getattr(mem, 'peak_wset', mem.rss), 'available_bytes': psutil.virtual_memory().available,
           'tracemalloc_overhead_bytes': tracemalloc.get_tracemalloc_memory(), 'frames': local_sizes()}
    samples.append(row)
    return row


def save():
    OUT.mkdir(parents=True, exist_ok=True)
    with CSV.open('w', encoding='utf-8', newline='') as stream:
        columns = ('time', 'phase', 'event', 'rss_bytes', 'peak_rss_bytes', 'available_bytes',
                   'tracemalloc_overhead_bytes', 'frames')
        writer = csv.DictWriter(stream, fieldnames=columns)
        writer.writeheader()
        for row in samples:
            writer.writerow({**row, 'frames': json.dumps(row['frames'], ensure_ascii=False)})
    TOP.write_text(json.dumps({'tracing_started_at_process_start': tracemalloc.is_tracing(), 'snapshots': allocations}, indent=2), encoding='utf-8')


def watchdog():
    remaining = list(THRESHOLDS)
    while not stopping.wait(0.25):
        row = record()
        if max(row['rss_bytes'], row['peak_rss_bytes']) >= LIMIT:
            record('diagnostic_limit_2_9_gib')
            stopping.set()
            _thread.interrupt_main()
            return
        if remaining and row['rss_bytes'] >= remaining[0]:
            threshold = remaining.pop(0)
            snapshot = tracemalloc.take_snapshot()
            top = snapshot.statistics('lineno')[:15]
            allocations.append({'threshold_bytes': threshold, 'phase': stage, 'rss_bytes': row['rss_bytes'],
                                'traced_bytes': tracemalloc.get_traced_memory()[0],
                                'top': [{'location': str(item.traceback), 'bytes': item.size, 'count': item.count} for item in top],
                                'frames': row['frames']})
            del snapshot
            save()


def wrap(module, name, label):
    original = getattr(module, name)
    @functools.wraps(original)
    def observed(*args, **kwargs):
        global stage
        previous = stage
        suffix = ''
        if args and hasattr(args[0], 'sliced'):
            suffix = '_sliced' if args[0].sliced else '_full'
        stage = label + suffix
        record('begin')
        try:
            return original(*args, **kwargs)
        finally:
            record('end')
            stage = previous
    setattr(module, name, observed)


def main():
    global stage, CSV, TOP, LIMIT, THRESHOLDS
    parser = argparse.ArgumentParser()
    parser.add_argument('--bounded-cache', action='store_true')
    parser.add_argument('--no-tracemalloc', action='store_true')
    parser.add_argument('--limit-gib', type=float, default=2.9)
    args = parser.parse_args()
    if args.bounded_cache:
        CSV = OUT / 'PROFILE_1026_20261104_OPTIMIZED.csv'
        TOP = OUT / 'ALLOCATION_TOP_OPTIMIZED.json'
    LIMIT = int(args.limit_gib * 1024 ** 3)
    if args.no_tracemalloc:
        THRESHOLDS = []
    if CSV.exists() or TOP.exists():
        raise SystemExit('diagnostic output already exists; refusing overwrite')
    plan = runner.load_plan()
    from rladpath.env.goal_a_v3 import facts, model, reachability, exact, baselines, choke, training, adapter
    if args.bounded_cache:
        from rl_goal_a_v3_memory import _CurrentStateCache
        original_closure = reachability.structural_closure
        def bounded_closure(base, **kwargs):
            previous_cache = base._avail
            base._avail = _CurrentStateCache()
            try:
                return original_closure(base, **kwargs)
            finally:
                base._avail = previous_cache
        reachability.structural_closure = bounded_closure
    for module, name, label in (
        (facts, 'research_loaded_data', 'dataset_load'), (facts, 'facts_from_loaded_data', 'facts_index'),
        (reachability, 'structural_closure', 'structural_reachability'),
        (reachability, 'bounded_shortest_distance', 'bounded_distance'), (model, 'build_task', 'task_construction'),
        (model, 'universe', 'action_universe'), (adapter, 'build_v3_manifest', 'manifest'),
        (exact, 'solve', 'exact_dp'), (exact, 'evaluate', 'policy_evaluation'),
        (baselines, 'shortest_path', 'dijkstra'), (choke, 'exact_policy_occupancy', 'choke_occupancy'),
        (training, 'train', 'q_training'), (model, 'remove_edges', 'remediation_copy')):
        wrap(module, name, label)
    if not args.no_tracemalloc:
        tracemalloc.start(1)
    record('begin')
    thread = threading.Thread(target=watchdog, daemon=True)
    thread.start()
    try:
        runner.run_job(plan, 'smoke', 20261104, '1026')
        stage = 'diagnostic_completed_result_discarded'
    except KeyboardInterrupt:
        stage = 'diagnostic_interrupted_at_limit'
    finally:
        stopping.set()
        thread.join(timeout=30)
        record('end')
        save()
        print('DIAGNOSTIC_COMPLETE', stage, 'samples', len(samples), 'snapshots', len(allocations), flush=True)


if __name__ == '__main__':
    main()
