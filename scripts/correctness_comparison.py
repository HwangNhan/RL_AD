"""Correctness comparison: analyze with selector evidence (reuse) vs a full recompute, on real development tasks.

    python scripts/correctness_comparison.py CONFIG_YAML DATA_ROOT OUT_JSON

Volatile fields (run id, wall-clock seconds) are the only ones excluded. Tolerances: none (exact equality).
"""
import json
import sys
from pathlib import Path
from time import perf_counter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
sys.path.insert(0, str(ROOT / 'tests'))

from rladpath.experiment_v2 import auto_analysis, auto_task_selection as sel, capstone_evidence  # noqa: E402
from rladpath.experiment_v2 import task_evidence, unified_v22 as u, v22  # noqa: E402

TASKS = [('-980112', '-980119', 'EX01 high-value computer (adaptive)'),
         ('-980123', '-519', 'ENTERPRISE ADMINS (2 routes)')]
REFERENCE_RUN = 'outputs/analysis_runs/7d03fabca31d4663a66131bc4178bee1/result.json'


def semantic(value):
    if isinstance(value, dict):
        return {k: semantic(v) for k, v in value.items() if k != 'run_id' and 'seconds' not in k.lower()}
    if isinstance(value, list):
        return [semantic(v) for v in value]
    return value


def first_difference(a, b, path=''):
    if type(a) is not type(b):
        return path or '<root>'
    if isinstance(a, dict):
        for key in sorted(set(a) | set(b)):
            if key not in a or key not in b:
                return f'{path}.{key}'
            found = first_difference(a[key], b[key], f'{path}.{key}')
            if found:
                return found
        return None
    if isinstance(a, list):
        if len(a) != len(b):
            return f'{path}[len]'
        for i, (x, y) in enumerate(zip(a, b)):
            found = first_difference(x, y, f'{path}[{i}]')
            if found:
                return found
        return None
    return None if a == b else path


def main(config_path, data_root, out):
    config, graph, actions = u.load_graph(config_path, data_root)
    report = {'dataset_config': config_path, 'tolerance': 'exact equality after removing run_id and *seconds fields',
              'tasks': []}
    reference = json.loads((ROOT / REFERENCE_RUN).read_text(encoding='utf-8'))
    provenance = capstone_evidence.graph_provenance(graph, Path(out).parent / 'comparison_neo4j_bridge', config['dataset_id'])
    report['graph_sha256'] = provenance.get('graph_sha256')
    report['reference_run_graph_sha256'] = (reference.get('graph_provenance') or {}).get('graph_sha256')
    report['same_graph_as_reference_run'] = report['graph_sha256'] == report['reference_run_graph_sha256']
    cfg = v22.read_config()
    table, p_max = v22.load_table22(ROOT / cfg['data']['action_table'])
    gate = auto_analysis.build_gate(cfg, table, p_max, graph, actions, config['dataset_id'])
    for entry_suffix, target_suffix, title in TASKS:
        entry = next(n for n in graph.nodes if n.endswith(entry_suffix))
        target = next(n for n in graph.nodes if n.endswith(target_suffix))
        req = {'entry': entry, 'target': target, 'goalMode': 'OBJECT_CONTROL', 'horizon': 8,
               'datasetId': config['dataset_id']}
        candidate = {'entry': entry, 'target': target, 'goal_mode': 'OBJECT_CONTROL', 'horizon': 8,
                     'target_security_class': 'tier0_group'}
        t = perf_counter()
        row = sel.survey(graph, actions, candidate, budgets=sel.DEFAULT_BUDGETS, gate=gate)
        row = sel.label_choke_points(graph, actions, row, budgets=sel.DEFAULT_BUDGETS)
        selector_seconds = round(perf_counter() - t, 2)
        evidence = task_evidence.build(graph, actions, candidate, {
            'enumeration': row.get('_enumeration'), 'label': row.get('_label'), 'audit': row.get('_audit'),
            'limits': row.get('_limits')})
        reuse_timing, recompute_timing = {}, {}
        t = perf_counter()
        reused = u.analyze(req, graph, actions, config, evidence=evidence, timings=reuse_timing)
        reuse_seconds = round(perf_counter() - t, 2)
        t = perf_counter()
        recomputed = u.analyze(req, graph, actions, config, timings=recompute_timing)
        recompute_seconds = round(perf_counter() - t, 2)
        difference = first_difference(semantic(reused), semantic(recomputed))
        q = (recomputed.get('methods') or {}).get('q_learning') or {}
        entry_row = {
            'task': title, 'entry': entry, 'target': target, 'analysis_level': recomputed['analysis_level'],
            'identical': difference is None, 'first_difference': difference,
            'reuse': reuse_timing.get('reuse'), 'calls_with_reuse': reuse_timing.get('calls'),
            'calls_recompute': recompute_timing.get('calls'),
            'analyze_seconds_with_reuse': reuse_seconds, 'analyze_seconds_recompute': recompute_seconds,
            'selector_seconds_for_this_task': selector_seconds,
            'spans_with_reuse': reuse_timing.get('spans'), 'spans_recompute': recompute_timing.get('spans'),
            'compared': {'gate_pass': recomputed['adaptive_gate']['pass'],
                         'choke_labels': sorted((c['identity']['key'], c['label']) for c in recomputed['choke_points']),
                         'q_over_dp': q.get('qOverDp'), 'win_tie_loss': recomputed.get('win_tie_loss'),
                         'replay_valid': {k: v.get('replay_valid') for k, v in (recomputed.get('methods') or {}).items()},
                         'dp_value': ((recomputed.get('methods') or {}).get('exact_dp') or {}).get('expected_return')}}
        report['tasks'].append(entry_row)
        print(json.dumps({k: entry_row[k] for k in ('task', 'analysis_level', 'identical', 'first_difference',
                                                    'calls_with_reuse', 'analyze_seconds_with_reuse',
                                                    'analyze_seconds_recompute')}, ensure_ascii=False), flush=True)
    report['all_identical'] = all(t['identical'] for t in report['tasks'])
    Path(out).write_text(json.dumps(report, indent=2, ensure_ascii=False, default=str), encoding='utf-8')
    print('same_graph_as_reference_run', report['same_graph_as_reference_run'], 'ALL_IDENTICAL', report['all_identical'])
    return 0 if report['all_identical'] else 1


if __name__ == '__main__':
    sys.exit(main(*sys.argv[1:4]))
