"""Q-table cache of the grounded-v2 app analysis (grounded_analysis_v1). JSON only: nothing is ever unpickled.

Layout inside ONE allow-listed directory (no sub-directories):
    <key>.json.gz     gzip of canonical JSON {"schema", "key", "rows": [[decision_key, {action: value}], ...]}
    <key>.meta.json   {"schema", "key", "bytes", "sha256", "states", "created", "provenance"}

`key` is a 64-hex SHA-256 computed by the caller from dataset hash + config hash + task + seed; nothing from a request is
used as a file name. A load verifies: name pattern, directory allowlist (resolved, no symlink / junction), meta schema,
size bound, byte size and SHA-256 of the payload, gzip bound, JSON schema and the key inside the payload. Any failure is a
`CacheCorrupt` (the caller reports it and retrains); a missing pair is a plain miss (None).

Decision keys are nested tuples of str / int / bool (ADState.canonical_sort_key, failed-edge tuple, detected flag). JSON turns
tuples into lists; `_tuple` turns them back, so a loaded table is equal (==) to the trained one. Values are floats and survive
the JSON round trip exactly (repr).
"""
from __future__ import annotations

import gzip
import hashlib
import json
import os
import re
import time
from pathlib import Path

SCHEMA = 'grounded-v2-q-cache-v1'
KEY_RE = re.compile(r'[0-9a-f]{64}')
MAX_BYTES = 256 * 1024 * 1024          # compressed payload bound
MAX_INFLATED = 1024 * 1024 * 1024       # gunzip bound


class CacheCorrupt(Exception):
    """The cache pair exists but fails a check; `reason` is a short machine code."""
    def __init__(self, reason, detail=''):
        super().__init__(f'{reason}: {detail}' if detail else reason)
        self.reason = reason


def _no_link_path(path):
    """Every existing component of `path` must not be a symlink or junction."""
    p = Path(path)
    for part in [p, *p.parents]:
        if part.exists() or os.path.lexists(part):
            if part.is_symlink() or (hasattr(os.path, 'isjunction') and os.path.isjunction(part)):
                raise CacheCorrupt('link_refused', str(part))
    return p


def _paths(cache_dir, key):
    if not isinstance(key, str) or not KEY_RE.fullmatch(key):
        raise ValueError('cache key must be 64 lowercase hex characters')
    root = _no_link_path(cache_dir).resolve()
    data, meta = root / f'{key}.json.gz', root / f'{key}.meta.json'
    for p in (data, meta):
        if p.parent != root:
            raise ValueError('cache path escapes the cache directory')
    return root, data, meta


def _tuple(x):
    return tuple(_tuple(v) for v in x) if isinstance(x, list) else x


def _rows(q):
    rows = [[k, {str(a): float(v) for a, v in sorted(row.items())}] for k, row in q.items()]
    rows.sort(key=lambda r: json.dumps(r[0], separators=(',', ':')))
    return rows


def encode(q, key):
    body = {'schema': SCHEMA, 'key': key, 'rows': _rows(q)}
    return gzip.compress(json.dumps(body, sort_keys=True, separators=(',', ':')).encode('utf-8'), mtime=0)


def save(cache_dir, key, q, provenance):
    """Atomic write of payload then meta (meta last: a pair without meta is a miss, never a half-read)."""
    root, data, meta = _paths(cache_dir, key)
    root.mkdir(parents=True, exist_ok=True)
    _no_link_path(root)
    payload = encode(q, key)
    if len(payload) > MAX_BYTES:
        raise ValueError('Q-table too large for the cache')
    record = {'schema': SCHEMA, 'key': key, 'bytes': len(payload), 'sha256': hashlib.sha256(payload).hexdigest(),
              'states': len(q), 'created': time.strftime('%Y-%m-%dT%H:%M:%S%z'), 'provenance': provenance}
    for path, content in ((data, payload), (meta, json.dumps(record, indent=1, sort_keys=True).encode('utf-8'))):
        tmp = path.with_name(path.name + f'.tmp{os.getpid()}')
        tmp.write_bytes(content)
        os.replace(tmp, path)
    return record


def load(cache_dir, key):
    """(q_table, meta) on a verified hit, None on a miss; raises CacheCorrupt on any failed check."""
    root, data, meta = _paths(cache_dir, key)
    if not root.is_dir() or not meta.exists():
        return None
    if not data.exists():
        raise CacheCorrupt('payload_missing')
    for p in (data, meta):
        _no_link_path(p)
        if not p.is_file():
            raise CacheCorrupt('not_a_file', p.name)
    try:
        record = json.loads(meta.read_text(encoding='utf-8'))
    except (OSError, ValueError) as error:
        raise CacheCorrupt('meta_unreadable', str(error)) from error
    if not isinstance(record, dict) or record.get('schema') != SCHEMA or record.get('key') != key:
        raise CacheCorrupt('meta_schema')
    size = data.stat().st_size
    if not isinstance(record.get('bytes'), int) or size != record['bytes'] or size > MAX_BYTES:
        raise CacheCorrupt('size_mismatch', f'{size} != {record.get("bytes")}')
    payload = data.read_bytes()
    if hashlib.sha256(payload).hexdigest() != record.get('sha256'):
        raise CacheCorrupt('sha256_mismatch')
    try:
        with gzip.GzipFile(fileobj=__import__('io').BytesIO(payload)) as handle:
            raw = handle.read(MAX_INFLATED + 1)
        if len(raw) > MAX_INFLATED:
            raise CacheCorrupt('inflated_too_large')
        body = json.loads(raw.decode('utf-8'))
    except CacheCorrupt:
        raise
    except (OSError, ValueError, EOFError) as error:
        raise CacheCorrupt('payload_unreadable', str(error)) from error
    if not isinstance(body, dict) or body.get('schema') != SCHEMA or body.get('key') != key or not isinstance(body.get('rows'), list):
        raise CacheCorrupt('payload_schema')
    q = {}
    for row in body['rows']:
        if not (isinstance(row, list) and len(row) == 2 and isinstance(row[0], list) and isinstance(row[1], dict)):
            raise CacheCorrupt('row_schema')
        values = row[1]
        if not all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in values.values()):
            raise CacheCorrupt('value_schema')
        q[_tuple(row[0])] = {a: float(v) for a, v in values.items()}
    if len(q) != record.get('states'):
        raise CacheCorrupt('state_count_mismatch')
    return q, record
