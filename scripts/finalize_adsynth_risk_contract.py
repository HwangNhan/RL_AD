"""Finalize risk metadata for an already locked ADSynth task protocol."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from rladpath.evaluation.adsynth_discovery import parameterize_protocol_risk


def atomic_json(path: Path, value):
    temporary=path.with_suffix(path.suffix+'.tmp')
    temporary.write_text(json.dumps(value,indent=2)+'\n',encoding='utf-8')
    temporary.replace(path)


def main(argv=None):
    parser=argparse.ArgumentParser()
    parser.add_argument('--run-dir',type=Path,required=True)
    parser.add_argument('--action-catalog',type=Path,required=True)
    args=parser.parse_args(argv)
    protocol_path=args.run_dir/'protocol.json';manifest_path=args.run_dir/'discovery_manifest.json'
    protocol=json.loads(protocol_path.read_text(encoding='utf-8'))
    catalog=json.loads(args.action_catalog.read_text(encoding='utf-8'))
    actions={row['id']:row for row in catalog.get('items',[])}
    risk=parameterize_protocol_risk(protocol,actions)
    atomic_json(args.run_dir/'risk_profile.json',risk)
    atomic_json(protocol_path,protocol)
    manifest=json.loads(manifest_path.read_text(encoding='utf-8'))
    for name in ('protocol.json','risk_profile.json'):
        manifest['files'][name]=hashlib.sha256((args.run_dir/name).read_bytes()).hexdigest()
    manifest['risk_profile_fingerprint']=risk['fingerprint']
    atomic_json(manifest_path,manifest)
    print(json.dumps({'tasks':risk['task_count'],'parameterized_tasks':risk['parameterized_task_count'],
        'actions':risk['action_count'],'risk_profile_fingerprint':risk['fingerprint']},indent=2))
    return 0


if __name__=='__main__':raise SystemExit(main())
