"""Regression coverage for horizon state, stochastic failures and PPO adapter."""
import copy
import json
from pathlib import Path
import tempfile
import unittest
from dataclasses import replace
from unittest.mock import Mock
import numpy as np
from stable_baselines3.common.vec_env import DummyVecEnv
from sb3_contrib import MaskablePPO
from sb3_contrib.common.wrappers import ActionMasker
from ad_attack_env import ADAttackEnv, ADActionManager, RewardConfig, load_graph_from_json
from train_maskable_ppo import DeadlineVecEnv, mask_fn, summarize

DATA = Path(__file__).resolve().parent/'datasets/ad_graph_synthetic.json'


class RefactorTests(unittest.TestCase):
    def test_mutually_exclusive_transition_intervals(self):
        base = load_graph_from_json(str(DATA))
        actions = list(base.actions)
        actions[0] = replace(actions[0], detection_probability=.2, failure_prob=.3)
        for draw, expected in [(.1, 'detected'), (.3, 'technical_failure'), (.8, 'success')]:
            env = ADAttackEnv(ADActionManager(actions, entry_node=base.entry_node, target_node=base.target_node))
            env.reset(seed=42)
            env._np_random = Mock(random=Mock(return_value=draw))
            _, _, term, trunc, info = env.step(0)
            self.assertEqual(info['detected'], expected=='detected')
            self.assertEqual(info['technical_failure'], expected=='technical_failure')
            self.assertEqual('Workstation' in env.state.controlled_nodes, expected=='success')
            self.assertFalse(trunc)
            self.assertEqual(term, expected=='detected')

    def test_time_observation_distinguishes_invalid_attempt(self):
        env = ADAttackEnv(json_path=DATA, max_steps=2)
        before, _ = env.reset(seed=42)
        after, reward, _, _, _ = env.step(5)
        np.testing.assert_array_equal(before['remaining_steps'], [1.])
        np.testing.assert_array_equal(after['remaining_steps'], [.5])
        after['remaining_steps'][:] = 0
        self.assertEqual(env._get_obs()['remaining_steps'][0], .5)
        obs, reward, term, trunc, _ = env.step(5)
        self.assertEqual(reward, -200)
        self.assertFalse(term)
        self.assertTrue(trunc)
        self.assertTrue(env.observation_space.contains(obs))

    def test_technical_failure_preserves_state_and_allows_retry(self):
        base = load_graph_from_json(str(DATA))
        action = replace(base.actions[0], detection_probability=0, failure_prob=1)
        manager = ADActionManager([action], entry_node=base.entry_node, target_node=base.target_node,
                                  reward_config=RewardConfig(alpha=2, beta=3, ease_weight=0))
        env = ADAttackEnv(manager, max_steps=2)
        env.reset(seed=42)
        before = copy.deepcopy(env.state)
        _, reward, term, trunc, info = env.step(0)
        self.assertEqual(before, env.state)
        self.assertEqual(reward, -2)
        self.assertTrue(info['technical_failure'])
        self.assertFalse(term or trunc or info['detected'])
        self.assertTrue(env.action_masks()[0])
        self.assertEqual(env.step(0)[1], -200)
        with self.assertRaises(ValueError):
            replace(action, detection_probability=.1)

    def test_large_parallel_graph_schema(self):
        data = json.loads(DATA.read_text())
        data['nodes'] = ['Internet','Workstation','Server','Domain_Controller']+[f'isolated_{i}' for i in range(250)]
        data['metadata'] = {'origin': 'unit-test synthetic scale fixture'}
        data['reward_config'] = {'beta': 5}
        alternate = copy.deepcopy(data['actions'][0])
        alternate['technique_name'] = 'Alternate entry'
        alternate['detection_prob'] = .2
        data['actions'].append(alternate)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/'parallel.json'
            path.write_text(json.dumps(data))
            env = ADAttackEnv(json_path=path)
            obs, info = env.reset(seed=42)
            self.assertEqual(len(env.nodes), 254)
            self.assertEqual(env.action_space.n, 7)
            self.assertEqual(info['action_mask'][6], 1)
            self.assertEqual(env.reward_config.beta, 5)
            self.assertTrue(env.observation_space.contains(obs))

    def test_deadline_adapter_and_actual_ppo_rollout(self):
        env = DeadlineVecEnv(DummyVecEnv([lambda: ActionMasker(ADAttackEnv(json_path=DATA, max_steps=1), mask_fn)]))
        env.seed(42); env.reset()
        _, reward, done, info = env.step(np.array([0]))
        self.assertTrue(done[0])
        self.assertEqual(reward[0], -200)
        self.assertTrue(info[0]['deadline_truncated'])
        self.assertFalse(info[0]['TimeLimit.truncated'])
        model = MaskablePPO('MultiInputPolicy', env, n_steps=4, batch_size=4, n_epochs=1, seed=42, device='cpu')
        model.learn(4)
        # Zero bootstrapping: all rollouts end on one step; reward is SOC or deadline.
        self.assertTrue(set(model.rollout_buffer.rewards.flatten()).issubset({-100., -200.}))
        env.close()

    def test_seed_statistics(self):
        result = summarize([1., 2., 3.])
        self.assertEqual(result['mean'], 2.)
        self.assertEqual(result['std'], 1.)
        self.assertLessEqual(result['ci95'][0], 2)
        self.assertGreaterEqual(result['ci95'][1], 2)
        with self.assertRaises(ValueError):
            summarize([])


if __name__ == '__main__':
    unittest.main()
