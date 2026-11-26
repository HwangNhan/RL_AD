"""Deterministic Goal-A v3 result serialization; STOP is never an AD edge."""

import csv
import io
import json

from .adapter import require_real_action_id


def export_result_dict(env, result):
    path = result.get('real_edges', [])
    edges = []
    for action_id in path:
        require_real_action_id(action_id)
        if action_id not in env.actions_dict:
            raise ValueError(f'unknown real edge {action_id!r}')
        edges.append(dict(env.actions_dict[action_id]))
    metrics = {key: result.get(key, 0.0) for key in
               ('return', 'p_goal', 'p_detected', 'expected_real_actions', 'p_stop')}
    stopped = bool(result.get('stopped', False))
    reason = result.get('terminal_reason', 'voluntary_stop' if stopped else None)
    return {'goal_mode': env.goal_mode, 'metrics': metrics, 'path': {'real_edges': edges},
            'terminal': {'stopped': stopped, 'reason': reason}}


def export_result_json(env, result):
    return json.dumps(export_result_dict(env, result), sort_keys=True, separators=(',', ':'))


def export_result_csv_rows(env, result):
    payload = export_result_dict(env, result)
    return [{'id': edge['id'], 'type': edge['type'], 'source': edge['source'],
             'target': edge['target'], 'capability': edge['capability']} for edge in payload['path']['real_edges']]


def export_result_csv(env, result):
    stream = io.StringIO(newline='')
    writer = csv.DictWriter(stream, fieldnames=['id', 'type', 'source', 'target', 'capability'], lineterminator='\n')
    writer.writeheader()
    writer.writerows(export_result_csv_rows(env, result))
    return stream.getvalue()


def export_result_markdown(env, result):
    payload = export_result_dict(env, result)
    lines = ['# Goal-A v3 result', '', f"Real edges: {len(payload['path']['real_edges'])}"]
    if payload['terminal']['stopped']:
        lines.append('Attacker voluntarily stopped')
    return '\n'.join(lines) + '\n'
