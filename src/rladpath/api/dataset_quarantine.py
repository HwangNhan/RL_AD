"""Recoverable dataset deletion: move into quarantine, write an append-only audit trail, restore on request.

"Delete" no longer unlinks anything. The dataset's config, its backing directory (and best-effort derived outputs) are MOVED under
`<trash>/<transaction id>/items/`, next to a sealed `tombstone.json` that records what was moved, where it came from and its hashes. Every event
(`delete_started`, `quarantined`, `delete_failed`, `restored`, `purged`) is appended to `<trash>/audit.jsonl`, each line chained to the previous one by
its sha256, so removing or editing a line is detectable. The trash lives OUTSIDE the directories that were moved.

No identity is recorded: the system has no trustworthy authentication, so an actor field would be invented. Only what the system itself knows is stored
(transaction id, dataset id, UTC time, hashes, paths, an optional correlation id supplied by the caller, the outcome and warnings).
Restore refuses to overwrite anything, verifies hashes first, and is not repeatable. Nothing is ever restored from a hash alone.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path

SCHEMA = 'rladpath-dataset-tombstone-v1'
TRANSACTION = re.compile(r'[0-9a-f]{32}')


class QuarantineError(Exception):
    """`code` is stable for callers: not_found | already_restored | restore_target_exists | hash_mismatch | move_failed | tombstone_corrupt | invalid_transaction."""

    def __init__(self, code, message, status=409):
        super().__init__(message)
        self.code, self.status = code, status


def file_sha256(path):
    digest = hashlib.sha256()
    with open(path, 'rb') as handle:
        for block in iter(lambda: handle.read(1 << 20), b''):
            digest.update(block)
    return digest.hexdigest()


def tree_sha256(path):
    """Digest of a file, or of a directory: every relative path with its content hash, in sorted order."""
    path = Path(path)
    if path.is_file():
        return file_sha256(path)
    entries = [[p.relative_to(path).as_posix(), file_sha256(p)] for p in sorted(path.rglob('*')) if p.is_file()]
    return hashlib.sha256(json.dumps(entries, separators=(',', ':')).encode('utf-8')).hexdigest()


def _canonical(body):
    return json.dumps(body, sort_keys=True, ensure_ascii=False, separators=(',', ':'))


def _seal(body):
    return {'schema': SCHEMA, 'sha256': hashlib.sha256(_canonical(body).encode('utf-8')).hexdigest(), 'body': body}


def _write_atomic(path, payload):
    temporary = Path(path).with_name(Path(path).name + '.tmp')
    with open(temporary, 'w', encoding='utf-8') as handle:
        handle.write(json.dumps(payload, ensure_ascii=False, indent=1))
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(temporary, path)


def _read_tombstone(directory):
    try:
        raw = json.loads((Path(directory) / 'tombstone.json').read_text(encoding='utf-8'))
        body = raw['body']
        if raw.get('schema') != SCHEMA or raw.get('sha256') != hashlib.sha256(_canonical(body).encode('utf-8')).hexdigest():
            raise ValueError('seal')
        return body
    except (OSError, ValueError, KeyError) as error:
        raise QuarantineError('tombstone_corrupt', 'Tombstone không đọc được hoặc đã bị sửa; không tự khôi phục.', 409) from error


def _utc(now):
    return (now() if now else datetime.now(timezone.utc)).isoformat()


def audit(trash_root, event, **fields):
    """Append one chained line. Never rewrites an earlier line."""
    trash_root = Path(trash_root)
    trash_root.mkdir(parents=True, exist_ok=True)
    log = trash_root / 'audit.jsonl'
    previous = '0' * 64
    if log.is_file():
        lines = log.read_text(encoding='utf-8').splitlines()
        if lines:
            previous = json.loads(lines[-1])['sha256']
    record = {'event': event, 'previous': previous, **fields}
    record['sha256'] = hashlib.sha256(_canonical(record).encode('utf-8')).hexdigest()
    with open(log, 'a', encoding='utf-8') as handle:
        handle.write(json.dumps(record, ensure_ascii=False) + '\n')
        handle.flush()
        os.fsync(handle.fileno())
    return record


def audit_is_intact(trash_root):
    log = Path(trash_root) / 'audit.jsonl'
    previous = '0' * 64
    if not log.is_file():
        return True
    for line in log.read_text(encoding='utf-8').splitlines():
        record = json.loads(line)
        claimed = record.pop('sha256')
        if record['previous'] != previous or hashlib.sha256(_canonical(record).encode('utf-8')).hexdigest() != claimed:
            return False
        previous = claimed
    return True


def _default_move(source, destination):
    os.replace(source, destination)   # resolved at call time, on the same filesystem, so a move is atomic


def quarantine(dataset_id, items, trash_root, *, source=None, correlation_id=None, now=None, move=None):
    """Move `items` ([{'kind': 'config'|'backing'|'derived', 'path': Path, 'required': bool}]) into quarantine. Returns the tombstone body.
    A required item that cannot be moved rolls everything back and raises QuarantineError('move_failed'); an optional (derived) one becomes a warning."""
    move = move or _default_move
    trash_root = Path(trash_root)
    transaction = uuid.uuid4().hex
    directory = trash_root / transaction
    present = [dict(item, path=Path(item['path'])) for item in items if Path(item['path']).exists()]
    recorded = [{'kind': item['kind'], 'required': bool(item.get('required')), 'original_path': str(item['path']),
                 'quarantine_path': str(directory / 'items' / f"{index}_{item['kind']}" / item['path'].name), 'sha256': tree_sha256(item['path']),
                 'is_directory': item['path'].is_dir()} for index, item in enumerate(present)]
    directory.mkdir(parents=True)
    audit(trash_root, 'delete_started', transaction_id=transaction, dataset_id=dataset_id, at=_utc(now), correlation_id=correlation_id)
    moved, warnings = [], []
    try:
        for record in recorded:
            target = Path(record['quarantine_path'])
            target.parent.mkdir(parents=True, exist_ok=True)
            try:
                move(record['original_path'], target)
                moved.append(record)
            except OSError as error:
                if record['required']:
                    raise
                warnings.append(f"Không chuyển được {record['kind']} {Path(record['original_path']).name}: {error}")
                record['moved'] = False
    except OSError as error:
        for record in reversed(moved):
            try:
                move(record['quarantine_path'], record['original_path'])
            except OSError:
                warnings.append(f"Không hoàn tác được {record['original_path']}; dữ liệu nằm ở {record['quarantine_path']}")
        audit(trash_root, 'delete_failed', transaction_id=transaction, dataset_id=dataset_id, at=_utc(now), reason=str(error), warnings=warnings)
        raise QuarantineError('move_failed', f'Không chuyển được dữ liệu vào thùng rác, đã hoàn tác: {error}', 500) from error
    body = {'transaction_id': transaction, 'dataset_id': dataset_id, 'at_utc': _utc(now), 'status': 'quarantined', 'items': [r for r in recorded if r.get('moved', True)],
            'config_sha256': next((r['sha256'] for r in recorded if r['kind'] == 'config'), None),
            'backing_sha256': next((r['sha256'] for r in recorded if r['kind'] == 'backing'), None), 'source': source or {},
            'correlation_id': correlation_id, 'result': 'quarantined', 'warnings': warnings, 'actor': None,
            'actor_note': 'not recorded: the system has no trustworthy authentication'}
    _write_atomic(directory / 'tombstone.json', _seal(body))
    audit(trash_root, 'quarantined', transaction_id=transaction, dataset_id=dataset_id, at=body['at_utc'], tombstone_sha256=_seal(body)['sha256'])
    return body


def restore(transaction_id, trash_root, *, now=None, move=None, before_move=None):
    """Put a quarantined dataset back. Refuses when anything is in the way, when a hash no longer matches, or when it was already restored."""
    move = move or _default_move
    if not isinstance(transaction_id, str) or not TRANSACTION.fullmatch(transaction_id):
        raise QuarantineError('invalid_transaction', 'Mã giao dịch không hợp lệ.', 422)
    directory = Path(trash_root) / transaction_id
    if not (directory / 'tombstone.json').is_file():
        raise QuarantineError('not_found', 'Không có giao dịch xóa này.', 404)
    body = _read_tombstone(directory)
    if (directory / 'restored.json').is_file():
        raise QuarantineError('already_restored', 'Giao dịch này đã được khôi phục.', 409)
    for item in body['items']:
        if Path(item['original_path']).exists():
            raise QuarantineError('restore_target_exists', f"Đường dẫn gốc đã tồn tại, không ghi đè: {item['original_path']}", 409)
        if not Path(item['quarantine_path']).exists() or tree_sha256(item['quarantine_path']) != item['sha256']:
            raise QuarantineError('hash_mismatch', f"Nội dung trong thùng rác không khớp hash đã ghi: {item['kind']}", 409)
    if before_move:
        before_move()
    done = []
    try:
        for item in body['items']:
            Path(item['original_path']).parent.mkdir(parents=True, exist_ok=True)
            move(item['quarantine_path'], item['original_path'])
            done.append(item)
    except OSError as error:
        for item in reversed(done):
            try:
                move(item['original_path'], item['quarantine_path'])
            except OSError:
                pass
        raise QuarantineError('move_failed', f'Không khôi phục được, đã hoàn tác: {error}', 500) from error
    at = _utc(now)
    _write_atomic(directory / 'restored.json', {'transaction_id': transaction_id, 'at_utc': at})
    audit(trash_root, 'restored', transaction_id=transaction_id, dataset_id=body['dataset_id'], at=at)
    return {'transaction_id': transaction_id, 'dataset_id': body['dataset_id'], 'status': 'restored', 'at_utc': at,
            'config_path': next((i['original_path'] for i in body['items'] if i['kind'] == 'config'), None)}


def read_deletion(transaction_id, trash_root):
    if not isinstance(transaction_id, str) or not TRANSACTION.fullmatch(transaction_id):
        raise QuarantineError('invalid_transaction', 'Mã giao dịch không hợp lệ.', 422)
    directory = Path(trash_root) / transaction_id
    if not (directory / 'tombstone.json').is_file():
        raise QuarantineError('not_found', 'Không có giao dịch xóa này.', 404)
    body = _read_tombstone(directory)
    return {**body, 'restored': (directory / 'restored.json').is_file()}


def list_deletions(trash_root):
    root = Path(trash_root)
    rows = []
    if root.is_dir():
        for directory in sorted(p for p in root.iterdir() if p.is_dir() and TRANSACTION.fullmatch(p.name)):
            if (directory / 'tombstone.json').is_file():
                body = _read_tombstone(directory)
                rows.append({'transaction_id': body['transaction_id'], 'dataset_id': body['dataset_id'], 'at_utc': body['at_utc'],
                             'restored': (directory / 'restored.json').is_file(), 'warnings': body['warnings']})
            else:
                rows.append({'transaction_id': directory.name, 'dataset_id': None, 'at_utc': None, 'restored': False, 'incomplete': True, 'warnings': []})
    return rows


def purge(transaction_id, trash_root, *, confirm_tombstone_sha256, now=None):
    """Permanent removal of a quarantined transaction. Not exposed in the UI; needs the exact tombstone hash as a confirmation."""
    directory = Path(trash_root) / transaction_id
    read_deletion(transaction_id, trash_root)
    raw = json.loads((directory / 'tombstone.json').read_text(encoding='utf-8'))
    if raw['sha256'] != confirm_tombstone_sha256:
        raise QuarantineError('hash_mismatch', 'Xác nhận không khớp tombstone; không xóa vĩnh viễn.', 409)
    import shutil
    shutil.rmtree(directory / 'items', ignore_errors=False)
    audit(trash_root, 'purged', transaction_id=transaction_id, dataset_id=raw['body']['dataset_id'], at=_utc(now))
    return {'transaction_id': transaction_id, 'status': 'purged'}
