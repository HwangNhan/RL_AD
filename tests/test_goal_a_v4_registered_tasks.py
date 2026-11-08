"""Validate the registered topology plan without training or policy metrics."""
from collections import Counter
import hashlib,json
from pathlib import Path

from rladpath.env.goal_a_v3.model import STOP_ACTION_ID
from rladpath.env.goal_a_v4.facts import facts_from_adsynth
from rladpath.env.goal_a_v4.mdp import build_research_task,make_env
from rladpath.env.goal_a_v4.slice import replay_full_witness
from rladpath.env.goal_a_v4.task_profiles import action_allowed, validate_witness


def test_all_41_registered_tasks_replay_and_share_profile_manifest():
    root=Path(__file__).resolve().parents[1]
    dataset=root/'datasets/ad_final_adsynth_v2.jsonl'
    plan=json.loads((root/'outputs/review3/rl_goal_a_v4_completion_v1/codex_patch/TASK_PLAN_V4.json').read_text(encoding='utf8'))
    digest=hashlib.sha256(dataset.read_bytes()).hexdigest()
    assert digest==plan['dataset_sha256']
    assert Counter(x['profile'] for x in plan['tasks'])=={'ACL_PROFILE':10,'KERBEROS_PROFILE':10,'GPO_PROFILE':10,'MIXED_PROFILE':10,'FULL_PROFILE':1}
    assert len({x['entry'] for x in plan['tasks']})==41
    facts,_=facts_from_adsynth(dataset)
    for row in plan['tasks']:
        task=build_research_task(facts,row['entry'],row['target'],dataset_sha256=digest,profile=row['profile'],manifest_seed=20261104)
        assert task['status']=='valid' and task['horizon']==8 and task['witness']==row['witness']
        assert task['profile_sha256']==row['profile_sha256']
        env=make_env(facts,row['entry'],row['target'],task)
        assert set(env.actions_dict)==set(task['manifest']['manifest']['edges'])
        assert STOP_ACTION_ID not in env.actions_dict
        assert all(action_allowed(row['profile'],action,entry=row['entry'],target=row['target']) for action in env.actions_dict.values())
        assert validate_witness(row['profile'],[env.actions_dict[a] for a in row['witness']],entry=row['entry'],target=row['target'])
        assert env.base_env.is_goal(replay_full_witness(facts,row['entry'],row['target'],8,row['witness']))
