"""KAP source immutability, binary import and modeled integration regressions."""
from collections import Counter
import json
from pathlib import Path
import shutil
import subprocess
import sys
import zipfile

import pytest
import yaml

from scripts.import_kap_dataset import (inventory, import_dataset, check_duplicates, members,
                                      plan, source_candidates, DESTINATION, canonical_inventory,
                                      source_records)
from scripts.run_multiseed import summarize
from rladpath.data.dataset_loader import load_dataset, REQUIRED_TYPES, OPTIONAL_TYPES
from rladpath.data.manifest import verify_manifest, read_manifest
from rladpath.data.semantic_diff import compare_snapshots
from rladpath.graph.capability_graph import build_multigraph
from rladpath.actions.action_model import build_action_candidates
from rladpath.env.attack_path_env import AttackPathEnv
from rladpath.baselines.bfs import check_reachability_bfs
from rladpath.agents.qlearning import QLearningAgent
from rladpath.scenarios import validate_scenario, validate_returned_path, resolve_node

ROOT = Path(__file__).resolve().parents[1]
SOURCE = next((ROOT/'datasets/A1/source/kap_original').glob('KAP-demo-01-Collect-*'))


@pytest.fixture(scope='module')
def model():
    data=load_dataset(DESTINATION/'json')
    graph=build_multigraph(data)
    actions=build_action_candidates(graph)
    return data, graph, actions


def test_source_before_after_inventories_are_identical():
    audit=ROOT/'outputs/A1/source_audit'
    before=json.loads((ROOT/'docs/KAP_SOURCE_CHECKSUMS.json').read_text())
    if (audit/'kap_source_inventory_after.json').exists():
        assert source_records(before)==source_records(json.loads((audit/'kap_source_inventory_after.json').read_text()))
    original=[{**f,'relative_path':f['relative_path'].replace('\\','/')} for f in before[0]['files']]
    assert canonical_inventory(original)==canonical_inventory(inventory(SOURCE))
    assert len(original)==9
    assert not list(SOURCE.rglob('manifest.*'))


def test_binary_import_is_idempotent_and_verify_only_writes_nothing(tmp_path):
    before=inventory(SOURCE)
    dest=tmp_path/'normalized'
    import_dataset(SOURCE,dest)
    files={p.relative_to(dest).as_posix():(p.read_bytes(),p.stat().st_mtime_ns) for p in dest.rglob('*') if p.is_file()}
    import_dataset(SOURCE,dest)
    import_dataset(SOURCE,dest,verify_only=True)
    assert files=={p.relative_to(dest).as_posix():(p.read_bytes(),p.stat().st_mtime_ns) for p in dest.rglob('*') if p.is_file()}
    assert before==inventory(SOURCE)
    missing=tmp_path/'absent'
    with pytest.raises(ValueError,match='Missing normalized'):
        import_dataset(SOURCE,missing,verify_only=True)
    assert not missing.exists()


def test_import_refuses_to_overwrite_conflicting_or_extra_data(tmp_path):
    dest=tmp_path/'normalized'
    dest.mkdir()
    (dest/'manifest.yaml').write_text('immutable conflicting manifest')
    with pytest.raises(ValueError,match='conflicts'):
        import_dataset(SOURCE,dest)
    assert (dest/'manifest.yaml').read_text()=='immutable conflicting manifest'
    assert not (dest/'json').exists()
    extra=tmp_path/'extra';extra.mkdir();(extra/'unrelated.json').write_text('{}')
    with pytest.raises(ValueError,match='Unexpected files'):
        import_dataset(SOURCE,extra)


def test_nine_types_recognized_and_all_copies_match_original_bytes():
    copies, manifest=plan(SOURCE)
    assert len([p for p in copies if p.startswith('json/')])==9
    assert {p.split('_')[-1].removesuffix('.json') for p in copies if p.startswith('json/')}==set(REQUIRED_TYPES+OPTIONAL_TYPES)
    for relative, content in copies.items():
        assert (DESTINATION/relative).read_bytes()==content
        assert manifest['source_copies'][relative]['size']==len(content)
    assert any(p.startswith('evidence/') and p.endswith('.bin') for p in copies)


def test_duplicate_source_copies_are_retained_and_conflicts_stop(tmp_path):
    duplicate=tmp_path/SOURCE.name
    shutil.copytree(SOURCE,duplicate)
    check_duplicates([SOURCE,duplicate])
    wrapped=tmp_path/'wrapped.zip'
    with zipfile.ZipFile(wrapped,'w') as archive:
        for path in duplicate.rglob('*'):
            if path.is_file(): archive.write(path, SOURCE.name+'/'+path.relative_to(duplicate).as_posix())
    check_duplicates([SOURCE,wrapped])
    (duplicate/'Run.json').write_bytes(b'{"different":true}')
    with pytest.raises(ValueError,match='Conflicting KAP source'):
        check_duplicates([SOURCE,duplicate])
    assert duplicate.is_dir() and wrapped.is_file()


def test_zip_traversal_is_rejected_without_extraction(tmp_path):
    archive=tmp_path/'unsafe.zip'
    with zipfile.ZipFile(archive,'w') as z: z.writestr('../source.json','{}')
    with pytest.raises(ValueError,match='Unsafe archive'):
        members(archive)
    assert not (tmp_path/'source.json').exists()


def test_manifest_has_actual_provenance_and_experimental_limits(model):
    manifest=read_manifest(DESTINATION/'manifest.yaml')
    assert manifest['stage']=='A1' and manifest['eligible_for_a3'] is False
    assert manifest['role']=='combined_demo_candidate'
    assert manifest['quality_status']=='experimental' and manifest['comparison_validity']=='limited'
    assert manifest['collection']['collector_account']=='AD\\dung.user'
    assert manifest['collection']['collector_host']=='RLAD-WIN03'
    assert manifest['collection']['sharphound_version']=='2.17.0'
    assert manifest['collection']['exit_code']==0 and manifest['collection']['completed'] is True
    assert manifest['collection']['completeness']=='not_reviewed'
    assert len(manifest['collection']['resolved_collection_methods'])>1
    assert manifest['source_component_scenarios']==['K1','A1','P1']
    assert manifest['availability']['observed_offline']==['PC01.AD.RLADPATH.COM']
    assert manifest['availability']['non_windows']==['UBUNTU01.NNC.LOCAL']
    assert any(e['status']=='ErrorAccessDenied' for e in manifest['availability']['errors'])
    assert len(manifest['limitations'])>=8 and len(manifest['disallowed_claims'])==6
    assert verify_manifest(DESTINATION/'json',DESTINATION/'manifest.yaml')[0]
    assert sum(model[0].validated_counts.values())==manifest['counts']['total']==344


def test_graph_and_action_counts_are_recomputed_from_loader(model):
    data,graph,actions=model
    assert len(graph)==316 and graph.number_of_edges()==919 and len(actions)==642
    rebuilt=build_action_candidates(build_multigraph(data))
    assert rebuilt==actions


def test_required_findings_derive_from_actual_properties_and_relations(model):
    data,graph,actions=model
    users={o['Properties']['name']:o for o in data['users']}
    asrep=users['LAB.ASREP01@AD.RLADPATH.COM'];svc=users['LAB.SVC01@AD.RLADPATH.COM']
    assert asrep['Properties']['enabled'] and asrep['Properties']['dontreqpreauth']
    assert svc['Properties']['enabled'] and svc['Properties']['serviceprincipalnames']
    assert any(a['type']=='ASREP_ROAST' and a['target']==asrep['ObjectIdentifier'] for a in actions.values())
    assert any(a['type']=='KERBEROAST' and a['target']==svc['ObjectIdentifier'] for a in actions.values())
    for machine in ['RLAD-WIN01.AD.RLADPATH.COM','RLAD-WIN02.AD.RLADPATH.COM']:
        sid=resolve_node(graph,machine)
        assert any(a['type']=='ADMIN_ACCESS' and a['target']==sid for a in actions.values())
    pth=resolve_node(graph,'LAB.PTH01@AD.RLADPATH.COM')
    for group in ['GG_RLAD_WIN01_ADMINS@AD.RLADPATH.COM','GG_RLAD_WIN02_ADMINS@AD.RLADPATH.COM']:
        target=resolve_node(graph,group)
        assert any(edge['relation']=='MemberOf' for edge in graph.get_edge_data(pth,target).values())


def test_bfs_and_training_use_exact_two_action_win02_scenario(model):
    _,graph,actions=model
    scenario=yaml.safe_load((ROOT/'configs/scenarios/kap_combined_win02.yaml').read_text())
    entry,target=validate_scenario(scenario,'A1_KAP_DEMO_01',graph,actions)
    assert entry=='AUTHENTICATED_ATTACKER_SID'
    assert graph.nodes[target]['name']=='RLAD-WIN02.AD.RLADPATH.COM'
    env=AttackPathEnv(graph,actions,entry,target,goal_mode=scenario['goal_mode'])
    reachable,path=check_reachability_bfs(env)
    assert reachable and [actions[k]['type'] for k in path]==['KERBEROAST','ADMIN_ACCESS']
    assert validate_returned_path(scenario,env,path)
    agent=QLearningAgent(env,seed=42);agent.train(500);result=agent.evaluate()
    assert result['success'] and result['path_length']==2 and result['total_reward']==99
    assert validate_returned_path(scenario,env,[a['action_id'] for a in result['actions']])
    assert not any(a['type']=='MemberOf' for a in actions.values())
    assert not any(actions[k]['type']=='ASREP_ROAST' for k in path)


def test_semantic_diff_retains_all_deltas_but_excludes_unmatched_machine_edges(model):
    data,graph,actions=model
    base=ROOT/'datasets/A1/B0_BASELINE';bd=load_dataset(base/'json');bg=build_multigraph(bd)
    diff=compare_snapshots('A1_B0_BASELINE','A1_KAP_DEMO_01',bd,data,bg,graph,build_action_candidates(bg),actions,
                           read_manifest(base/'manifest.yaml'),read_manifest(DESTINATION/'manifest.yaml'))
    assert diff['comparison_validity']=='limited'
    assert len(diff['edges_added'])-len(diff['edges_removed'])==11
    assert Counter(a['type'] for a in diff['actions_added'])=={'ADMIN_ACCESS':8,'ASREP_ROAST':1,'KERBEROAST':1}
    assert not diff['actions_removed']
    assert 'RLAD-WIN02.AD.RLADPATH.COM' not in diff['machine_comparison']['equivalent_available_machines']
    assert diff['machine_comparison']['excluded_observed_deltas']


def test_old_sources_and_other_stages_preserved_and_no_dataset_training_outputs():
    from scripts.import_kap_dataset import sha
    before=json.loads((ROOT/'docs/KAP_INTEGRATION_INPUT_CHECKSUMS.json').read_text())
    authorized={'datasets\\A1\\registry.yaml','datasets\\A1\\README.md'}
    for relative,checksum in before.items():
        if relative not in authorized and relative.replace('\\','/') not in {'datasets/A1/registry.yaml','datasets/A1/README.md'}:
            source=ROOT/Path(relative.replace('\\','/'))
            if not source.exists() and relative.replace('\\','/').startswith(('datasets/ToyGraph/','datasets/fixtures/')):
                # Authorized removal retains the same byte-level assertion against the verified archive.
                import os,zipfile
                with zipfile.ZipFile(os.environ['RLADPATH_HISTORICAL_ARCHIVE']) as archive:
                    content=archive.read(relative.replace('\\','/'))
            else:content=source.read_bytes()
            assert sha(content)==checksum,relative
    forbidden={'q_table.json','learned_path.json','run_metadata.json','training_history.json','training_history.csv'}
    assert not any(p.name in forbidden for p in (ROOT/'datasets').rglob('*'))
    config=yaml.safe_load((ROOT/'configs/datasets/a1_kap.yaml').read_text())
    assert config['dataset_dir']=='datasets/A1/combined_demo/KAP_DEMO_01/json'
    assert str(config['output_dir']).startswith('outputs/')
    assert source_candidates()[0]==SOURCE.resolve()


def test_cli_verify_only_changes_no_normalized_or_audit_files():
    before={str(p):(p.read_bytes(),p.stat().st_mtime_ns) for folder in [DESTINATION,ROOT/'outputs/A1/source_audit']
            for p in folder.rglob('*') if p.is_file()}
    result=subprocess.run([sys.executable,str(ROOT/'scripts/import_kap_dataset.py'),'--source',str(SOURCE),'--verify-only'],capture_output=True,text=True)
    assert result.returncode==0,result.stderr
    assert before=={str(p):(p.read_bytes(),p.stat().st_mtime_ns) for folder in [DESTINATION,ROOT/'outputs/A1/source_audit'] for p in folder.rglob('*') if p.is_file()}


def test_multiseed_summary_distinguishes_failed_and_successful_rollouts():
    result=summarize([{'success':True,'path_length':2,'total_reward':99}, {'success':False,'path_length':5,'total_reward':-10}, {'success':None}])
    assert result['greedy_success_rate']==1/3
    assert result['successful_path_length']['mean']==2
    assert result['evaluated_reward']['mean']==44.5
    assert result['episodes_to_convergence'] is None
