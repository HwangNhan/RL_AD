"""Exact risk-sensitivity check for V2.2 (no Q-learning). Central is the declared configuration; low / high only test robustness.

Profiles scale every base detection p0 and every alert sensitivity s by 0.8 / 1.2. The profile is never chosen by result.
"""
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'src')]

from rladpath.experiment_v2 import pilot_v22 as pilot, v22  # noqa: E402

PROFILES = {'central': 1.0, 'low': 0.8, 'high': 1.2}


def main():
    cfg = v22.read_config()
    table, p_max = v22.load_table22(ROOT / cfg['data']['action_table'])
    graph, actions, tasks = pilot.load_canonical(cfg)
    rows = []
    for profile, factor in PROFILES.items():
        scaled = pilot.scale_table(table, p_max, factor)
        for task in tasks:
            audit = v22.audit_task22(cfg, scaled, p_max, graph, actions, task, 'sensitivity')
            alert_valid = (audit.get('valid_switches_by_type') or {}).get('alert_switch', 0)
            rows.append({'profile': profile, 'factor': factor, 'cluster': task['cluster'], 'task_id': task['task_id'],
                         'valid_alert_switches': alert_valid, 'switch_type': audit.get('switch_type'),
                         'switch_state_occupancy': audit.get('switch_state_occupancy'),
                         'switch_depth': audit.get('switch_depth'), 'switch_witness_length': audit.get('switch_witness_length'),
                         'dp_expected_return': audit['dp_expected_return'],
                         'static_dijkstra_expected_return': audit['static_dijkstra_expected_return'],
                         'adaptive_value_gap': audit['adaptive_value_gap'], 'eligible_primary': audit['eligible_primary'],
                         'rejection_reason': audit['rejection_reason']})
    by = lambda p: [r for r in rows if r['profile'] == p]  # noqa: E731
    checks = {
        'central_all_clusters_have_alert_switch': all(r['valid_alert_switches'] > 0 for r in by('central')),
        'low_at_least_2_of_3_have_alert_switch': sum(r['valid_alert_switches'] > 0 for r in by('low')) >= 2,
        'high_at_least_2_of_3_have_alert_switch': sum(r['valid_alert_switches'] > 0 for r in by('high')) >= 2,
        'adaptive_gap_positive_in_every_profile': all(r['adaptive_value_gap'] > 0 for r in rows)}
    result = {'profiles': PROFILES, 'central_is_the_declared_configuration': True, 'rows': rows, 'checks': checks,
              'pass': all(checks.values())}
    out = ROOT / 'outputs/v2_2/sensitivity' / datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    out.mkdir(parents=True)
    (out / 'risk_sensitivity.json').write_text(json.dumps(result, indent=1, default=str), encoding='utf-8')
    for r in rows:
        print(r['profile'], r['cluster'], 'alert_sw', r['valid_alert_switches'], 'occ', r['switch_state_occupancy'] and round(r['switch_state_occupancy'], 3),
              'dp', round(r['dp_expected_return'], 2), 'static', round(r['static_dijkstra_expected_return'], 2),
              'gap', round(r['adaptive_value_gap'], 2), 'primary', r['eligible_primary'])
    print(checks, result['pass'], out)
    return 0 if result['pass'] else 1


if __name__ == '__main__':
    sys.exit(main())
