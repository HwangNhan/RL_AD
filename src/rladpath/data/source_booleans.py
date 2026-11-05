"""The one way a boolean property of a source object is read.

SharpHound properties are JSON values and not all of them are what they should be. Truthiness (`bool(value)`) turns the
text "false" into True, so it must never be used on a source flag. Contract (`POLICY_VERSION`):

  JSON true            -> value True,  status 'true'
  JSON false           -> value False, status 'false'
  absent / null        -> value None,  status 'missing'
  anything else        -> value None,  status 'invalid' (the TYPE is kept as `raw_type`, never the value)
                          i.e. the strings "true"/"false", numbers (0, 1, 1.0), lists and objects.

`missing` and `invalid` are not evidence of True and are not a confirmation of False: consumers that need "the source
said true" test `value is True`; consumers that need "the source said false" test `status == 'false'`.
"""
from __future__ import annotations

POLICY_VERSION = 'source-boolean-canonicalisation-v1'
STATUSES = ('true', 'false', 'missing', 'invalid')


def read_source_boolean(properties, *keys):
    """{'value': True|False|None, 'status': ..., 'raw_type': type name only for an invalid value}.

    The first of `keys` present in `properties` is the one that counts (e.g. 'highvalue' before 'HighValue')."""
    if not isinstance(properties, dict):
        return {'value': None, 'status': 'missing', 'raw_type': None}
    for key in keys:
        if key not in properties:
            continue
        raw = properties[key]
        if raw is None:
            return {'value': None, 'status': 'missing', 'raw_type': None}
        if type(raw) is bool:
            return {'value': raw, 'status': 'true' if raw else 'false', 'raw_type': None}
        return {'value': None, 'status': 'invalid', 'raw_type': type(raw).__name__}
    return {'value': None, 'status': 'missing', 'raw_type': None}


def tally(property_dicts, *keys):
    """Counts per state over many objects, with the invalid TYPES (not values) counted. Safe to persist."""
    counts = {status: 0 for status in STATUSES}
    invalid_types = {}
    for properties in property_dicts:
        got = read_source_boolean(properties, *keys)
        counts[got['status']] += 1
        if got['status'] == 'invalid':
            invalid_types[got['raw_type']] = invalid_types.get(got['raw_type'], 0) + 1
    return {**counts, 'invalid_types': dict(sorted(invalid_types.items()))}
