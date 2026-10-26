"""Full precision structured exchange for research security-state Q tables."""
import hashlib
import json
import math
from rladpath.domain.state import ADState
from rladpath.domain.security_state import SecurityAwareState


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, allow_nan=False, separators=(',', ':')).encode()).hexdigest()


def encode_model(q_table, context):
    entries = []
    for key, values in sorted(q_table.items()):
        ad, alert, budget, failed, outcomes = key
        steps, controlled, memberships, tickets = ad
        state = SecurityAwareState(ADState(frozenset(controlled), frozenset(memberships), frozenset(tickets), steps),
                                   alert, budget, frozenset(failed), frozenset(outcomes))
        if any(not math.isfinite(value) for value in values.values()):
            raise ValueError('Q values must be finite')
        entries.append({'state': state.to_canonical(), 'values': dict(sorted(values.items()))})
    body = {'model_version': 'security-q-v1', 'state_schema_version': 1,
            'context': context, 'q_table': entries}
    return {**body, 'checksum': digest(body)}


def decode_model(record, expected_context):
    body = {k: v for k, v in record.items() if k != 'checksum'}
    if digest(body) != record.get('checksum'):
        raise ValueError('Model checksum mismatch')
    if body.get('model_version') != 'security-q-v1' or body.get('state_schema_version') != 1:
        raise ValueError('Model schema mismatch')
    if body['context'] != expected_context:
        raise ValueError('Model context mismatch')
    table = {}
    for entry in body['q_table']:
        key = SecurityAwareState.from_canonical(entry['state']).canonical_sort_key()
        if key in table or any(not math.isfinite(v) for v in entry['values'].values()):
            raise ValueError('Duplicate state or invalid Q value')
        table[key] = dict(entry['values'])
    return table
