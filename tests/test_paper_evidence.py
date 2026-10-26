import json
import shutil
from pathlib import Path
import pytest
from fastapi import HTTPException

from rladpath.api import service
from rladpath.evaluation.paper_evidence import aggregate, bootstrap_mean_ci95, full_convergence_gate, learned_action_rate, source_fingerprint
from rladpath.benchmark.multi_path_benchmark import create_multi_path_env
from rladpath.evaluation.fair_evaluator import evaluate_policy_fair
from rladpath.policies.baseline_policies import TrainedQLearningPolicy


def test_paper_evidence_api_is_fail_closed_and_serves_declared_artifacts(tmp_path, monkeypatch):
    monkeypatch.setattr(service, 'ROOT', tmp_path)
    with pytest.raises(HTTPException) as missing:
        service.get_latest_paper_evidence()
    assert missing.value.status_code == 404
    run=tmp_path/'outputs/paper_evidence/run1'; (run/'figures').mkdir(parents=True)
    (run/'figures/learning_return.svg').write_text('<svg/>',encoding='utf-8')
    summary=json.dumps({'convergence_status':'not_converged_within_budget'}).encode(); (run/'summary.json').write_bytes(summary)
    import hashlib
    artifacts={'summary.json':hashlib.sha256(summary).hexdigest(),'figures/learning_return.svg':hashlib.sha256(b'<svg/>').hexdigest()}
    manifest={'schema_version':'paper-evidence-manifest-v2','run_id':'run1','benchmark_id':'checkpoint_c_multi_path_v1','source_sha256':'x','reward_fingerprint':'y','artifacts':artifacts,'figures':[{'filename':'learning_return.svg','source_csv':'raw/learning_curve_data.csv'}]}
    (run/'figure_manifest.json').write_text(json.dumps(manifest),encoding='utf-8')
    (tmp_path/'outputs/paper_evidence/current.json').write_text(json.dumps({'run_id':'run1','relative_path':'run1'}),encoding='utf-8')
    assert service.get_latest_paper_evidence()['run_id']=='run1'
    assert Path(service.get_paper_evidence_artifact('figures/learning_return.svg').path) == run/'figures/learning_return.svg'
    with pytest.raises(HTTPException) as invalid:
        service.get_paper_evidence_artifact('../../configs/datasets.yaml')
    assert invalid.value.status_code == 422
    (run/'figures/learning_return.svg').write_text('<svg>tampered</svg>',encoding='utf-8')
    with pytest.raises(HTTPException) as tampered:
        service.get_paper_evidence_artifact('figures/learning_return.svg')
    assert tampered.value.status_code == 409


def test_relative_pointer_survives_repository_move(tmp_path, monkeypatch):
    original=tmp_path/'original'; run=original/'outputs/paper_evidence/runx'; run.mkdir(parents=True)
    summary=b'{}'; (run/'summary.json').write_bytes(summary)
    import hashlib
    manifest={'schema_version':'paper-evidence-manifest-v2','run_id':'runx','benchmark_id':'b','source_sha256':'s','reward_fingerprint':'r','figures':[],'artifacts':{'summary.json':hashlib.sha256(summary).hexdigest()}}
    (run/'figure_manifest.json').write_text(json.dumps(manifest)); (original/'outputs/paper_evidence/current.json').write_text(json.dumps({'run_id':'runx','relative_path':'runx'}))
    moved=tmp_path/'moved'; shutil.copytree(original,moved); monkeypatch.setattr(service,'ROOT',moved)
    assert service.get_latest_paper_evidence()['run_id']=='runx'


def test_learning_aggregate_preserves_raw_values():
    rows=[]
    for seed,value in ((1,1.25),(2,2.75)):
        rows.append({'checkpoint_episode':25,'method':'q_learning','training_seed':seed,'return':value,
                     'evaluation_seed':7000000,'success':True,'replay_valid':True,'detection':0,'effort':1,'execution_steps':2})
    result=aggregate(rows)[0]
    assert result['mean_return']==2.0
    assert result['model_count']==2
    assert result['replay_validity']==1.0


def test_baseline_has_no_training_seed_pseudoreplication_and_bootstraps_eval_seeds():
    rows=[{'checkpoint_episode':0,'method':'bfs','training_seed':None,'evaluation_seed':i,'return':float(i),
           'success':True,'replay_valid':True,'detection':i%2,'effort':1,'execution_steps':2,
           'learned_action_count':0,'fallback_action_count':0} for i in range(30)]
    result=aggregate(rows)[0]
    assert result['model_count']==0 and result['unique_evaluation_seed_count']==30 and result['raw_row_count']==30
    assert result['std_across_training_seeds'] is None
    assert result['std_return'] > 0
    assert result['ci95_lower'] < result['mean_return'] < result['ci95_upper']


def test_learned_coverage_is_part_of_full_convergence_gate():
    rows=[{'learned_action_count':19,'fallback_action_count':1}]
    assert learned_action_rate(rows)==.95
    gate=dict(success_rate=.9,replay_validity=1.0,successful_training_seed_rate=.8,learned_action_rate=.94,
              moving_mean_stable=True,mean_return=2,bfs_mean_return=1,dijkstra_mean_return=1,
              ci95_vs_bfs_lower=.1,ci95_vs_dijkstra_lower=.1)
    assert not full_convergence_gate(gate)
    gate['learned_action_rate']=.95; gate['ci95_vs_bfs_lower']=0
    assert not full_convergence_gate(gate)


def test_source_fingerprint_changes_with_decisive_source(tmp_path):
    root=tmp_path/'one'; source=root/'src/source.py'; source.parent.mkdir(parents=True); source.write_text('a=1')
    before=source_fingerprint([source],root); source.write_text('a=2')
    assert source_fingerprint([source],root)!=before


def test_source_fingerprint_is_portable_across_repository_locations(tmp_path):
    first=tmp_path/'first'; second=tmp_path/'second'
    for root in (first,second):
        source=root/'src/module.py'; source.parent.mkdir(parents=True); source.write_text('value=42')
    assert source_fingerprint([first/'src/module.py'],first)==source_fingerprint([second/'src/module.py'],second)


def test_checkpoint_zero_uses_random_fallback_without_mutating_empty_q_table():
    env,_=create_multi_path_env(max_steps=8); table={}
    metrics=evaluate_policy_fair(env,TrainedQLearningPolicy(table,{'state_representation':'full-v1'},fallback='random'),[7000000],rng_protocol='action-indexed-v1',gamma=1.0)
    sources=[step['selection_source'] for step in metrics['traces'][0]['steps']]
    assert sources and set(sources)=={'fallback_random'}
    assert table=={}
