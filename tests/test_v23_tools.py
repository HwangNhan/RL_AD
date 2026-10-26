import pytest

from rladpath.experiment_v2 import fixtures_v22 as fx
from rladpath.experiment_v2 import v22, v23


def test_scaled_episodes_clip_and_fixed_budget():
    rule = {'per_state': 50, 'minimum': 10000, 'maximum': 100000}
    assert v23.scaled_episodes(rule, 100) == 10000
    assert v23.scaled_episodes(rule, 692) == 34600
    assert v23.scaled_episodes(rule, 5000) == 100000
    assert v23.scaled_episodes({'episodes': 10000}, 5000) == 10000
    assert v23.scaled_episodes({'per_state': 75, 'minimum': 15000, 'maximum': 120000}, 1097) == 82275


def test_counting_env_is_transparent_and_counts_tried_pairs():
    cfg = v22.read_config()
    table, p_max = v22.load_table22(v22.ROOT / cfg['data']['action_table'])
    f = fx.alert_switch()
    env = v22.make_env22(cfg, table, p_max, f['graph'], f['actions'], {'entry': 'C0', 'target': 'T', 'horizon': 8})
    hp = {'alpha': 0.5, 'alpha_schedule': 'visit', 'gamma': 1.0, 'epsilon_start': 1.0, 'epsilon_min': 0.05,
          'epsilon_decay': 0.999, 'exploration': 'epsilon_greedy', 'reverse_episode_replay': True, 'reverse_replay_passes': 1}
    q1, tried, info = v23.train(env, 7, hp, 300)
    from rladpath.experiment_v2 import tuning_v22 as tu
    q2, _ = tu.train(env, 7, {**hp, 'episodes': 300})
    assert q1 == q2                                            # the proxy changes nothing in training
    assert tried and all(n > 0 for n in tried.values()) and info['episodes'] == 300


def cluster(q, seeds=5, acc=0.95, fb=0.01):
    return {'mean_q_over_dp': q, 'seeds_q_over_dp_at_least_095': seeds, 'mean_switch_accuracy_weighted': acc,
            'mean_fallback_occupancy': fb}


def test_selection_follows_the_locked_order_and_ignores_baseline_wins():
    candidates = {
        'A': {'total_episodes': 60000, 'clusters': [cluster(0.90), cluster(0.99)]},
        'B': {'total_episodes': 300000, 'clusters': [cluster(0.96, seeds=3), cluster(0.99)]},
        'C': {'total_episodes': 300000, 'clusters': [cluster(0.96, seeds=4), cluster(0.99)]},   # same rule 1, better rule 2
        'D': {'total_episodes': 500000, 'clusters': [cluster(0.96, seeds=4), cluster(0.99)]}}   # tie up to rule 5
    winner, _ = v23.select(candidates)
    assert winner == 'C'


def test_rule_one_dominates_everything_else():
    candidates = {'X': {'total_episodes': 1, 'clusters': [cluster(0.94, acc=1.0, fb=0.0)]},
                  'Y': {'total_episodes': 10 ** 9, 'clusters': [cluster(0.95, seeds=0, acc=0.5, fb=0.5)]}}
    assert v23.select(candidates)[0] == 'Y'
