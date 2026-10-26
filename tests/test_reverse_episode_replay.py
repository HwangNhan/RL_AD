"""Reverse replay learns only from the episode just experienced."""
from copy import deepcopy

from rladpath.agents.qlearning import QLearningAgent
from rladpath.pipeline import save_q_table_model, load_q_table_model
from test_exploration_policies import toy_env


def agent(env, replay=False, **kwargs):
    return QLearningAgent(env, alpha=1., gamma=.9, ep_start=0., ep_min=0., seed=42,
                          reverse_episode_replay=replay, **kwargs)


def test_replay_off_is_exact_existing_behavior():
    left = agent(toy_env([('S','A'),('A','T')]))
    right = agent(toy_env([('S','A'),('A','T')]), replay=False)
    assert left.train(8) == right.train(8)
    assert left.q_table == right.q_table
    assert left.rng.getstate() == right.rng.getstate()
    assert left.online_q_updates == right.online_q_updates == left.environment_steps
    assert left.replay_q_updates == right.replay_q_updates == 0
    values = sorted(left.q_table.values())
    assert values == [89.,100.]


def test_reverse_replay_does_not_bootstrap_terminal_or_horizon():
    terminal = agent(toy_env([('S','T')]), replay=True)
    terminal.train(1)
    assert list(terminal.q_table.values()) == [100.]
    assert terminal.online_q_updates == terminal.replay_q_updates == 1

    horizon_env = toy_env([('S','A'),('A','T')], max_steps=1)
    horizon = agent(horizon_env, replay=True)
    horizon.train(1)
    assert list(horizon.q_table.values()) == [-1.]
    assert horizon.online_q_updates == horizon.replay_q_updates == 1


def test_replay_only_updates_experienced_pairs_and_preserves_runtime_state():
    env = toy_env([('S','A'),('S','B'),('A','T'),('B','T')])
    trained = agent(env, replay=True)
    trained.train(1)
    experienced = set(trained.last_episode_transitions)
    assert set(trained.q_table) == experienced
    before = (env.get_tabular_state(), env.step_count, deepcopy(env.history),
              trained.rng.getstate(), trained.policy.random_selections,
              trained.policy.exploit_selections, deepcopy(getattr(trained.policy,'action_counts',{})))
    updates = trained.replay_q_updates
    trained._reverse_episode_update(trained.last_episode_transitions.values())
    after = (env.get_tabular_state(), env.step_count, env.history,
             trained.rng.getstate(), trained.policy.random_selections,
             trained.policy.exploit_selections, getattr(trained.policy,'action_counts',{}))
    assert after == before
    assert trained.replay_q_updates == updates + len(experienced)
    assert set(trained.q_table) == experienced


def test_checkpoint_records_replay_mode_counts_and_keeps_evaluation(tmp_path):
    env = toy_env([('S','A'),('A','T')])
    trained = agent(env, replay=True)
    trained.train(3)
    metadata = {
        'model_context_version':1,'action_catalog_version':env.action_model_version,
        'state_schema_version':1,'entry_node':env.entry_node,'target_node':env.target_node,
        'goal_mode':env.goal_mode,'goal_spec':{},'max_steps':env.max_steps,
        'rewards':{'goal':100.,'step':-1.,'dead_end':-10.,'invalid_action':-5.},
        'dataset_id':'toy','scenario_id':'toy','dataset_checksums':{'f':'a'*64},
        'reward_profile':'R1','reward_configuration_version':'R1-v1','gamma':.9,
        **trained.training_update_metadata(),
    }
    path = tmp_path/'model.json'
    save_q_table_model(path,trained.q_table,metadata)
    loaded = agent(env.clone(),replay=True)
    loaded.q_table = load_q_table_model(path,loaded.env,expected_metadata=metadata)
    assert metadata['reverse_episode_replay'] is True
    assert metadata['reverse_replay_passes'] == 1
    assert metadata['online_q_updates'] == metadata['environment_steps']
    assert metadata['replay_q_updates'] == metadata['environment_steps']
    assert loaded.evaluate() == trained.evaluate()
