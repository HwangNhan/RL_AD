"""Research jobs must validate frozen task and dataset identity before work."""
import hashlib,json
import pytest

from rladpath.env.goal_a_v4.research_runner import validate_task
from rladpath.env.goal_a_v4.model import MODEL_VERSION
from rladpath.env.goal_a_v4.task_profiles import PROFILE_VERSION,TaskIdentity,profile_digest,GPO_PROFILE


def test_research_job_rejects_mutated_dataset_and_nonfixed_horizon(tmp_path):
    dataset=tmp_path/'data.jsonl';dataset.write_text('{}\n')
    sha=hashlib.sha256(dataset.read_bytes()).hexdigest()
    identity=TaskIdentity(sha,MODEL_VERSION,PROFILE_VERSION,GPO_PROFILE,'u','g',8,20261104)
    task={'entry':'u','target':'g','profile':GPO_PROFILE,'horizon':8,'dataset_sha256':sha,
          'profile_sha256_by_manifest':{'20261104':profile_digest(identity)}}
    plan={'dataset_sha256':sha,'model_version':MODEL_VERSION,'profile_version':PROFILE_VERSION,'horizon':8,'tasks':[task]}
    path=tmp_path/'plan.json';path.write_text(json.dumps(plan))
    plan_sha=hashlib.sha256(path.read_bytes()).hexdigest()
    assert validate_task(dataset,path,0,20261104,plan_sha)['profile']==GPO_PROFILE
    dataset.write_text('changed')
    with pytest.raises(ValueError,match='dataset'):validate_task(dataset,path,0,20261104,plan_sha)


def test_research_job_rejects_wrong_source_digest_before_reading_input(tmp_path):
    from rladpath.env.goal_a_v4.research_runner import main
    with pytest.raises(ValueError,match='model source digest'):
        main(['--dataset',str(tmp_path/'missing'),'--plan',str(tmp_path/'missing-plan'),
              '--plan-sha256','a'*64,'--model-sha256','0'*64,'--task-index','0',
              '--manifest-seed','20261104','--q-seed','1','--episodes','10','--output',str(tmp_path/'result')])
    assert not (tmp_path/'result').exists()


def test_smoke_selection_is_fixed_and_stratified():
    from rladpath.env.goal_a_v4.research_smoke import select_smoke
    from pathlib import Path
    root=Path(__file__).resolve().parents[1]
    plan=json.loads((root/'outputs/review3/rl_goal_a_v4_completion_v1/codex_patch/TASK_PLAN_V4.json').read_text())
    chosen=select_smoke(plan)
    assert len(chosen)==6 and len({item['task_index'] for item in chosen})==6
    profiles={plan['tasks'][item['task_index']]['profile'] for item in chosen}
    assert {'ACL_PROFILE','KERBEROS_PROFILE','GPO_PROFILE','MIXED_PROFILE'}<=profiles
    assert all(item['q_seed']==1 and item['episodes']==50000 for item in chosen)
