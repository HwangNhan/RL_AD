"""Build a deterministic SYNTHETIC SharpHound-shaped ZIP from the V2 ADSynth dataset (for demo UAT only).

Uses the exact conversion proven in tests/test_goal_a_v4_sharphound_parity.py: research_loaded_data + topology ChildObjects/Links.
Not a real AD capture. No A3. Does not change any scientific file.
usage: python scripts/r3_probes/v4_build_demo_fixture.py <out_dir>
"""
import hashlib
import io
import json
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'src'))
from rladpath.env.goal_a_v3.facts import research_loaded_data
from rladpath.env.goal_a_v4.facts import facts_from_sharphound
from rladpath.env.goal_a_v4.mdp import shortest_witness
from rladpath.env.goal_a_v4.slice import build_goal_slice, replay_full_witness
from rladpath.env.goal_a_v4 import task_profiles as tp
from rladpath.env.goal_a_v4.topology_ingest import topology_from_adsynth

DATASET = ROOT / 'datasets/ad_final_adsynth_v2.jsonl'
PLAN = ROOT / 'outputs/review3/rl_goal_a_v4_completion_v1/codex_patch/TASK_PLAN_V4.json'
COLLECTIONS = ['users', 'groups', 'computers', 'domains', 'gpos', 'ous', 'containers']


def build_loaded():
    loaded, _ = research_loaded_data(DATASET)
    source = topology_from_adsynth(DATASET)
    objects = {x['ObjectIdentifier']: x for rows in loaded.values() for x in rows}
    for parent, child in source.contains:
        if parent in objects and child in objects:
            objects[parent].setdefault('ChildObjects', []).append({'ObjectIdentifier': child, 'ObjectType': 'Unknown'})
    for link in source.links:
        gpo, parent, enforced = link[0], link[1], link[2]
        if parent in objects and gpo in objects:
            objects[parent].setdefault('Links', []).append({'GUID': gpo, 'IsEnforced': bool(enforced)})
    return loaded


def zip_bytes(loaded):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for kind in COLLECTIONS:
            rows = loaded.get(kind, [])
            doc = {'meta': {'type': kind, 'version': 5, 'count': len(rows)}, 'data': rows}
            info = zipfile.ZipInfo(filename=f'sample_{kind}.json', date_time=(1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o600 << 16
            z.writestr(info, json.dumps(doc, sort_keys=True, separators=(',', ':'), ensure_ascii=False))
    return buf.getvalue()


def main(out_dir):
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    loaded = build_loaded()
    # verify the registered FULL_PROFILE task has a full-model replayable witness on these facts
    plan = json.loads(PLAN.read_text(encoding='utf-8'))['tasks']
    full = next(t for t in plan if t['profile'] == 'FULL_PROFILE')
    facts = facts_from_sharphound(loaded)
    base, _ = build_goal_slice(facts, full['entry'], full['target'], full['horizon'])
    base = tp.apply_profile(base, tp.FULL_PROFILE)
    witness, _ = shortest_witness(base, full['horizon'])
    if not witness:
        raise SystemExit('FULL task has no witness on sharphound-shaped facts')
    replay_full_witness(facts, full['entry'], full['target'], full['horizon'], witness)
    data1 = zip_bytes(loaded)
    data2 = zip_bytes(build_loaded())
    if data1 != data2:
        raise SystemExit('ZIP not byte-identical across builds')
    sha = hashlib.sha256(data1).hexdigest()
    (out / 'synthetic_sharphound_v4.zip').write_bytes(data1)
    (out / 'fixture_sha256.txt').write_text(sha + '\n', encoding='utf-8')
    (out / 'fixture_manifest.json').write_text(json.dumps({
        'kind': 'SYNTHETIC_SHARPHOUND_SHAPED_FIXTURE', 'a3_used': False,
        'source_dataset': 'datasets/ad_final_adsynth_v2.jsonl',
        'source_dataset_sha256': hashlib.sha256(DATASET.read_bytes()).hexdigest(),
        'zip_sha256': sha, 'collections': {k: len(loaded.get(k, [])) for k in COLLECTIONS},
        'full_task_entry': full['entry'], 'full_task_target': full['target'],
        'full_task_witness_types': [base.actions_dict[a]['type'] for a in witness],
        'byte_identical_rebuild': True}, indent=1) + '\n', encoding='utf-8')
    print('fixture sha', sha)
    print('witness', [base.actions_dict[a]['type'] for a in witness])
    print('entry', full['entry'], 'target', full['target'])


if __name__ == '__main__':
    main(sys.argv[1])
