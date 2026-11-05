import sys, json, time
exec(open(sys.argv[1]).read().split('with membership_index')[0])
from functools import lru_cache
with membership_index.fast_membership(), legal_cache.fast_legal_actions():
    env = v22.make_env22(cfg, table, pmax, g, acts, task)
    memo = {}
    def p_goal(state):
        k = env.decision_key(state)
        if k in memo: return memo[k]
        legal = env.legal_actions(state)
        if not legal: memo[k] = 0.0; return 0.0
        tot = 0.0
        for a in legal:
            for pr, s, d in env.outcome_distribution(state, a):
                if pr == 0: continue
                nxt, r, done, info = env.outcome(state, a, s, d)
                tot += pr * (1.0 if info['is_goal'] else (0.0 if done else p_goal(nxt)))
        memo[k] = tot / len(legal); return memo[k]
    s0 = env.initial_state()
    legal0 = env.legal_actions(s0)
    p = p_goal(s0)
    print(json.dumps({'entry': task['entry'][-4:], 'legal_actions_at_start': len(legal0), 'uniform_random_goal_probability': p,
                      'expected_episodes_per_success': (1 / p) if p else None, 'states': len(memo)}))
