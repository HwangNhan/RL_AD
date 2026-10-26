"""V2.2 development phase: stock ADSynth base graph + declared overlay, audited with the adaptive gate.

Reads configs/v2_2_generation_plan.yaml (verified before every seed). Generates ONLY the development seeds, in order. The
tasks are the overlay's declared (entry, target) pairs: they are designed, not discovered. No Q-learning, no holdout.
"""
import argparse
import csv
import hashlib
import json
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from time import perf_counter

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'src'), str(ROOT / 'scripts')]

from audit_adsynth_source import DEFAULT_SOURCE  # noqa: E402
from generate_adsynth_candidate import generate, source_fingerprint  # noqa: E402
from rladpath.experiment_v2 import overlay_v22 as ov, v21_plan, v22  # noqa: E402
from rladpath.experiment_v2.data import load_model, prepare_snapshot  # noqa: E402
from rladpath.experiment_v2.tasks import task_id  # noqa: E402

PLAN = ROOT / 'configs/v2_2_generation_plan.yaml'
MODULES_PER_TEMPLATE = 2
CSV_FIELDS = ('graph_seed', 'module', 'template', 'entry_name', 'target_name', 'structural_cluster', 'switch_valid_types',
              'meaningful_occupancy', 'internal_candidates', 'negative_candidates', 'dataset_class',
              'dp_expected_return', 'static_dijkstra_expected_return', 'adaptive_value_gap', 'switch_type', 'switch_depth',
              'switch_witness_length', 'switch_state_occupancy', 'eligible_primary', 'eligible_secondary', 'rejection_reason')


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def acceptance(rows, cfg):
    need = cfg['development_acceptance']
    primary = [r for r in rows if r['eligible_primary']]
    selected = primary[:need['primary_tasks']]  # deterministic: graph order, then module order

    def check(items):
        clusters = Counter(r['structural_cluster'] for r in items)
        share = max(clusters.values()) / len(items) if items else 1.0
        result = {'tasks': len(items), 'distinct_entries': len({r['entry'] for r in items}),
                  'graphs': len({r['graph_seed'] for r in items}), 'targets': len({r['target'] for r in items}),
                  'structural_clusters': len(clusters), 'max_cluster_share': round(share, 3),
                  'cluster_sizes': dict(clusters)}
        result['pass'] = (result['tasks'] >= need['primary_tasks'] and result['distinct_entries'] >= need['distinct_entries']
                          and result['graphs'] >= need['min_graphs'] and result['targets'] >= need['min_targets']
                          and result['structural_clusters'] >= need['min_structural_clusters']
                          and share <= need['max_cluster_share'])
        return result

    meaningful = [r for r in primary if r.get('meaningful_occupancy')]
    return {'all_primary': check(primary), 'first_12_primary': check(selected),
            'primary_with_occupancy_at_least_0.01': check(meaningful),
            'secondary_not_counted': sum(1 for r in rows if r['eligible_secondary'])}


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument('--seeds', type=int, nargs='*', help='subset of the locked development seeds (plan order is kept)')
    args = parser.parse_args(argv)
    plan = v21_plan.load_plan(PLAN)
    fingerprint = source_fingerprint(DEFAULT_SOURCE)
    cfg = v22.read_config()
    table, p_max = v22.load_table22(ROOT / cfg['data']['action_table'])
    preset = DEFAULT_SOURCE / 'adsynth/experiment_params/vul_1k.json'
    modules = ov.module_plan(MODULES_PER_TEMPLATE)
    run_dir = ROOT / 'outputs/v2_2/dev' / datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    run_dir.mkdir(parents=True)
    graphs, rows = [], []
    for seed in plan['development_seeds']:
        if args.seeds and seed not in args.seeds:
            continue
        v21_plan.verify_plan(PLAN, adsynth_fingerprint=fingerprint, seed=seed, phase='development')
        seed_dir = ROOT / 'outputs/v2_2/graphs' / f'seed{seed}'
        receipt_path = seed_dir / f'generation_receipt_seed{seed}.json'
        base_receipt = json.loads(receipt_path.read_text(encoding='utf-8')) if receipt_path.is_file() else generate(
            DEFAULT_SOURCE, preset, seed, seed_dir)
        base_raw = seed_dir / 'source' / base_receipt['raw_json']
        base_lines = base_raw.read_text(encoding='utf-8').splitlines()
        new_lines, overlay_receipt = ov.build_overlay(base_lines, seed, modules, {'modules': modules})
        overlay_dir = seed_dir / 'overlay'
        overlay_dir.mkdir(exist_ok=True)
        overlay_raw = overlay_dir / f'overlay_raw_seed{seed}.json'
        overlay_raw.write_text('\n'.join(base_lines + new_lines) + '\n', encoding='utf-8')
        overlay_receipt.update(base_raw_json=base_receipt['raw_json'], base_raw_json_sha256=sha(base_raw),
                               overlay_raw_sha256=sha(overlay_raw), generator_seed=seed)
        (overlay_dir / f'overlay_receipt_seed{seed}.json').write_text(json.dumps(overlay_receipt, indent=1), encoding='utf-8')
        info = prepare_snapshot(overlay_raw, f'v22_dev_{seed}', seed_dir)
        graph, actions, _ = load_model(info)
        started = perf_counter()
        for t in overlay_receipt['tasks']:
            task = {'entry': t['entry'], 'target': t['target'], 'horizon': cfg['tasks']['horizon'], 'goal_mode': 'OBJECT_CONTROL',
                    'task_id': task_id(f'v22_dev_{seed}', t['entry'], t['target'], cfg['tasks']['horizon'])}
            audit = v22.audit_task22(cfg, table, p_max, graph, actions, task, f'v22_dev_{seed}')
            rows.append({**audit, 'graph_seed': seed, 'module': t['module'], 'template': t['template'],
                         'entry_name': t['entry_name'], 'target_name': t['target_name'],
                         'switch_valid_types': audit.get('valid_switches_by_type'),
                         'dataset_class': overlay_receipt['dataset_class']})
        graphs.append({'seed': seed, 'nodes': graph.number_of_nodes(), 'edges': graph.number_of_edges(), 'actions': len(actions),
                       'base_raw_json_sha256': overlay_receipt['base_raw_json_sha256'],
                       'overlay_raw_sha256': overlay_receipt['overlay_raw_sha256'], 'zip_sha256': info['zip_sha256'],
                       'overlay_counts': overlay_receipt['counts'], 'dataset_class': overlay_receipt['dataset_class'],
                       'audit_seconds': perf_counter() - started})
        print(seed, graphs[-1]['nodes'], graphs[-1]['edges'], graphs[-1]['actions'],
              sum(r['eligible_primary'] for r in rows if r['graph_seed'] == seed), 'primary', flush=True)
    result = acceptance(rows, cfg)
    (run_dir / 'adaptive_gate_audit.json').write_text(json.dumps(
        {'plan_sha256': plan['plan_sha256'], 'gate': cfg['gate'], 'graphs': graphs, 'rows': rows, 'acceptance': result},
        indent=1, default=str), encoding='utf-8')
    with open(run_dir / 'adaptive_gate_audit.csv', 'w', newline='', encoding='utf-8') as handle:
        writer = csv.DictWriter(handle, fieldnames=list(CSV_FIELDS), extrasaction='ignore')
        writer.writeheader()
        writer.writerows(rows)
    print(json.dumps(result, indent=1, default=str), run_dir)


if __name__ == '__main__':
    main()
