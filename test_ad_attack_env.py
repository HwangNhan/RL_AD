"""Run with python -m unittest -v."""
import copy
import json
from pathlib import Path
import tempfile
from dataclasses import replace
import unittest
from unittest.mock import patch

import numpy as np
from gymnasium.utils.env_checker import check_env

from ad_attack_env import ADAttackEnv, ADActionManager, Credential, Privilege, load_graph_from_json


DATASETS = Path(__file__).resolve().parent / "datasets"


class EnvironmentTests(unittest.TestCase):
    def test_self_loop_requires_new_effect_and_locks_after_success(self):
        """A same-node technique is valid for credentials, not mere movement."""
        env = ADAttackEnv(json_path=DATASETS / 'ad_graph_synthetic.json')
        env.reset(seed=42)
        env.step(0)
        action = env.action_manager.actions[1]
        self.assertEqual(action.source_node, action.target_node)
        self.assertTrue(env.action_masks()[1])
        inert = replace(action, granted_credentials=frozenset())
        self.assertFalse(env.action_manager.check_prerequisite(env.state, inert))
        node_before = env.state.current_node
        _, _, terminated, truncated, info = env.step(1)
        self.assertEqual(env.state.current_node, node_before)
        self.assertIn(Credential.DOMAIN_USER_HASH, env.state.credentials_held)
        self.assertFalse(terminated or truncated)
        self.assertEqual(info['action_mask'][1], 0)

    def test_progress_each_effect_and_movement_only(self):
        graph = load_graph_from_json(str(DATASETS / 'ad_graph_synthetic.json'))
        env = ADAttackEnv(graph)
        env.reset(seed=42)
        env.step(0)
        action = graph.actions[0]
        self.assertFalse(graph.check_prerequisite(env.state, action))
        self.assertTrue(graph.check_prerequisite(env.state, replace(action, granted_privilege=Privilege.SYSTEM)))
        self.assertTrue(graph.check_prerequisite(env.state, replace(action, granted_credentials={Credential.NTLM_HASH_ADMIN})))
        state = copy.deepcopy(env.state)
        state.controlled_nodes.remove('Workstation')
        self.assertTrue(graph.check_prerequisite(state, action))
        env.state.current_node = 'Server'
        self.assertFalse(graph.check_prerequisite(env.state, action))

    def test_timeout_target_success_detection_deadlock(self):
        graph = load_graph_from_json(str(DATASETS / 'ad_graph_synthetic.json'))
        env = ADAttackEnv(graph, max_steps=5)
        env.reset(seed=42)
        for action in [0, 1, 2, 3, 5]:
            _, reward, done, truncated, _ = env.step(action)
        self.assertTrue(done)
        self.assertFalse(truncated)
        self.assertEqual(reward, 100)
        for mode in ['detected', 'deadlock', 'domain_admin']:
            actions = list(graph.actions)
            if mode == 'detected':
                actions[0] = replace(actions[0], detection_probability=1.0)
            if mode == 'domain_admin':
                actions[0] = replace(actions[0], granted_privilege=Privilege.DOMAIN_ADMIN)
            env = ADAttackEnv(ADActionManager(actions, entry_node=graph.entry_node, target_node=graph.target_node), max_steps=1)
            env.reset(seed=42)
            if mode == 'deadlock':
                env.action_manager.active_edges.clear()
            _, reward, done, truncated, _ = env.step(0)
            self.assertEqual(done, mode != 'domain_admin')
            self.assertEqual(truncated, mode == 'domain_admin')
            self.assertEqual(reward, -200 if mode == 'domain_admin' else -100)

    def test_advanced_reward_formula_and_detection_priority(self):
        graph = load_graph_from_json(str(DATASETS / 'ad_graph_synthetic.json'))
        actions = list(graph.actions)
        actions[0] = replace(actions[0], detection_probability=0.2, exploitability_score=0.8)
        env = ADAttackEnv(ADActionManager(actions, entry_node=graph.entry_node, target_node=graph.target_node))
        env.reset(seed=42)  # First seeded sample is above 0.2.
        _, reward, done, _, info = env.step(0)
        self.assertAlmostEqual(reward, -1 - 10 * 0.2 + 2 * 0.8)
        self.assertFalse(done or info['intercepted_by_soc'])
        self.assertEqual(actions[0].detection_prob, 0.2)
        actions[0] = replace(actions[0], detection_probability=1.0,
                             granted_privilege=Privilege.DOMAIN_ADMIN)
        env = ADAttackEnv(ADActionManager(actions, entry_node=graph.entry_node, target_node=graph.target_node))
        env.reset(seed=42)
        before = copy.deepcopy(env.state)
        _, reward, done, _, info = env.step(0)
        self.assertEqual(reward, -100)
        self.assertTrue(done and info['intercepted_by_soc'])
        self.assertFalse(info['is_success'])
        self.assertEqual(env.state, before)

    def test_scored_json_and_validation(self):
        graph = load_graph_from_json(str(DATASETS / 'ad_graph_scored.json'))
        self.assertAlmostEqual(graph.actions[1].exploitability_score, 0.96)
        self.assertAlmostEqual(graph.actions[1].detection_prob, 0.16)
        self.assertEqual(graph.actions[1].mitre_id, 'T1558.003')
        for value in [True, -0.1, 1.1, float('nan'), float('inf'), '0.5']:
            with self.subTest(value=value), self.assertRaises(ValueError):
                replace(graph.actions[0], exploitability_score=value)

    def test_json_entry_target_and_constructor_forms(self):
        data = json.loads((DATASETS / 'ad_graph_synthetic.json').read_text())
        replacements = {data['entry_node']: 'External', data['target_node']: 'Goal'}
        data['entry_node'], data['target_node'] = 'External', 'Goal'
        for row in data['actions']:
            for key in ('source_node', 'target_node'):
                row[key] = replacements.get(row[key], row[key])
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'custom.json'
            path.write_text(json.dumps(data), encoding='utf-8')
            manager = load_graph_from_json(str(path))
            for env in (ADAttackEnv(json_path=path), ADAttackEnv(str(path)), ADAttackEnv(manager)):
                obs, _ = env.reset(seed=42)
                self.assertEqual(env.state.current_node, 'External')
                self.assertEqual(env.state.controlled_nodes, {'External'})
                self.assertEqual(env.target_node, 'Goal')
                self.assertNotIn('Internet', env.nodes)
                self.assertTrue(env.observation_space.contains(obs))
                for action in [0, 1, 2, 3, 5]:
                    _, reward, done, _, info = env.step(action)
                self.assertTrue(done and info['is_success'])
                self.assertEqual(env.state.current_node, 'Goal')
                self.assertEqual(reward, 100)
            with self.assertRaises(ValueError):
                ADAttackEnv(manager, json_path=path)

    def test_json_validation(self):
        original = json.loads((DATASETS / 'ad_graph_synthetic.json').read_text())
        variants = []
        for key, value in [('detection_prob', 1.1), ('detection_prob', True),
                           ('req_privilege', 'UNKNOWN'), ('req_credentials', ['unknown']),
                           ('granted_credentials', 'kerberos_tgt')]:
            data = copy.deepcopy(original)
            data['actions'][0][key] = value
            variants.append(data)
        for key, value in [('actions', []), ('entry_node', ''),
                           ('active_edges', [['unknown', 'edge']])]:
            variants.append({**original, key: value})
        variants.append({'actions': original['actions']})
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'invalid.json'
            for data in variants:
                with self.subTest(data=data):
                    path.write_text(json.dumps(data), encoding='utf-8')
                    with self.assertRaisesRegex(ValueError, 'Invalid graph JSON'):
                        load_graph_from_json(str(path))
            path.write_text('{', encoding='utf-8')
            with self.assertRaises(ValueError):
                load_graph_from_json(str(path))
        with self.assertRaises(FileNotFoundError):
            load_graph_from_json(str(DATASETS / 'missing.json'))

    def test_observation_and_mask_snapshots(self):
        env = ADAttackEnv(load_graph_from_json(str(DATASETS / "ad_graph_synthetic.json")))
        obs, info = env.reset(seed=42)
        snapshot = copy.deepcopy(obs)
        mask_snapshot = info['action_mask'].copy()
        policy_mask = env.action_masks()
        self.assertEqual(policy_mask.dtype, np.bool_)
        np.testing.assert_array_equal(policy_mask, mask_snapshot)
        policy_mask[:] = False
        self.assertTrue(env.action_masks()[0])
        new_obs, _, _, _, new_info = env.step(0)
        for key in obs:
            np.testing.assert_array_equal(obs[key], snapshot[key])
        np.testing.assert_array_equal(info['action_mask'], mask_snapshot)
        np.testing.assert_array_equal(new_info['action_mask'], env.action_masks())
        new_obs['node_privileges'][:] = 4
        new_obs['controlled_nodes'][:] = 0
        new_obs['credentials_held'][:] = 0
        new_obs['active_edges'][:] = 0
        new_info['action_mask'][:] = 0
        self.assertEqual(env.state.node_privileges['Workstation'], 1)
        self.assertIn('Workstation', env.state.controlled_nodes)
        self.assertIn(Credential.KERBEROS_TGT, env.state.credentials_held)
        self.assertTrue(env.action_masks().any())

    def test_deadlock_initial_and_after_transition(self):
        graph = load_graph_from_json(str(DATASETS / "ad_graph_synthetic.json"))
        with self.assertRaisesRegex(ValueError, 'Initial state'):
            ADAttackEnv(json_path=DATASETS / "test_deadlock.json").reset()
        env = ADAttackEnv(graph)
        env.reset(seed=42)
        original = env.action_manager.get_action_mask

        def defender_mask(state):
            if state.current_node != 'Internet':
                env.action_manager.active_edges.clear()
            return original(state)

        with patch.object(env.action_manager, 'get_action_mask', side_effect=defender_mask):
            _, reward, done, truncated, info = env.step(0)
        self.assertTrue(done)
        self.assertFalse(truncated)
        self.assertEqual(reward, -100)
        self.assertEqual(info['termination_reason'], 'deadlock')
        self.assertFalse(info['action_mask'].any())

    def test_external_deadlock_fails_before_policy_sampling(self):
        env = ADAttackEnv(load_graph_from_json(str(DATASETS / "ad_graph_synthetic.json")))
        env.reset(seed=42)
        env.action_manager.active_edges.clear()
        with self.assertRaisesRegex(RuntimeError, 'Deadlock'):
            env.action_masks()
        _, reward, done, _, info = env.step(0)
        self.assertTrue(done and info['deadlock'])
        self.assertEqual(reward, -100)

    def test_repeated_actions_are_penalized(self):
        env = ADAttackEnv(load_graph_from_json(str(DATASETS / "ad_graph_synthetic.json")), max_steps=3)
        env.reset(seed=42)
        _, reward, _, _, info = env.step(0)
        self.assertEqual(reward, -2)
        self.assertEqual(info['action_mask'][0], 0)
        before = copy.deepcopy(env.state)
        for expected in [-100, -200]:
            _, reward, done, truncated, _ = env.step(0)
            self.assertEqual(reward, expected)
            self.assertFalse(done)
            self.assertEqual(env.state, before)
        self.assertTrue(truncated)

    def test_gymnasium_contract(self):
        check_env(ADAttackEnv(load_graph_from_json(str(DATASETS / "ad_graph_synthetic.json"))), skip_render_check=True)

    def test_success_and_monotonic_privileges(self):
        env = ADAttackEnv(load_graph_from_json(str(DATASETS / "ad_graph_synthetic.json")))
        obs, info = env.reset(seed=42)
        np.testing.assert_array_equal(info['action_mask'], [1, 0, 0, 0, 0, 0])
        self.assertEqual(info['action_mask'].dtype, np.int8)
        for action in [0, 1, 2, 3, 5]:
            self.assertEqual(info['action_mask'][action], 1)
            obs, reward, done, truncated, info = env.step(action)
            self.assertTrue(env.observation_space.contains(obs))
            self.assertEqual(reward, 100.0 if action == 5 else (-2.0 if action == 0 else -1.0))
            self.assertFalse(truncated)
            if action == 3:
                self.assertEqual(info["action_mask"][4], 0)
                self.assertEqual(env.state.node_privileges['Server'], Privilege.SYSTEM)
        self.assertTrue(done)
        self.assertTrue(info['is_success'])

    def test_each_prerequisite_and_checkpoint(self):
        env = ADAttackEnv(load_graph_from_json(str(DATASETS / "ad_graph_synthetic.json")))
        env.reset(seed=42)
        manager = env.action_manager
        action = manager.actions[1]
        env.state.current_node = 'Server'
        env.state.controlled_nodes.add('Workstation')
        env.state.node_privileges['Workstation'] = Privilege.USER
        env.state.credentials_held.add(Credential.KERBEROS_TGT)
        self.assertTrue(manager.check_prerequisite(env.state, action))
        for field in ['edge', 'control', 'privilege', 'credential']:
            state = copy.deepcopy(env.state)
            if field == 'edge':
                manager.active_edges.remove(('Workstation', 'Workstation'))
            elif field == 'control':
                state.controlled_nodes.remove('Workstation')
            elif field == 'privilege':
                state.node_privileges['Workstation'] = 0
            else:
                state.credentials_held.clear()
            self.assertFalse(manager.check_prerequisite(state, action))
            manager.active_edges = set(manager.initial_active_edges)
        env.state.controlled_nodes.remove('Workstation')
        env.state.current_node = 'Workstation'
        self.assertTrue(manager.check_prerequisite(env.state, action))

    def test_invalid_action_and_time_limit(self):
        env = ADAttackEnv(load_graph_from_json(str(DATASETS / "ad_graph_synthetic.json")), max_steps=2)
        obs, info = env.reset(seed=42)
        before = copy.deepcopy(env.state)
        for expected_truncation in [False, True]:
            after, reward, done, truncated, info = env.step(5)
            self.assertEqual(before, env.state)
            for key in obs:
                if key != "remaining_steps":
                    np.testing.assert_array_equal(obs[key], after[key])
            self.assertEqual(reward, -200.0 if expected_truncation else -100.0)
            self.assertFalse(done)
            self.assertEqual(truncated, expected_truncation)
        with self.assertRaises(Exception):
            env.step(0)

    def test_detection_and_seed(self):
        graph = load_graph_from_json(str(DATASETS / "ad_graph_synthetic.json"))
        actions = list(graph.actions)
        actions[0] = replace(actions[0], detection_probability=1.0)
        env = ADAttackEnv(ADActionManager(actions, entry_node=graph.entry_node, target_node=graph.target_node))
        for _ in range(2):
            env.reset(seed=42)
            before = copy.deepcopy(env.state)
            _, reward, done, truncated, info = env.step(0)
            self.assertEqual(env.state, before)
            self.assertEqual(reward, -100.0)
            self.assertTrue(done and info['detected'])
            self.assertFalse(truncated or info['is_success'])
        actions[0] = replace(actions[0], detection_probability=0.5)
        check_env(ADAttackEnv(ADActionManager(actions, entry_node=graph.entry_node, target_node=graph.target_node)), skip_render_check=True)

    def test_live_block_reset_isolation_and_out_of_range(self):
        graph = load_graph_from_json(str(DATASETS / "ad_graph_synthetic.json"))
        env = ADAttackEnv(graph)
        _, info = env.reset(seed=42)
        info['action_mask'][:] = 0
        env.action_manager.active_edges.clear()
        _, reward, _, _, info = env.step(0)
        self.assertEqual(reward, -100)
        self.assertTrue(info['deadlock'])
        self.assertTrue(graph.active_edges)
        _, info = env.reset(seed=42)
        self.assertEqual(info['action_mask'][0], 1)
        for action in [-1, 6, 1.5, True]:
            with self.assertRaises(ValueError):
                env.step(action)
        self.assertEqual(env.step_count, 0)

    def test_domain_admin_goal_and_valid_time_limit(self):
        graph = load_graph_from_json(str(DATASETS / "ad_graph_synthetic.json"))
        first = replace(graph.actions[0], granted_privilege=Privilege.DOMAIN_ADMIN)
        env = ADAttackEnv(ADActionManager([first], entry_node=graph.entry_node, target_node=graph.target_node))
        env.reset(seed=42)
        _, reward, done, _, info = env.step(0)
        self.assertTrue(done)  # Only action exhausted: deadlock, not target success.
        self.assertFalse(info['is_success'])
        self.assertEqual(reward, -100)
        env = ADAttackEnv(graph, max_steps=1)
        env.reset(seed=42)
        _, reward, done, truncated, _ = env.step(0)
        self.assertEqual(reward, -200)
        self.assertTrue(truncated)
        self.assertFalse(done)


if __name__ == '__main__':
    unittest.main()
