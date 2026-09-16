"""Independent checks for prerequisite-aware paths and remediation rerouting."""
import json
from pathlib import Path
import unittest
import tempfile
import numpy as np
import networkx as nx
from ad_attack_env import ADAttackEnv, ADAction, ADActionManager, Credential, Privilege, load_graph_from_json
from research_benchmark import shortest_actions, cuts, wilson, state_graph, evaluate, greedy_stealth_policy
from prepare_ad_graph import normalize

ROOT = Path(__file__).resolve().parent


class ResearchTests(unittest.TestCase):
    def test_knowledge_discovery_gates_action_without_privilege_gain(self):
        data = {
            'entry_node': 'WS01', 'target_node': 'goal',
            'actions': [
                dict(source_node='WS01', target_node='WS01', technique_name='Discovery',
                     req_privilege='GUEST', granted_privilege='GUEST', req_credentials=[],
                     granted_credentials=['ad_account_list'], detection_prob=0),
                dict(source_node='WS01', target_node='goal', technique_name='Use knowledge',
                     req_privilege='GUEST', granted_privilege='USER',
                     req_credentials=['ad_account_list'], granted_credentials=[], detection_prob=0),
            ]}
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)/'knowledge.json'
            path.write_text(json.dumps(data), encoding='utf-8')
            env = ADAttackEnv(load_graph_from_json(str(path)))
        env.reset(seed=42)
        self.assertEqual(env.action_masks().tolist(), [True, False])
        env.step(0)
        self.assertEqual(env.state.node_privileges['WS01'], Privilege.GUEST)
        self.assertEqual(env.state.controlled_nodes, {'WS01'})
        self.assertIn(Credential.AD_ACCOUNT_LIST, env.state.credentials_held)
        self.assertEqual(env.action_masks().tolist(), [False, True])
        self.assertTrue(env.step(1)[2])
        env.close()

    def test_branch_choice_includes_immediate_detection(self):
        # Stub validates measurement only, not learned PPO performance.
        class FixedPolicy:
            def predict(self, obs, **kwargs):
                return 0, None
        manager = ADActionManager([
            ADAction('entry', 'goal', 'noisy', detection_probability=1),
            ADAction('entry', 'goal', 'quiet'),
        ], entry_node='entry', target_node='goal')
        stats, rows = evaluate(manager, 'ppo', FixedPolicy(), None, 5, 42)
        self.assertEqual(stats['detection_rate'], 1)
        self.assertEqual(stats['first_branch_reached'], 5)
        self.assertEqual(stats['no_branch_observed'], 0)
        self.assertEqual(stats['first_branch_choices'][0]['action_rates'], {'0': 1, '1': 0})
        self.assertTrue(all(r['first_branch']['selected_action'] == 0 for r in rows))

    def test_forced_path_has_no_observed_branch(self):
        manager = ADActionManager([ADAction('entry', 'goal', 'forced')],
                                  entry_node='entry', target_node='goal')
        stats, rows = evaluate(manager, 'dijkstra', None, [0], 3, 42)
        self.assertEqual(stats['first_branch_reached'], 0)
        self.assertEqual(stats['no_branch_observed'], 3)
        self.assertEqual(stats['first_branch_choices'], [])
        self.assertTrue(all(r['first_branch'] is None for r in rows))

    def test_current_synthetic_has_exactly_one_feasible_sequence(self):
        manager = load_graph_from_json(str(ROOT/'datasets/ad_graph_synthetic.json'))
        graph, entry, goals = state_graph(manager)
        sequences = [
            [graph[u][v]['action'] for u, v in zip(path, path[1:])]
            for target in goals for path in nx.all_simple_paths(graph, entry, target)
        ]
        self.assertEqual(sequences, [[0, 1, 2, 3, 5]])

    def test_shortest_path_includes_credential_and_privilege_self_loops(self):
        manager = load_graph_from_json(str(ROOT/'datasets/ad_graph_scored.json'))
        path, _ = shortest_actions(manager)
        self.assertEqual(path, [0, 1, 2, 3, 5])
        result = cuts(manager, True)
        redundant = next(r for r in result if r['item'] == ['Workstation', 'Server'])
        self.assertTrue(redundant['verified_cut'])
        self.assertTrue(all(r['verified_cut'] for r in result))

    def test_alternative_route_prevents_false_choke_point(self):
        manager = ADActionManager([
            ADAction('entry', 'left', 'left'),
            ADAction('entry', 'right', 'right'),
            ADAction('left', 'goal', 'finish-left', req_privilege=Privilege.USER),
            ADAction('right', 'goal', 'finish-right', req_privilege=Privilege.USER),
        ], entry_node='entry', target_node='goal')
        path, _ = shortest_actions(manager)
        self.assertEqual(len(path), 2)
        graph, entry, goals = state_graph(manager)
        feasible_paths = [path for target in goals
                          for path in nx.all_simple_paths(graph, entry, target)]
        self.assertGreaterEqual(len(feasible_paths), 2)
        self.assertFalse(any(r['verified_cut'] for r in cuts(manager, True)))

    def test_initial_deadlock_and_certain_detection_unreachable(self):
        manager = load_graph_from_json(str(ROOT/'datasets/test_deadlock.json'))
        self.assertIsNone(shortest_actions(manager)[0])
        manager = ADActionManager([ADAction('entry', 'goal', 'blocked', detection_probability=1)],
                                  entry_node='entry', target_node='goal')
        self.assertIsNone(shortest_actions(manager)[0])

    def test_normalization_and_no_fabricated_reverse_memberships(self):
        data = json.loads((ROOT/'datasets/sharphound_sample_large.json').read_text())
        graph, audit = normalize(data)
        self.assertEqual(len(graph), 241)
        self.assertEqual(audit['unresolved'], [])
        self.assertFalse(any(audit['raw_reachability_to_dcs'].values()))
        self.assertFalse(audit['rl_export_ready'])
        backup_group = next(g for g in data['groups'] if g['Name'].startswith('BACKUP_OPERATORS'))
        backup_user = next(u for u in data['users'] if u['SamAccountName']=='admin_backup')
        self.assertFalse(graph.has_edge(backup_group['ObjectIdentifier'], backup_user['ObjectIdentifier']))

    def test_wilson_zero_success_still_has_uncertainty(self):
        lo, hi = wilson(0, 1000)
        self.assertAlmostEqual(lo, 0)
        self.assertGreater(hi, 0)


    def test_greedy_stealth_picks_lowest_pd_in_mask(self):
        """Greedy Stealth luôn chọn action có p_d thấp nhất trong các action hợp lệ theo mask."""
        # Entry -> goal: 2 actions, p_d=0.5 và p_d=0.1. Greedy phải luôn chọn action có p_d=0.1.
        manager = ADActionManager([
            ADAction('entry', 'goal', 'noisy', detection_probability=0.5),
            ADAction('entry', 'goal', 'quiet', detection_probability=0.1),
        ], entry_node='entry', target_node='goal')
        env = ADAttackEnv(manager)
        env.reset(seed=42)
        mask = env.action_masks()
        chosen = greedy_stealth_policy(env, mask)
        self.assertEqual(chosen, 1, "Greedy Stealth phải chọn action index 1 (p_d=0.1 thấp hơn 0.5)")
        self.assertAlmostEqual(env.get_action_p_d(chosen), 0.1)
        env.close()

    def test_greedy_stealth_bait_in_multipath_graph(self):
        """Trên graph đa nhánh, Greedy Stealth chọn nhánh 'mồi' (p_d bước đầu thấp, bẫy cuối cao).

        Xác nhận thiết kế bằng chứng: tại bước rẽ đầu tiên (sau Kerberoasting),
        Greedy Stealth chọn Staging_Server (action 2, p_d=0.05) thay vì Server (action 4, p_d=0.10).
        Nhánh đó dẫn tới bước cuối p_d=0.85 — bẫy Greedy không nhìn thấy trước.
        """
        multipath = load_graph_from_json(str(ROOT / 'datasets' / 'ad_graph_multipath.json'))
        env = ADAttackEnv(multipath)
        env.reset(seed=42)
        # Bước 1: Phishing — chỉ 1 action hợp lệ
        mask0 = env.action_masks()
        self.assertEqual(np.count_nonzero(mask0), 1, "Tại Internet chỉ có 1 action (Phishing)")
        env.step(greedy_stealth_policy(env, mask0))
        # Bước 2: Kerberoasting — chỉ 1 action hợp lệ sau Phishing
        mask1 = env.action_masks()
        env.step(greedy_stealth_policy(env, mask1))
        # Bước 3: Bước rẽ — Greedy thấy Staging_Server (p_d=0.05) và Server (p_d=0.10)
        mask2 = env.action_masks()
        branch_action = greedy_stealth_policy(env, mask2)
        # action 2 = Lateral Move to Staging (p_d=0.05) — Greedy nên chọn đây
        # action 4 = Service Account Logon (p_d=0.10) — nhánh stealth an toàn toàn cục
        self.assertEqual(branch_action, 2,
                         "Greedy Stealth phải bị dẫn vào bẫy: chọn Staging (p_d=0.05) thay vì Server (p_d=0.10)")
        # Xác nhận p_d của action cuối trên nhánh bẫy là 0.85
        self.assertAlmostEqual(multipath.actions[3].detection_probability, 0.85,
                               msg="Action kết thúc nhánh noisy phải có p_d=0.85")
        env.close()

    def test_get_action_p_d_and_cumulative_survival(self):
        """get_action_p_d() trả đúng p_d; cumulative_survival() tính tích (1-p_d)."""
        manager = load_graph_from_json(str(ROOT / 'datasets' / 'ad_graph_synthetic.json'))
        env = ADAttackEnv(manager)
        env.reset(seed=42)
        # action 0 = Phishing, p_d=0.1
        self.assertAlmostEqual(env.get_action_p_d(0), 0.1)
        # action 1 = Kerberoasting, p_d=0.0
        self.assertAlmostEqual(env.get_action_p_d(1), 0.0)
        with self.assertRaises(IndexError):
            env.get_action_p_d(999)
        # Survival cho chuỗi [0,1]: (1-0.1)*(1-0.0) = 0.9
        self.assertAlmostEqual(env.cumulative_survival([0, 1]), 0.9)
        env.close()


if __name__ == '__main__':
    unittest.main()
