"""GD9 infrastructure benchmark on SYNTHETIC graphs (500 / 1 000 / 1 500 nodes). Nothing here reads or writes `datasets/`, and nothing analyses a real
environment or trains anything.

    python scripts/gd9_benchmark.py --out outputs/selector_v3/gd9                (driver: one fresh subprocess per size)
    python scripts/gd9_benchmark.py --nodes 1500 --workdir PATH --json-only       (one size; prints JSON)

Every number in the output was measured by this script on the machine that ran it. A metric the script cannot measure is reported as null with a
note. This benchmarks infrastructure only: it does NOT analyse an entire 1 500-node universe and says nothing about completeness.
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))


def memory_mib():
    """(working set, peak working set) of this process in MiB on Windows; (rss, peak rss) on Linux; None when unavailable."""
    try:
        if sys.platform == 'win32':
            import ctypes
            from ctypes import wintypes

            class Counters(ctypes.Structure):
                _fields_ = [('cb', wintypes.DWORD), ('PageFaultCount', wintypes.DWORD), ('PeakWorkingSetSize', ctypes.c_size_t),
                            ('WorkingSetSize', ctypes.c_size_t), ('QuotaPeakPagedPoolUsage', ctypes.c_size_t), ('QuotaPagedPoolUsage', ctypes.c_size_t),
                            ('QuotaPeakNonPagedPoolUsage', ctypes.c_size_t), ('QuotaNonPagedPoolUsage', ctypes.c_size_t),
                            ('PagefileUsage', ctypes.c_size_t), ('PeakPagefileUsage', ctypes.c_size_t)]
            counters = Counters()
            counters.cb = ctypes.sizeof(Counters)
            handle = ctypes.windll.kernel32.GetCurrentProcess()
            ctypes.windll.psapi.GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(Counters), wintypes.DWORD]
            if not ctypes.windll.psapi.GetProcessMemoryInfo(handle, ctypes.byref(counters), counters.cb):
                return None, None
            return round(counters.WorkingSetSize / 2 ** 20, 1), round(counters.PeakWorkingSetSize / 2 ** 20, 1)
        values = {}
        with open('/proc/self/status', encoding='utf-8') as handle:
            for line in handle:
                key, _, rest = line.partition(':')
                if key in ('VmRSS', 'VmHWM'):
                    values[key] = int(rest.split()[0]) / 1024
        return round(values.get('VmRSS', 0), 1) or None, round(values.get('VmHWM', 0), 1) or None
    except Exception:  # noqa: BLE001 - an unreadable probe is "not measured"
        return None, None


def total_memory_mib():
    from rladpath.experiment_v2 import resumable_search as rs
    fraction = rs.available_memory_fraction()
    try:
        if sys.platform == 'win32':
            import ctypes

            class Status(ctypes.Structure):
                _fields_ = [('length', ctypes.c_ulong), ('load', ctypes.c_ulong), ('total', ctypes.c_ulonglong), ('avail', ctypes.c_ulonglong),
                            ('tpf', ctypes.c_ulonglong), ('apf', ctypes.c_ulonglong), ('tv', ctypes.c_ulonglong), ('av', ctypes.c_ulonglong),
                            ('ext', ctypes.c_ulonglong)]
            status = Status()
            status.length = ctypes.sizeof(Status)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status))
            return round(status.total / 2 ** 20), fraction
    except Exception:  # noqa: BLE001
        pass
    return None, fraction


def timed(fn):
    started = time.perf_counter()
    value = fn()
    return value, round(time.perf_counter() - started, 4)


def dir_bytes(path):
    return sum(f.stat().st_size for f in Path(path).rglob('*') if f.is_file())


def measure(nodes, workdir):
    from rladpath.env.attack_path_env import AttackPathEnv
    from rladpath.experiment_v2 import auto_task_selection as sel
    from rladpath.experiment_v2 import lazy_universe as lu
    from rladpath.experiment_v2 import resumable_search as rs
    from rladpath.experiment_v2 import task_recommendations as rec
    from rladpath.experiment_v2.scale_fixture import DOMAIN, synthetic_graph

    out = {'requested_nodes': nodes, 'notes': []}
    ws0, _ = memory_mib()
    out['ram_mib_before'] = ws0
    (graph, actions), out['generate_seconds'] = timed(lambda: synthetic_graph(nodes))
    out.update(node_count=graph.number_of_nodes(), edge_count=graph.number_of_edges(), action_count=len(actions))
    lazy, out['universe_build_seconds'] = timed(lambda: lu.build_lazy_universe(graph, actions))
    out.update(entry_count=lazy.counts['entries_eligible'], target_count=lazy.counts['targets_selectable'], pair_count=len(lazy),
               universe_fingerprint=lazy.fingerprint, entries_excluded=lazy.counts['entries_excluded'])
    index, out['structural_index_seconds'] = timed(lambda: lazy.structural_index(10))
    out['pairs_with_finite_lower_bound'] = sum(1 for i in range(len(lazy)) if index.distances[i] != lu.NO_DISTANCE)
    ws1, peak1 = memory_mib()
    out['ram_mib_after_index'] = ws1
    batch_pairs = [lazy.pair_at(int(index.order[i])) for i in range(20)]
    slices = {}

    def prescreen_batch():
        for pair in batch_pairs:
            sel.prescreen(graph, actions, {**pair, 'lower_bound_distance': None}, budgets=rec.BUDGETS, slice_cache=slices)
    _, out['prescreen_batch_20_seconds'] = timed(prescreen_batch)
    rec.clear_cache()
    page, out['recommendation_build_and_first_page_seconds'] = timed(lambda: rec.page(graph, actions))
    _, out['recommendation_next_page_seconds'] = timed(lambda: rec.page(graph, actions, offset=20))
    out['recommendation_items_per_page'] = len(page['items'])
    ws2, peak2 = memory_mib()
    out['ram_mib_after_recommendations'] = ws2
    # A controlled slice of the resumable engine on a pair with a real search space: Domain Admins from the entry with the most actions.
    actions_by_source = {}
    for action in actions.values():
        actions_by_source[action['source']] = actions_by_source.get(action['source'], 0) + 1
    task = {'dataset_id': 'SYNTHETIC', 'parser_version': 'synthetic', 'action_model_version': 'a3-capabilities-v2'}
    # Choose, among the pairs with the LONGEST finite lower bound, the ones whose entry has the most actions (a deliberately wide search),
    # and keep the one whose first 2 000 states do not already end the search. Chosen by structure only.
    finite = out['pairs_with_finite_lower_bound']
    far = [lazy.pair_at(int(index.order[i])) for i in range(finite - 1, max(0, finite - 4000), -1)]
    far.sort(key=lambda p: (-actions_by_source.get(p['entry'], 0), p['digest']))
    probes = []
    for candidate in far[:8]:
        probe_env = AttackPathEnv(graph, actions, candidate['entry'], candidate['target'], 8, 'OBJECT_CONTROL', action_model_version='a3-capabilities-v2')
        probe_dir = Path(workdir) / f'probe_{nodes}_{len(probes)}'
        shutil.rmtree(probe_dir, ignore_errors=True)
        result = rs.ResumableSearch(probe_env, probe_dir, task=task).run_slice(max_states=2000, max_seconds=20)
        probes.append((result['states_in_slice'], result['status'] == 'paused_for_next_slice', candidate))
        shutil.rmtree(probe_dir, ignore_errors=True)
    probes.sort(key=lambda row: (-int(row[1]), -row[0]))
    chosen = probes[0][2] if probes else lazy.pair_at(0)
    entry, target = chosen['entry'], chosen['target']
    out['controlled_pair'] = {'entry_actions': actions_by_source.get(entry, 0), 'lower_bound_distance': index.distance(
        next(i for i in range(len(lazy)) if lazy.pair_at(i)['digest'] == chosen['digest'])) if len(lazy) <= 200_000 else None,
        'probe_states': [row[0] for row in probes]}
    env = AttackPathEnv(graph, actions, entry, target, 8, 'OBJECT_CONTROL', action_model_version='a3-capabilities-v2')
    directory = Path(workdir) / f'search_{nodes}'
    shutil.rmtree(directory, ignore_errors=True)
    commits = []
    engine, _ = timed(lambda: rs.ResumableSearch(env, directory, task=task))
    original = engine._commit

    def timed_commit(*args, **kwargs):
        started = time.perf_counter()
        try:
            return original(*args, **kwargs)
        finally:
            commits.append(time.perf_counter() - started)
    engine._commit = timed_commit
    outcome, slice_seconds = timed(lambda: engine.run_slice(max_states=5_000, max_seconds=120))   # a controlled slice that pauses with a live frontier
    commit_seconds = commits[-1] if commits else None
    compute = max(1e-9, slice_seconds - (commit_seconds or 0))
    out['controlled_slice'] = {'entry_actions': actions_by_source[entry], 'status': outcome['status'], 'states_in_slice': outcome['states_in_slice'],
                               'slice_stop': outcome['slice_stop'], 'frontier_size': outcome['frontier_size'], 'visited_count': outcome['visited_count'],
                               'slice_seconds': slice_seconds, 'states_per_second': round(outcome['states_in_slice'] / compute, 1),
                               'checkpoint_serialize_seconds': None if commit_seconds is None else round(commit_seconds, 4),
                               'checkpoint_bytes': dir_bytes(directory)}
    reopened, restore_seconds = timed(lambda: rs.ResumableSearch(env, directory, task=task))
    out['controlled_slice']['restore_seconds'] = restore_seconds
    out['controlled_slice']['restored_frontier'] = len(reopened.frontier)
    # Resume latency = restore + the first expansion of the next slice; no state of the first slice is expanded again.
    _, out['resume_to_first_expansion_seconds'] = timed(lambda: (lambda e: (e.run_slice(max_states=1, max_seconds=60), e)[1])(
        rs.ResumableSearch(env, directory, task=task)))
    # Cancel latency: the flag is raised at a known instant inside a long slice; latency = slice return - flag instant.
    cancel_dir = Path(workdir) / f'cancel_{nodes}'
    shutil.rmtree(cancel_dir, ignore_errors=True)
    raised = {}

    def flag():
        if 'at' not in raised and time.perf_counter() - raised.setdefault('t0', time.perf_counter()) > 0.5:
            raised['at'] = time.perf_counter()
        return 'at' in raised
    cancelling = rs.ResumableSearch(env, cancel_dir, task=task, cancel_check=flag, check_every=64)
    result = cancelling.run_slice(max_states=10 ** 9, max_seconds=30)
    returned = time.perf_counter()
    out['cancel'] = {'status': result['status'], 'latency_seconds': round(returned - raised['at'], 4) if 'at' in raised else None,
                     'note': None if 'at' in raised else 'the slice ended before the cancel flag was raised'}
    ws3, peak = memory_mib()
    out.update(ram_mib_final=ws3, ram_mib_peak=peak, oom=False, seconds_total=None)
    if peak is None:
        out['notes'].append('process memory is not measurable on this platform')
    out['notes'].append('infrastructure benchmark only; the universe was NOT analysed exactly and no completeness is claimed')
    return out


def environment():
    total, fraction = total_memory_mib()
    return {'platform': platform.platform(), 'python': sys.version.split()[0], 'processor': platform.processor() or None, 'cpu_count': os.cpu_count(),
            'total_memory_mib': total, 'available_memory_fraction_at_start': None if fraction is None else round(fraction, 3)}


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument('--out', default=str(ROOT / 'outputs/selector_v3/gd9'))
    parser.add_argument('--nodes', type=int)
    parser.add_argument('--workdir')
    parser.add_argument('--json-only', action='store_true')
    parser.add_argument('--sizes', default='500,1000,1500')
    args = parser.parse_args(argv)
    if args.nodes:
        workdir = args.workdir or tempfile.mkdtemp(prefix='gd9bench_')
        Path(workdir).mkdir(parents=True, exist_ok=True)
        try:
            result = measure(args.nodes, workdir)
        except MemoryError:
            result = {'requested_nodes': args.nodes, 'oom': True, 'notes': ['MemoryError']}
        print(json.dumps(result, ensure_ascii=False))
        return 0
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    report = {'environment': environment(), 'sizes': [], 'generated_by': 'scripts/gd9_benchmark.py'}
    for size in (int(x) for x in args.sizes.split(',')):
        workdir = Path(tempfile.mkdtemp(prefix=f'gd9bench_{size}_'))
        started = time.perf_counter()
        proc = subprocess.run([sys.executable, str(Path(__file__).resolve()), '--nodes', str(size), '--workdir', str(workdir)],
                              capture_output=True, text=True, env={**os.environ, 'PYTHONPATH': str(ROOT / 'src')})
        elapsed = round(time.perf_counter() - started, 2)
        shutil.rmtree(workdir, ignore_errors=True)
        if proc.returncode != 0:
            report['sizes'].append({'requested_nodes': size, 'failed': True, 'returncode': proc.returncode, 'stderr_tail': proc.stderr[-800:],
                                    'oom': 'MemoryError' in proc.stderr})
            continue
        row = json.loads(proc.stdout.strip().splitlines()[-1])
        row['seconds_total'] = elapsed
        report['sizes'].append(row)
    (out / 'benchmark_gd9.json').write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding='utf-8')
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
