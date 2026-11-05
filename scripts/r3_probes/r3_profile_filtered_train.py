"""R3 probe: profile training with the goal filter (no DP).  python scripts/r3_probes/r3_profile_filtered_train.py <episodes>"""
import cProfile, pstats, sys, time
from pathlib import Path
src = (Path(__file__).parent / 'r3_train_filtered.py').read_text(encoding='utf-8').split('with membership_index')[0]
exec(compile(src, 'r3_train_filtered', 'exec'))
with membership_index.fast_membership(), legal_cache.fast_legal_actions():
    env = v22.make_env22(cfg, table, pmax, g, acts, task)
    wrapped = GoalFilteredEnv(env)
    import threading, json as _j
    stop = threading.Event()
    def report():
        t0 = time.perf_counter()
        while not stop.wait(20):
            print(_j.dumps({'elapsed': round(time.perf_counter() - t0), 'reach_memo': len(wrapped._reach), 'stats': wrapped.stats}), flush=True)
    threading.Thread(target=report, daemon=True).start()
    pr = cProfile.Profile(); t = time.perf_counter(); pr.enable()
    q, tried, info = v23.train(wrapped, 1, {**hp, 'exploration': 'epsilon_greedy'}, int(sys.argv[1]))
    pr.disable(); stop.set()
    print('seconds', round(time.perf_counter() - t, 1), 'first_success', info['first_success_episode'], 'success_rate', info['training_success_rate'],
          'reach_memo', len(wrapped._reach), 'stats', wrapped.stats)
    pstats.Stats(pr).sort_stats('tottime').print_stats(12)
