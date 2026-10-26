"""Canonical Review 2 release: one pointer, one manifest, one SHA256.csv, fail-closed reading.

The release only contains small derived files (JSON/CSV/Markdown) built from existing, hash-checked artifacts. Reading it
re-verifies the pointer, the manifest, every declared file, SHA256.csv and the hashes of the source artifacts it was built from.
There is no fallback to any older artifact.
"""
from __future__ import annotations

import csv
import io
import json
from pathlib import Path
from typing import Any

from rladpath.artifact_integrity import ArtifactIntegrityError, file_sha256

POINTER_SCHEMA = 'rladpath.review2-current.v1'
MANIFEST_SCHEMA = 'rladpath.review2-manifest.v1'
REQUIRED_FILES = ('summary.json', 'method_comparison.csv', 'choke_point_metrics.csv', 'structural_clusters.csv',
                  'a3_validation.json', 'limitations.json', 'README.md')


def _safe(run_dir: Path, relative: str) -> Path:
    if not isinstance(relative, str) or not relative or '\\' in relative or relative.startswith('/'):
        raise ArtifactIntegrityError('Invalid release file path')
    candidate = (run_dir / relative).resolve()
    if not candidate.is_relative_to(run_dir.resolve()):
        raise ArtifactIntegrityError('Release file escapes the run directory')
    return candidate


def sha256_csv(rows: dict[str, str]) -> str:
    out = io.StringIO()
    writer = csv.writer(out, lineterminator='\n')
    writer.writerow(['RelativePath', 'SHA256'])
    for path in sorted(rows):
        writer.writerow([path, rows[path]])
    return out.getvalue()


def publish(release_root: Path, run_id: str, sources: dict[str, str]) -> dict[str, Any]:
    """Write manifest.json, SHA256.csv and the current pointer for an already written run directory."""
    run_dir = (release_root / run_id).resolve()
    if not run_dir.is_dir() or run_dir.parent != release_root.resolve():
        raise ArtifactIntegrityError('Release run directory does not exist')
    files = {p.relative_to(run_dir).as_posix(): file_sha256(p) for p in sorted(run_dir.rglob('*'))
             if p.is_file() and p.name not in ('manifest.json', 'SHA256.csv')}
    missing = [f for f in REQUIRED_FILES if f not in files]
    if missing:
        raise ArtifactIntegrityError('Release files missing: ' + ', '.join(missing))
    manifest = {'schema_version': MANIFEST_SCHEMA, 'run_id': run_id, 'required_files': list(REQUIRED_FILES), 'files': files,
                'sources': sources}
    (run_dir / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf-8')
    all_files = {**files, 'manifest.json': file_sha256(run_dir / 'manifest.json')}
    (run_dir / 'SHA256.csv').write_text(sha256_csv(all_files), encoding='utf-8')
    pointer = {'schema_version': POINTER_SCHEMA, 'run_id': run_id, 'manifest_sha256': all_files['manifest.json'],
               'sha256_csv_sha256': file_sha256(run_dir / 'SHA256.csv'), 'validated': True}
    temporary = release_root / 'current.json.tmp'
    temporary.write_text(json.dumps(pointer, indent=2) + '\n', encoding='utf-8')
    temporary.replace(release_root / 'current.json')
    return pointer


def validate(release_root: Path, project_root: Path) -> tuple[dict[str, Any], dict[str, Any], Path]:
    """Return (pointer, manifest, run_dir) or raise FileNotFoundError / ArtifactIntegrityError."""
    pointer_path = release_root / 'current.json'
    if not pointer_path.is_file():
        raise FileNotFoundError('No Review 2 release has been published')
    pointer = json.loads(pointer_path.read_text(encoding='utf-8'))
    if pointer.get('schema_version') != POINTER_SCHEMA or pointer.get('validated') is not True:
        raise ArtifactIntegrityError('Release pointer schema or validation state is invalid')
    run_id = pointer.get('run_id')
    if not isinstance(run_id, str) or not run_id or not all(c.isalnum() or c in '_-' for c in run_id):
        raise ArtifactIntegrityError('Invalid release run ID')
    run_dir = (release_root / run_id).resolve()
    if not run_dir.is_dir() or run_dir.parent != release_root.resolve():
        raise ArtifactIntegrityError('Release pointer references a missing run')
    manifest_path = run_dir / 'manifest.json'
    if not manifest_path.is_file() or file_sha256(manifest_path) != pointer.get('manifest_sha256'):
        raise ArtifactIntegrityError('Release manifest is missing or its SHA-256 does not match')
    sums_path = run_dir / 'SHA256.csv'
    if not sums_path.is_file() or file_sha256(sums_path) != pointer.get('sha256_csv_sha256'):
        raise ArtifactIntegrityError('SHA256.csv is missing or its SHA-256 does not match')
    manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    if manifest.get('schema_version') != MANIFEST_SCHEMA or manifest.get('run_id') != run_id:
        raise ArtifactIntegrityError('Release manifest schema or run mismatch')
    files = manifest.get('files')
    if manifest.get('required_files') != list(REQUIRED_FILES) or not isinstance(files, dict):
        raise ArtifactIntegrityError('Release manifest required-file contract mismatch')
    for name in REQUIRED_FILES:
        if name not in files:
            raise ArtifactIntegrityError(f'Required release file missing from manifest: {name}')
    for relative, expected in files.items():
        path = _safe(run_dir, relative)
        if not path.is_file() or file_sha256(path) != expected:
            raise ArtifactIntegrityError(f'Release file missing or SHA-256 mismatch: {relative}')
    listed = {row['RelativePath']: row['SHA256'] for row in csv.DictReader(io.StringIO(sums_path.read_text(encoding='utf-8')))}
    if listed != {**files, 'manifest.json': pointer['manifest_sha256']}:
        raise ArtifactIntegrityError('SHA256.csv does not match the manifest')
    for relative, expected in (manifest.get('sources') or {}).items():
        source = (project_root / relative).resolve()
        if not source.is_relative_to(project_root.resolve()) or not source.is_file() or file_sha256(source) != expected:
            raise ArtifactIntegrityError(f'Source artifact changed or missing: {relative}')
    summary = json.loads((run_dir / 'summary.json').read_text(encoding='utf-8'))
    if summary.get('run_id') != run_id:
        raise ArtifactIntegrityError('Summary run ID does not match the pointer')
    return pointer, manifest, run_dir


def load_current(release_root: Path, project_root: Path) -> dict[str, Any]:
    pointer, manifest, run_dir = validate(release_root, project_root)
    read = lambda name: json.loads((run_dir / name).read_text(encoding='utf-8'))  # noqa: E731
    rows = lambda name: list(csv.DictReader(io.StringIO((run_dir / name).read_text(encoding='utf-8'))))  # noqa: E731
    return {'run_id': pointer['run_id'], 'manifest_sha256': pointer['manifest_sha256'],
            'sha256_csv_sha256': pointer['sha256_csv_sha256'], 'summary': read('summary.json'),
            'method_comparison': rows('method_comparison.csv'), 'choke_point_metrics': rows('choke_point_metrics.csv'),
            'structural_clusters': rows('structural_clusters.csv'), 'a3_validation': read('a3_validation.json'),
            'limitations': read('limitations.json'), 'sources': manifest['sources']}
