"""Validation of stable artifact identifiers."""
import re

def artifact_id(value):
    if not isinstance(value, str) or not re.fullmatch(r'[A-Za-z0-9_.-]+', value) or value in ('.', '..'):
        raise ValueError(f'Invalid artifact identifier: {value}')
    return value
