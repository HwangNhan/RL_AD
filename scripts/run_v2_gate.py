"""Audit the existing V2 tasks with the adaptive-opportunity gate (read-only; V2 config and artifacts untouched).

No Q-learning, BFS/Dijkstra result or sampled return is read: eligibility comes from exact enumeration and exact DP only.
"""
import csv
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'src')]

from rladpath.experiment_v2 import adaptive_gate as gate  # noqa: E402
from rladpath.experiment_v2.action_table import load_table  # noqa: E402
from rladpath.experiment_v2.context import prepared, read_config  # noqa: E402


def main():
    cfg = read_config()
    table = load_table(ROOT / cfg['data']['action_table'])
    info, graph, actions, _ = prepared(cfg, 'development')
    rows = [gate.evaluate_task(cfg, table, graph, actions, task, task['dataset']) for task in cfg['selected_tasks']['tasks']]
    out = ROOT / 'outputs/v2/gate' / datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    out.mkdir(parents=True)
    (out / 'adaptive_gate_audit.json').write_text(json.dumps(
        {'gate': gate.GATE_PARAMETERS,
         'v2_config_sha256': cfg['config_sha256'], 'tasks': rows}, indent=2, default=str), encoding='utf-8')
    with open(out / 'adaptive_gate_audit.csv', 'w', newline='', encoding='utf-8') as handle:
        writer = csv.DictWriter(handle, fieldnames=list(gate.AUDIT_FIELDS))
        writer.writeheader()
        for row in rows:
            writer.writerow({k: row.get(k) for k in gate.AUDIT_FIELDS})
    for row in rows:
        print({k: row.get(k) for k in ('task_id', 'minimal_paths', 'policy_switch_states', 'adaptive_value_gap',
                                       'eligible_primary', 'eligible_secondary', 'rejection_reason')})
    print(out)


if __name__ == '__main__':
    main()
