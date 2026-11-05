"""R3 probe: cost of the goal filter's reachability test on the 1026 task.  python scripts/r3_probes/r3_reach_cost.py"""
import json, sys, time, threading
from pathlib import Path
src = (Path(__file__).parent / 'r3_train_filtered.py').read_text(encoding='utf-8').split('with membership_index')[0]
exec(compile(src, 'r3_train_filtered', 'exec'))
with membership_index.fast_membership(), legal_cache.fast_legal_actions():
    env = v22.make_env22(cfg, table, pmax, g, acts, task)
    wrapped = GoalFilteredEnv(env)
    s0 = env.initial_state()
    stop = threading.Event()
    def report():
        t0 = time.perf_counter()
        while not stop.wait(20):
            print(json.dumps({'elapsed': round(time.perf_counter() - t0), 'reach_memo': len(wrapped._reach)}), flush=True)
    threading.Thread(target=report, daemon=True).start()
    t = time.perf_counter()
    offered = wrapped.legal_actions(s0)
    stop.set()
    print(json.dumps({'seconds': round(time.perf_counter() - t, 1), 'legal': len(env.legal_actions(s0)), 'offered': len(offered),
                      'reach_memo': len(wrapped._reach), 'true': sum(wrapped._reach.values())}), flush=True)
