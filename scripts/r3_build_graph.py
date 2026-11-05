"""R3: convert a Neo4j-style JSONL export, build the project's graph and action catalogue, and write a measured report.

    python scripts/r3_build_graph.py datasets/ad_easy.jsonl outputs/review3/ad_easy_build.json

Everything written is a measurement (counts, hashes, seconds, peak memory) of one deterministic conversion; nothing is learned and nothing is assumed.
"""
from __future__ import annotations

import ctypes
import hashlib
import json
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))

from rladpath.actions import scaled_catalog  # noqa: E402
from rladpath.data import neo4j_jsonl  # noqa: E402
from rladpath.graph.capability_graph import build_multigraph  # noqa: E402


def peak_memory_mib():
    class Counters(ctypes.Structure):
        _fields_ = [('cb', ctypes.c_ulong), ('PageFaultCount', ctypes.c_ulong), ('PeakWorkingSetSize', ctypes.c_size_t), ('WorkingSetSize', ctypes.c_size_t),
                    ('QuotaPeakPagedPoolUsage', ctypes.c_size_t), ('QuotaPagedPoolUsage', ctypes.c_size_t), ('QuotaPeakNonPagedPoolUsage', ctypes.c_size_t),
                    ('QuotaNonPagedPoolUsage', ctypes.c_size_t), ('PagefileUsage', ctypes.c_size_t), ('PeakPagefileUsage', ctypes.c_size_t)]
    counters = Counters()
    counters.cb = ctypes.sizeof(Counters)
    kernel, psapi = ctypes.WinDLL('kernel32', use_last_error=True), ctypes.WinDLL('psapi', use_last_error=True)
    kernel.GetCurrentProcess.restype = ctypes.c_void_p
    psapi.GetProcessMemoryInfo.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_ulong]
    handle = kernel.GetCurrentProcess()
    if not psapi.GetProcessMemoryInfo(handle, ctypes.byref(counters), counters.cb):
        return None
    return round(counters.PeakWorkingSetSize / 1048576, 1)


def sha256(path):
    digest = hashlib.sha256()
    with open(path, 'rb') as handle:
        for block in iter(lambda: handle.read(1 << 20), b''):
            digest.update(block)
    return digest.hexdigest()


def main(source, target):
    source, target = Path(source), Path(target)
    started = time.perf_counter()
    data, report = neo4j_jsonl.convert(source)
    converted = time.perf_counter()
    graph = build_multigraph(data, action_model_version='a3-capabilities-v2')
    built = time.perf_counter()
    actions = scaled_catalog.build(graph)
    done = time.perf_counter()
    edges = Counter(d.get('relation') for _, _, d in graph.edges(data=True))
    out = {**report, 'source_sha256': sha256(source), 'source_bytes': source.stat().st_size, 'action_model_version': 'a3-capabilities-v2', 'catalog': 'scaled_catalog (OBJECT_CONTROL; user x account KERBEROAST pairs omitted, provably unused)',
           'graph_nodes': graph.number_of_nodes(), 'graph_edges': graph.number_of_edges(), 'graph_edges_by_relation': dict(edges),
           'actions': len(actions), 'actions_by_type': dict(Counter(a['type'] for a in actions.values())),
           'seconds': {'convert': round(converted - started, 2), 'build_graph': round(built - converted, 2), 'build_actions': round(done - built, 2)},
           'peak_working_set_mib': peak_memory_mib()}
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding='utf-8')
    print(json.dumps({k: out[k] for k in ('source', 'graph_nodes', 'graph_edges', 'actions', 'actions_by_type', 'seconds', 'peak_working_set_mib')}))


if __name__ == '__main__':
    main(*sys.argv[1:3])
