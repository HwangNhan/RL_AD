"""R3 test-data tool: write an ADSynth JSONL export as a SharpHound-style ZIP (one <type>.json per object type with `data` + `meta`).

    python scripts/r3_make_sharphound_zip.py datasets/ad_r3.jsonl outputs/review3/sharphound/ad_r3_sharphound.zip

Purpose: exercise the real upload path (snapshot_importer -> loader -> graph -> actions) with SharpHound-shaped input at several sizes,
since no SharpHound collection is left on disk. Semantics follow SharpHound: every object carries its EFFECTIVE DACL, so ACEs an OU
passes down are written on the child objects with `IsInherited: true` (neo4j_jsonl inherit_ou_aces=True), and the extended rights
(ReadLAPSPassword, AllExtendedRights, ForceChangePassword, AddSelf) are ordinary `Aces` entries. This is synthetic data written in
SharpHound's layout, not a SharpHound collection; reports must say so.
"""
from __future__ import annotations

import json
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))

from rladpath.data import neo4j_jsonl  # noqa: E402
from rladpath.data.loader import REQUIRED_TYPES  # noqa: E402

VERSION = 5


def to_sharphound(source):
    data, report = neo4j_jsonl.convert(source, inherit_ou_aces=True)  # property types already normalised to SharpHound's
    by_id = {o['ObjectIdentifier']: o for bucket in data.values() for o in bucket}
    for ace in report['extended_aces']:
        target = by_id.get(ace['object'])
        if target is not None:
            target['Aces'].append({'PrincipalSID': ace['principal'], 'RightName': ace['right'], 'IsInherited': False})
    for bucket in REQUIRED_TYPES:
        data.setdefault(bucket, [])
    return data, report


def write_zip(data, target):
    target = Path(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    sizes = {}
    with zipfile.ZipFile(target, 'w', compression=zipfile.ZIP_DEFLATED) as archive:
        for bucket, objects in sorted(data.items()):
            body = json.dumps({'data': objects, 'meta': {'type': bucket, 'count': len(objects), 'version': VERSION, 'methods': 0}},
                              ensure_ascii=False)
            archive.writestr(f'20261101000000_{bucket}.json', body)
            sizes[bucket] = len(body.encode('utf-8'))
    return sizes


def main(source, target):
    data, report = to_sharphound(source)
    sizes = write_zip(data, target)
    print(json.dumps({'source': str(source), 'zip': str(target), 'zip_bytes': Path(target).stat().st_size,
                      'uncompressed_bytes': sum(sizes.values()), 'largest_member_bytes': max(sizes.values()),
                      'members': sizes, 'objects': {k: len(v) for k, v in data.items()}, 'ou_inheritance': report['ou_inheritance'],
                      'normalised_fields': report['normalised_fields']}, indent=1))


if __name__ == '__main__':
    main(*sys.argv[1:3])
