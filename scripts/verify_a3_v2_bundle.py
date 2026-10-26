"""Verify the A3 Real V2 incoming bundle against its top-level SHA256.csv (read-only)."""
import csv
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BUNDLE = ROOT / 'A3/A3_REAL_V2_COMPLETE_20261023'
INDEX = BUNDLE / 'SHA256.csv'


def sha256(path):
    digest = hashlib.sha256()
    with open(path, 'rb') as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b''):
            digest.update(chunk)
    return digest.hexdigest()


def verify(bundle=BUNDLE):
    index = bundle / 'SHA256.csv'
    with open(index, newline='', encoding='utf-8-sig') as handle:
        rows = list(csv.DictReader(handle))
    indexed = {row['RelativePath'] for row in rows}
    missing, size_mismatches, hash_mismatches, verified = [], [], [], 0
    for row in rows:
        path = bundle / row['RelativePath']
        if not path.is_file():
            missing.append(row['RelativePath'])
        elif path.stat().st_size != int(row['Bytes']):
            size_mismatches.append(row['RelativePath'])
        elif sha256(path).lower() != row['SHA256'].lower():
            hash_mismatches.append(row['RelativePath'])
        else:
            verified += 1
    on_disk = {p.relative_to(bundle).as_posix() for p in bundle.rglob('*') if p.is_file()}
    # The index cannot list itself.
    unindexed = sorted(on_disk - indexed - {'SHA256.csv'})
    nested_indexes = sorted(p for p in indexed if p.endswith('SHA256.csv'))
    return {
        'bundle': bundle.relative_to(ROOT).as_posix() if bundle.is_relative_to(ROOT) else str(bundle),
        'index_sha256': sha256(index),
        'indexed_files': len(rows),
        'indexed_nested_sha256_csv': len(nested_indexes),
        'indexed_non_sha256_csv': len(rows) - len(nested_indexes),
        'files_on_disk_excluding_top_level_index': len(on_disk) - 1,
        'verified_files': verified,
        'missing_files': missing,
        'size_mismatches': size_mismatches,
        'hash_mismatches': hash_mismatches,
        'unindexed_files': unindexed,
        'pass': verified == len(rows) and not (missing or size_mismatches or hash_mismatches or unindexed),
    }


if __name__ == '__main__':
    report = verify()
    print(json.dumps(report, indent=2))
    if len(sys.argv) > 1:
        Path(sys.argv[1]).parent.mkdir(parents=True, exist_ok=True)
        Path(sys.argv[1]).write_text(json.dumps(report, indent=2), encoding='utf-8')
    sys.exit(0 if report['pass'] else 1)
