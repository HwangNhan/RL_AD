from copy import deepcopy
import pytest
from rladpath.rewards import reward_contract
from rladpath.agents.qlearning import QLearningAgent
from rladpath.risk import RiskEnv
from test_security_scoped_remediation import security_fixture


def test_reward_priority_and_components():
    env=security_fixture('direct')
    for valid,goal,dead,want in [(False,True,True,-5),(True,True,True,100),(True,False,True,-10),(True,False,False,-1)]:
        row=env.reward_breakdown(valid,goal,dead)
        assert row['total']==want
        assert sum(row[k] for k in ('base_component','goal_component','invalid_dead_end_component'))==want
    assert reward_contract(env)['profile']=='R1_GOAL_STEP_V1'
    assert reward_contract(env)['parameter_status']=='designed objective'


def test_evaluation_trace_read_only_and_risk_guard_preserved():
    env=security_fixture('direct');agent=QLearningAgent(env,seed=42);agent.train(4)
    before=(deepcopy(agent.q_table),agent.rng.getstate(),agent.epsilon,deepcopy(env.history))
    result=agent.evaluate()
    assert sum(step['reward_breakdown']['total'] for step in result['actions'])==result['total_reward']
    assert before==(agent.q_table,agent.rng.getstate(),agent.epsilon,env.history)
    with pytest.raises(ValueError,match='multi-dimensional'):RiskEnv(env,None)


def test_sensitivity_preserves_state_semantics_and_clone_context():
    original=security_fixture('direct')
    env=original.with_reward({'profile':'GOAL_STEP_SENSITIVITY_V1','step':-4})
    assert env.initial_state()==original.initial_state()
    assert env.get_available_actions(env.initial_state())==original.get_available_actions(original.initial_state())
    assert env.clone().STEP_PENALTY==-4
    from rladpath.model_context import environment_context
    assert environment_context(env)['rewards']['step']==-4
    with pytest.raises(ValueError):original.with_reward({'profile':'GOAL_STEP_SENSITIVITY_V1','step':1})


def test_calibrated_label_cannot_be_claimed_with_only_free_text_review():
    from test_risk_experiments import example
    from rladpath.risk import RiskProfile
    env,_,config=example()
    config.update(status='lab_calibrated',review={'reviewer':'test','reviewed_at':'2026-10-19','evidence':'one successful demo'})
    with pytest.raises(ValueError,match='calibration'):
        RiskProfile(config,env.actions_dict,'SYNTHETIC_STEALTH')
