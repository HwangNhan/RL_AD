"""The v4 decision environment uses the v4 transition state throughout."""
from rladpath.env.goal_a_v3.model import STOP_ACTION_ID
import pytest
from rladpath.env.goal_a_v3 import exact, baselines, choke, export
from rladpath.env.goal_a_v3 import training
from rladpath.training.grounded_telemetry_v2 import q_sha256
from rladpath.env.goal_a_v4.mdp import build_task, make_env, remove_edges
from test_goal_a_v4_gpo import S, make_base


def test_shared_grounded_environment_carries_gpo_state_and_stop():
    initial=make_base()
    task=build_task(initial.gpo_facts,S['entry'],S['target'],manifest_seed=7,cap=8)
    assert task['status']=='valid' and task['d_star']==4
    assert len(task['witness'])==4
    env=make_env(initial.gpo_facts,S['entry'],S['target'],task)
    state=env.initial_state()
    assert STOP_ACTION_ID in env.legal_actions(state) and STOP_ACTION_ID not in env.actions_dict
    edge=task['witness'][0]
    success,reward,done,info=env.outcome(state,edge,'success')
    assert success.ad_state.controlled_gpos==frozenset({S['gpo']})
    assert not done and not info['is_goal']
    failed,_,_,_=env.outcome(state,edge,'failure')
    assert edge in failed.failed_actions and not failed.ad_state.controlled_gpos
    value=exact.solve(env)
    assert 0 <= value['p_goal'] <= 1 and 0 <= value['p_detected'] <= 1


def test_baseline_choke_and_remediation_share_v4_environment():
    initial=make_base();task=build_task(initial.gpo_facts,S['entry'],S['target'],manifest_seed=7,cap=8)
    env=make_env(initial.gpo_facts,S['entry'],S['target'],task)
    path=baselines.shortest_path(env)
    assert path and STOP_ACTION_ID not in path
    optimal=exact.solve(env)['choose']
    occupancy=choke.exact_policy_occupancy(env,optimal)['edge_attempt_occupancy']
    assert STOP_ACTION_ID not in occupancy
    selected,_=choke.rank_edges(env,occupancy,1)
    after=remove_edges(env,selected)
    assert not set(selected) & set(after.actions_dict)
    with pytest.raises(ValueError):remove_edges(env,{STOP_ACTION_ID})
    content=export.export_result_json(env,{'real_edges':path})
    assert STOP_ACTION_ID not in content


def test_c5_seed_repeat_on_v4_state():
    initial=make_base();task=build_task(initial.gpo_facts,S['entry'],S['target'],manifest_seed=7,cap=8)
    env=make_env(initial.gpo_facts,S['entry'],S['target'],task)
    hp={'alpha':0.5,'gamma':1.0,'alpha_schedule':'visit','epsilon_start':1.0,'epsilon_min':0.4,
        'epsilon_decay':0.9999389158169231,'exploration':'count_based',
        'reverse_episode_replay':True,'reverse_replay_passes':1}
    first,_=training.train(env,204, hp, 10)
    second,_=training.train(env,204, hp, 10)
    assert q_sha256(first)==q_sha256(second)
