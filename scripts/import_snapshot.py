"""Import or verify SharpHound snapshots without executing graph/RL workflows."""
import argparse
from dataclasses import asdict
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from rladpath.data.snapshot_importer import ImportLimits, import_snapshot, inspect_zip, verify_snapshot
from rladpath.data.snapshot_manifest import COLLECTION_FIELDS, SNAPSHOT_ROLES, read_snapshot_yaml


def normalize_metadata(raw):
    if not isinstance(raw, dict):
        return raw
    norm = {}
    if 'scenario_id' in raw and isinstance(raw['scenario_id'], str) and raw['scenario_id'].strip():
        norm['scenario_id'] = raw['scenario_id']
    if 'availability' in raw and isinstance(raw['availability'], dict):
        norm['availability'] = raw['availability']
    if 'expected_semantic_changes' in raw and isinstance(raw['expected_semantic_changes'], list):
        norm['expected_semantic_changes'] = raw['expected_semantic_changes']
    if 'collection' in raw and isinstance(raw['collection'], dict):
        c = raw['collection']
        norm_c = {}
        for f in COLLECTION_FIELDS:
            if f in c and c[f] is not None:
                norm_c[f] = c[f]
        if 'sharphound_file_version' in c and 'sharphound_version' not in norm_c:
            norm_c['sharphound_version'] = f"v{c['sharphound_file_version']}"
        if norm_c:
            norm['collection'] = norm_c
    return norm if norm else None


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--stage',choices=['A3','AD_SNAPSHOT'],default='AD_SNAPSHOT')
    parser.add_argument('--snapshot',choices=SNAPSHOT_ROLES,default='standalone')
    parser.add_argument('--zip',dest='source')
    parser.add_argument('--output')
    parser.add_argument('--dataset-id')
    parser.add_argument('--metadata',help='YAML/JSON collection metadata; no identity/review overrides')
    parser.add_argument('--verify-only',action='store_true')
    defaults=asdict(ImportLimits())
    for field,value in defaults.items():parser.add_argument('--'+field.replace('_','-'),type=int,default=value)
    args=parser.parse_args(argv)
    if args.source:
        if args.verify_only and (args.output or args.metadata or args.dataset_id):
            parser.error('ZIP verify-only does not accept output, metadata or dataset-id')
        if not args.verify_only and not args.output:parser.error('Import requires --output')
    elif not (args.verify_only and args.output and not any([args.metadata,args.dataset_id])):
        parser.error('Use ZIP import, ZIP --verify-only, or --output SNAPSHOT --verify-only')
    try:
        limits=ImportLimits(**{field:getattr(args,field) for field in defaults})
        if args.source and args.verify_only:
            inspected=inspect_zip(args.source,limits=limits)
            result={'mode':'verify_zip','passed':True,'source_zip_sha256':inspected.sha256,
                    'file_count':len(inspected.files),'object_counts':inspected.object_counts,'limits':asdict(limits),
                    'review_status':'pending_review'}
        else:
            if args.source:
                metadata=normalize_metadata(read_snapshot_yaml(args.metadata)) if args.metadata else None
                manifest=import_snapshot(args.source,args.output,stage=args.stage,snapshot_role=args.snapshot,
                                         dataset_id=args.dataset_id,metadata=metadata,limits=limits)
            else:manifest=verify_snapshot(args.output,limits=limits)
            result={'mode':'import' if args.source else 'verify_snapshot','passed':True,
                    'output':str(Path(args.output).resolve()),'manifest':manifest,
                    'note':'Integrity/schema passed; collection and ground truth still require review.'}
        print(json.dumps(result,ensure_ascii=True,indent=2));return 0
    except (ValueError,OSError) as exc:
        print(json.dumps({'passed':False,'error':str(exc)},ensure_ascii=True),file=sys.stderr);return 1


if __name__=='__main__':raise SystemExit(main())
