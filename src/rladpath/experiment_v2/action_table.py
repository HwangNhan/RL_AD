"""Load the modeled action-risk table and resolve parameters for every action of a catalog (no silent defaults)."""
from __future__ import annotations

from pathlib import Path

import yaml

from rladpath.risk_profiles import ActionSecurityParameters

KEYS = ('success_probability', 'detection_probability', 'effort_cost', 'alert_increment', 'retryable')


def load_table(path) -> dict:
    table = yaml.safe_load(Path(path).read_text(encoding='utf-8'))
    if table.get('calibrated') is not False:
        raise ValueError('the V2 action table must stay explicitly uncalibrated')
    rows = {}
    for row in table['actions']:
        key = (row['type'], row['capability'])
        if key in rows:
            raise ValueError(f'duplicate action row {key}')
        rows[key] = row
    return {'version': table['version'], 'rows': rows, 'parameter_status': table['parameter_status']}


def params_for(row, status='designed_ordinal_assumption') -> ActionSecurityParameters:
    return ActionSecurityParameters(
        success_probability=float(row['success_probability']), detection_probability=float(row['detection_probability']),
        effort_cost=float(row['effort_cost']), alert_increment=int(row['alert_increment']),
        retryable=bool(row['retryable']), parameter_source=f"v2 table: {row['provenance']}",
        parameter_status=status, calibrated=False,
        evidence_level=f"{row['mitre_technique']}/event{row['windows_event_id']}")


def resolve_all(table, actions: dict, scale_detection: float = 1.0) -> dict:
    """action_id -> ActionSecurityParameters; an action without a table row is an error."""
    out = {}
    for action_id, action in actions.items():
        key = (action.get('type'), action.get('capability'))
        row = table['rows'].get(key)
        if row is None:
            raise ValueError(f'no V2 risk row for action type/capability {key}')
        params = params_for(row, table['parameter_status'])
        if scale_detection != 1.0:
            params = ActionSecurityParameters(
                success_probability=params.success_probability,
                detection_probability=min(1.0, params.detection_probability * scale_detection),
                effort_cost=params.effort_cost, alert_increment=params.alert_increment, retryable=params.retryable,
                parameter_source=params.parameter_source, parameter_status=params.parameter_status, calibrated=False,
                evidence_level=params.evidence_level)
        out[action_id] = params
    return out
