"""Research masks are deterministic topology protocol, never policy-specific."""
from dataclasses import replace
import pytest

from rladpath.env.goal_a_v3.model import STOP_ACTION_ID
from rladpath.env.goal_a_v4.task_profiles import (
    ACL_PROFILE, KERBEROS_PROFILE, GPO_PROFILE, MIXED_PROFILE, FULL_PROFILE,
    TaskIdentity, action_allowed, profile_digest, apply_profile,
    validate_witness, action_allowlist,
)
from test_goal_a_v4_gpo import S,make_base


@pytest.mark.parametrize(('profile','kind','allowed'),[
    (ACL_PROFILE,'KERBEROAST',False),(ACL_PROFILE,'CONTROL_GPO',False),
    (KERBEROS_PROFILE,'KERBEROAST',True),(KERBEROS_PROFILE,'CONTROL_GPO',False),
    (GPO_PROFILE,'KERBEROAST',False),(GPO_PROFILE,'CONTROL_GPO',True),
    (MIXED_PROFILE,'KERBEROAST',True),(MIXED_PROFILE,'CONTROL_GPO',True),
    (FULL_PROFILE,'KERBEROAST',True),(FULL_PROFILE,'CONTROL_GPO',True),
])
def test_profile_action_kind_isolation(profile,kind,allowed):
    assert action_allowed(profile,{'type':kind,'target':'other'},entry='e',target='t') is allowed


def test_entry_direct_target_add_is_masked_only_for_restricted_profiles():
    action={'type':'ADD_MEMBER','target':'t','member':'e'}
    assert not action_allowed(ACL_PROFILE,action,entry='e',target='t')
    assert not action_allowed(KERBEROS_PROFILE,action,entry='e',target='t')
    assert not action_allowed(GPO_PROFILE,action,entry='e',target='t')
    assert action_allowed(MIXED_PROFILE,action,entry='e',target='t')
    assert action_allowed(FULL_PROFILE,action,entry='e',target='t')


def test_identity_profile_changes_digest_and_requires_fixed_horizon():
    ident=TaskIdentity('a'*64,'model','profile-v1',GPO_PROFILE,'e','t',8,20261104)
    assert profile_digest(ident)==profile_digest(ident)
    assert profile_digest(ident)!=profile_digest(replace(ident,profile=ACL_PROFILE))
    with pytest.raises(ValueError):TaskIdentity('a'*64,'model','profile-v1',GPO_PROFILE,'e','t',3,20261104)


def test_full_profile_retains_upload_actions_and_stop_is_not_graph_action():
    base=make_base();wrapped=apply_profile(base,FULL_PROFILE)
    assert wrapped.get_available_actions(wrapped.initial_state())==base.get_available_actions(base.initial_state())
    assert STOP_ACTION_ID not in wrapped.get_available_actions(wrapped.initial_state())


def test_research_task_uses_fixed_horizon_and_profile_before_manifest():
    from rladpath.env.goal_a_v4.mdp import build_research_task,make_env
    original=make_base()
    task=build_research_task(original.gpo_facts,S['entry'],S['target'],dataset_sha256='a'*64,
                             profile=GPO_PROFILE,manifest_seed=20261104)
    assert task['status']=='valid' and task['horizon']==8 and len(task['profile_sha256'])==64
    env=make_env(original.gpo_facts,S['entry'],S['target'],task)
    assert env.max_steps==8 and set(env.actions_dict)==set(task['manifest']['manifest']['edges'])
    assert all(a['type']!='KERBEROAST' for a in env.actions_dict.values())
    assert STOP_ACTION_ID not in env.actions_dict
    kinds=[env.actions_dict[a]['type'] for a in task['witness']]
    assert kinds[:3]==['CONTROL_GPO','MODIFY_GPO','GPO_APPLY_HOST']


def test_profile_witness_validation_rejects_gpo_shortcuts():
    bad=[{'type':'KERBEROAST','target':'svc'}, {'type':'ADD_MEMBER','target':'t','member':'svc'}]
    assert not validate_witness(GPO_PROFILE,bad,entry='e',target='t')
    good=[{'type':kind,'target':'x'} for kind in ('CONTROL_GPO','MODIFY_GPO','GPO_APPLY_HOST','SESSION_CREDENTIAL_ACCESS')]
    assert validate_witness(GPO_PROFILE,good,entry='e',target='t')
    assert validate_witness(KERBEROS_PROFILE,bad,entry='e',target='t')


def test_research_analysis_uses_registered_horizon_and_profile(monkeypatch):
    from rladpath.env.goal_a_v4.analysis import analyze_research
    from rladpath.env.goal_a_v3 import training
    original=make_base()
    monkeypatch.setattr(training,'train',lambda *a,**k:({},{}))
    result=analyze_research(original.gpo_facts,S['entry'],S['target'],dataset_sha256='a'*64,
                            profile=GPO_PROFILE,manifest_seed=20261104,q_seed=1,hp={},episodes=10)
    assert result['horizon']==8 and result['profile']==GPO_PROFILE and result['dataset_sha256']=='a'*64
    assert len(result['profile_sha256'])==64 and len(result['model_sha256'])==64 and len(result['horizon_sha256'])==64


def test_methods_share_registered_environment_and_manifest():
    from rladpath.env.goal_a_v4.mdp import build_research_task,make_env
    from rladpath.env.goal_a_v3 import baselines,training
    original=make_base()
    task=build_research_task(original.gpo_facts,S['entry'],S['target'],dataset_sha256='a'*64,profile=GPO_PROFILE,manifest_seed=20261104)
    env=make_env(original.gpo_facts,S['entry'],S['target'],task)
    greedy=baselines.Greedy(env);train_view=training.TrainView(env)
    assert greedy.env is env and train_view._env is env
    assert set(env.actions_dict)==set(task['manifest']['manifest']['edges'])
    assert set(env.real_legal_actions(env.initial_state())).issubset(env.actions_dict)


def test_action_allowlist_is_deterministic():
    actions={'z':{'type':'KERBEROAST','target':'x'},'b':{'type':'GRANT_RIGHT','target':'t'},
             'a':{'type':'CONTROL_GPO','target':'g'}}
    assert action_allowlist(ACL_PROFILE,actions,entry='e',target='t')==('b',)
    assert action_allowlist(ACL_PROFILE,dict(reversed(list(actions.items()))),entry='e',target='t')==('b',)
