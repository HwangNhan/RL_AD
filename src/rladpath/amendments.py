"""Versioned source amendments for fingerprinted files (reliability/performance only, no scientific change).

A locked config keeps recording the ORIGINAL hash of a source file; it is never edited. When that file is changed
under an approved amendment, `configs/amendments/<id>/amendment.yaml` records, per file:
    path, old_sha256 (= the hash the locked configs record), new_sha256 (= the current file), legacy_copy
and `legacy_sources/<path>` keeps the original bytes. A verifier accepts the current file only if:
    * it still matches the locked hash  -> 'locked_match', or
    * an amendment lists exactly (old = locked hash, new = current hash), the amendment's own manifest hash is
      intact, and the legacy copy still hashes to the locked value -> 'amendment_verified'.
Anything else fails closed.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import yaml

CODE_ROOT = Path(__file__).resolve().parents[2]
AMENDMENTS_DIR = 'configs/amendments'


def sha256_file(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def manifest_hash(manifest):
    body = {k: v for k, v in manifest.items() if k != 'manifest_sha256'}
    return hashlib.sha256(json.dumps(body, sort_keys=True, default=str).encode()).hexdigest()


def load_amendments(root=CODE_ROOT):
    """Every amendment manifest, with a flag saying whether its own hash and legacy copies are intact."""
    rows = []
    base = Path(root) / AMENDMENTS_DIR
    for path in sorted(base.glob('*/amendment.yaml')) if base.is_dir() else []:
        manifest = yaml.safe_load(path.read_text(encoding='utf-8')) or {}
        intact = manifest.get('manifest_sha256') == manifest_hash(manifest)
        for entry in manifest.get('files', []):
            legacy = path.parent / entry.get('legacy_copy', '')
            entry['_legacy_ok'] = legacy.is_file() and sha256_file(legacy) == entry.get('old_sha256')
            # The patch baseline (what the amendment was patched from) is fingerprinted too; absent means none was declared.
            baseline = path.parent / entry['patch_baseline'] if entry.get('patch_baseline') else None
            entry['_patch_ok'] = baseline is None or (baseline.is_file() and sha256_file(baseline) == entry.get('patch_baseline_sha256'))
        rows.append({'id': manifest.get('id'), 'path': path, 'manifest': manifest, 'intact': intact})
    return rows


def deadline_reached(audit):
    """Gate rows cut off by a shared deadline are incomplete (see v22.audit_task22)."""
    return str((audit or {}).get('rejection_reason') or '').startswith('deadline_reached')


def check(rel_path, recorded_sha256, root=CODE_ROOT, source_root=None):
    """('locked_match' | 'amendment_verified:<id>', None) on success, (None, reason) on failure.

    `root` locates the amendments (code tree); `source_root` locates the file being verified (defaults to root).
    """
    actual_path = Path(source_root or root) / rel_path
    if not actual_path.is_file():
        return None, 'missing'
    actual = sha256_file(actual_path)
    if actual == recorded_sha256:
        return 'locked_match', None
    for amendment in load_amendments(root):
        for entry in amendment['manifest'].get('files', []):
            if entry.get('path') != rel_path:
                continue
            if entry.get('old_sha256') == recorded_sha256 and entry.get('new_sha256') == actual:
                if not amendment['intact']:
                    return None, f"amendment {amendment['id']} manifest hash broken"
                if not entry.get('_legacy_ok'):
                    return None, f"amendment {amendment['id']} legacy copy missing or altered"
                if not entry.get('_patch_ok', True):
                    return None, f"amendment {amendment['id']} patch baseline missing or altered"
                return f"amendment_verified:{amendment['id']}", None
    return None, 'hash mismatch and no matching amendment'
