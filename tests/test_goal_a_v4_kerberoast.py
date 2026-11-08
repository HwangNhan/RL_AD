"""Kerberoast is a simulated success transition, not automatic control."""
from dataclasses import replace
from rladpath.env.goal_a_v4.model import V4Base
from test_goal_a_v4_gpo import S, make_base


def test_spn_requires_a_successful_action_to_control_user():
    base=make_base(right=None)
    facts=replace(base.gpo_facts,kerberoastable=(S['user'],))
    env=V4Base(facts,S['entry'],S['target'],8)
    state=env.initial_state()
    assert not env.is_goal(state)
    actions=[a for a in env.get_available_actions(state) if env.actions_dict[a]['type']=='KERBEROAST']
    assert len(actions)==1 and env.actions_dict[actions[0]]['target']==S['user']
    assert env.is_goal(env.successor(state,actions[0]))


def test_disabled_user_is_not_a_kerberoast_target():
    base=make_base(right=None)
    f=replace(base.facts,enabled={**base.facts.enabled,S['user']:False})
    env=V4Base(replace(base.gpo_facts,base=f,kerberoastable=(S['user'],)),S['entry'],S['target'],8)
    assert not [a for a in env.get_available_actions(env.initial_state()) if env.actions_dict[a]['type']=='KERBEROAST']
