"""Read-only comparison of the prior/current parser on a ZIP-resolved registered AD Lab snapshot.

Names below identify the user's acceptance case only; no production selector imports this script.
"""
from collections import Counter
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import zipfile

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from rladpath.actions.action_model import build_action_candidates
from rladpath.data.loader import load_dataset
from rladpath.data.manifest import verify_manifest
from rladpath.graph.capability_graph import build_multigraph, is_local_administrators
from rladpath.graph_cache import PARSER_VERSION
from rladpath.experiment_v2.unified_v22 import training_policy, verify_frozen

AUDIT = ROOT / 'outputs/manual_parser_stabilization/20261027_implementation'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    matches = []
    for path in (ROOT / 'configs/datasets').glob('*.yaml'):
        config = yaml.safe_load(path.read_text(encoding='utf-8-sig'))
        directory = ROOT / config['dataset_dir']
        try:
            users = list(directory.glob('*_users.json'))
            computers = list(directory.glob('*_computers.json'))
            if len(users) != 1 or len(computers) != 1: continue
            nodes = json.loads(users[0].read_text(encoding='utf-8-sig'))['data'] + json.loads(computers[0].read_text(encoding='utf-8-sig'))['data']
        except (OSError, ValueError):
            continue  # unrelated inaccessible registry inputs are not used
        entries = [n for n in nodes if n.get('Properties', {}).get('name', '').split('@')[0].upper() == 'RL1.ENTRY']
        targets = [n for n in nodes if n.get('Properties', {}).get('name', '').split('.')[0].upper() == 'RLAD-WIN02']
        if len(entries) == len(targets) == 1:
            matches.append((path, config, entries[0], targets[0]))
    if len(matches) != 1: raise RuntimeError(f'Expected one unambiguous registered case, got {len(matches)}')
    path, config, entry_record, target_record = matches[0]
    manifest_path = ROOT / config['manifest']
    manifest = yaml.safe_load(manifest_path.read_text(encoding='utf-8-sig'))
    directory = ROOT / config['dataset_dir']
    assert verify_manifest(directory, manifest_path)[0]
    source = manifest_path.parent / 'source' / manifest['integrity']['source_zip_name']
    assert sha(source) == manifest['integrity']['source_zip_sha256']
    with zipfile.ZipFile(source) as archive:
        for name, digest in manifest['integrity']['json_sha256'].items():
            members = [n for n in archive.namelist() if Path(n).name == name]
            assert len(members) == 1 and hashlib.sha256(archive.read(members[0])).hexdigest() == digest
    data = load_dataset(directory, manifest_path)
    old_source = subprocess.check_output(['git', '-c', f'safe.directory={ROOT.as_posix()}',
        'show', 'af3bb64:src/rladpath/graph/capability_graph.py'], cwd=ROOT)
    old_module = {}
    exec(compile(old_source, 'baseline-capability-graph', 'exec'), old_module)
    old = old_module['build_multigraph'](data, action_model_version=config['action_model_version'])
    new = build_multigraph(data, action_model_version=config['action_model_version'])
    old_actions, actions = build_action_candidates(old), build_action_candidates(new)
    def relation_counts(graph):return dict(Counter(d['relation'] for _, _, d in graph.edges(data=True)))
    def pairs(graph):return {(s, t) for s, t, d in graph.edges(data=True) if d['relation'] == 'AdminTo'}
    removed, added = pairs(old) - pairs(new), pairs(new) - pairs(old)
    records = []
    for computer in data['computers']:
        cid = computer['ObjectIdentifier']
        for group in computer.get('LocalGroups', []):
            old_accept = group.get('ObjectIdentifier', '').endswith('-544') or 'administrators' in group.get('Name', '').lower()
            new_accept = is_local_administrators(group.get('ObjectIdentifier'), cid)
            if old_accept != new_accept:
                records.append({'computer_id': cid, 'computer_name': computer['Properties']['name'],
                    'source_file': data.sources['computers'], 'local_group_record': group,
                    'old_accepted': old_accept, 'new_accepted': new_accept})
    entry, target = entry_record['ObjectIdentifier'], target_record['ObjectIdentifier']
    def named(pair):return {'source': pair[0], 'source_name': new.nodes[pair[0]]['name'],
                           'target': pair[1], 'target_name': new.nodes[pair[1]]['name']}
    direct = [{'source': s, 'target': t, **d} for s, t, d in new.edges(data=True) if s == entry or t == target]
    # No pinned hash is silently migrated. A pin requires the matching production hash verifier, not a guess.
    pinned = config.get('graph_sha256') or manifest.get('graph_sha256') or manifest.get('integrity', {}).get('graph_sha256')
    frozen, _, _ = verify_frozen()
    report = {'dataset_id': config['dataset_id'], 'config_path': path.relative_to(ROOT).as_posix(),
        'source_zip': source.relative_to(ROOT).as_posix(), 'source_zip_sha256': sha(source),
        'parser_version': PARSER_VERSION, 'old_parser_source_commit': 'af3bb64',
        'old_parser_source_sha256': hashlib.sha256(old_source).hexdigest(),
        'new_parser_source_sha256': sha(ROOT / 'src/rladpath/graph/capability_graph.py'),
        'old': {'nodes': len(old), 'edges': old.number_of_edges(), 'relations': relation_counts(old),
                'actions': len(old_actions), 'action_types': dict(Counter(a['type'] for a in old_actions.values()))},
        'new': {'nodes': len(new), 'edges': new.number_of_edges(), 'relations': relation_counts(new),
                'actions': len(actions), 'action_types': dict(Counter(a['type'] for a in actions.values()))},
        'admin_removed': [named(p) for p in sorted(removed)], 'admin_added': [named(p) for p in sorted(added)],
        'source_evidence': records, 'entry': entry, 'target': target,
        'entry_record': entry_record, 'target_record': target_record, 'case_relations': direct,
        'collection_limitations': manifest.get('collection'), 'pinned_graph_sha256': pinned,
        'training_policy': training_policy(config, actions), 'frozen_verification': frozen,
        'live_run_blocker': 'pinned graph requires explicit comparison/migration approval' if pinned else None}
    other_old = Counter((s, t, json.dumps(d, sort_keys=True)) for s, t, d in old.edges(data=True) if d['relation'] != 'AdminTo')
    other_new = Counter((s, t, json.dumps(d, sort_keys=True)) for s, t, d in new.edges(data=True) if d['relation'] != 'AdminTo')
    report['other_relations_unchanged'] = other_old == other_new
    report['node_attributes_unchanged'] = dict(old.nodes(data=True)) == dict(new.nodes(data=True))
    assert report['other_relations_unchanged'] and report['node_attributes_unchanged']
    (AUDIT / 'graph_diff.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({k: report[k] for k in ('dataset_id', 'old', 'new', 'admin_removed', 'admin_added', 'live_run_blocker')}, ensure_ascii=True, indent=2))


if __name__ == '__main__':main()
