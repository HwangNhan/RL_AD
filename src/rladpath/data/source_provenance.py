"""Synthetic source declarations embedded in SharpHound collection metadata."""
import json
import re


def validate_provenance(value):
    fields = {'schema_version', 'source_type', 'source_sha256', 'generator_version',
              'converter_version', 'empirical'}
    if not isinstance(value, dict) or set(value) != fields:
        raise ValueError('Invalid synthetic provenance fields')
    if (value['schema_version'] != 1 or value['source_type'] != 'synthetic_adsynth'
            or value['empirical'] is not False
            or not isinstance(value['source_sha256'], str)
            or not re.fullmatch('[0-9a-f]{64}', value['source_sha256'])):
        raise ValueError('Invalid synthetic provenance declaration')
    for field in ('generator_version', 'converter_version'):
        if value[field] is not None and (not isinstance(value[field], str) or not value[field].strip()):
            raise ValueError('Invalid provenance version')
    return dict(value)


def embedded_provenance(files):
    declarations = [json.loads(raw.decode('utf-8-sig')).get('meta', {}).get('rladpath_provenance')
                    for raw in files.values()]
    if not any(value is not None for value in declarations):
        return None
    first = validate_provenance(next(value for value in declarations if value is not None))
    if any(value != first for value in declarations):
        raise ValueError('Inconsistent or missing synthetic provenance across collections')
    return first
