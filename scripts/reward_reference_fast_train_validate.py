"""Validate reward_reference_fast_train.FastTrainEnv against the old training path on REAL tasks (plan r4).

    python scripts/reward_reference_fast_train_validate.py <pilot_plan_r4.yaml> <out dir> <part> [options]

Parts (each writes <out dir>/<part>.jsonl, one row per run; every mismatch is written, nothing stops early):
* shadow   --entry 1026 --horizons 1,2,3,4 --episodes N --seed 1
    trains on the OLD path (GoalFilteredEnv(env), locked v23.train) and, at every call the trainer makes, computes the fast
    answer on the same state: offered list (ordered) and every sampled transition (same RNG state cloned before the draw:
    next state, reward, done, info, decision key, RNG state after). Also, for every distinct decision state the training
    visits (up to --all-actions-states per horizon), both forced outcomes of EVERY legal (unfiltered) action.
    Coverage counters: remaining steps, success/failure, goal early / at the last step, horizon, dead end, retry after a
    failure, states holding -512/-544 group privileges, capabilities (GenericAll, WriteDacl, WriteOwner, ...).
* train    --entry 1026 --horizon 4 --episodes N --seeds 1[,2,3] [--checkpoints a,b]
    two independent runs per seed, old path then fast path: Q-table ==, tried pairs ==, trainer info == (except time),
    filter stats ==, checkpoint Q-tables ==; wall time of each.
"""
from __future__ import annotations

import argparse
import json
import random
import sys
import time
from collections import Counter
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
sys.path.insert(0, str(ROOT / 'src'))

from r3_tuning import build, horizon_of  # noqa: E402
from reward_reference_pilot import sha256  # noqa: E402
from rladpath.env import legal_cache, membership_index  # noqa: E402
from rladpath.env import reward_reference as rr  # noqa: E402
from rladpath.env import reward_reference_fast_train as ft  # noqa: E402
from rladpath.env.goal_filter import GoalFilteredEnv  # noqa: E402
from rladpath.experiment_v2 import v22, v23  # noqa: E402

sys.setrecursionlimit(10_000)


def privileged(ad):
    groups = {g for _, g in ad.added_memberships} | set(ad.controlled_principals)
    return any(str(g).endswith(('-512', '-544')) for g in groups)


class Shadow:
    """GoalFilteredEnv(env) for the trainer (the old path decides everything); the fast path is computed alongside."""

    def __init__(self, env, cover, mismatches, visited):
        self._env, self._old, self._new = env, GoalFilteredEnv(env), ft.FastTrainEnv(env)
        self.cover, self.mismatches, self.visited = cover, mismatches, visited

    def __getattr__(self, name):
        return getattr(self._old, name)

    def legal_actions(self, state):
        old = self._old.legal_actions(state)
        new = self._new.legal_actions(state)
        self.cover['offered_lists_compared'] += 1
        if new != old:
            self.mismatches.append({'kind': 'offered_list', 'remaining': state.ad_state.remaining_steps,
                                    'old': list(old), 'new': list(new)})
        return old

    def sampled_transition(self, state, action_id, rng):
        clone = random.Random()
        clone.setstate(rng.getstate())
        old = self._old.sampled_transition(state, action_id, rng)
        new = self._new.sampled_transition(state, action_id, clone)
        c = self.cover
        c['transitions_compared'] += 1
        c[f'remaining_{state.ad_state.remaining_steps}'] += 1
        c['success' if old[3]['success'] else 'failure'] += 1
        c['terminal:' + str(old[3]['terminal_reason'])] += 1
        if old[3]['is_goal']:
            c['goal_last_step' if state.ad_state.remaining_steps == 1 else 'goal_early'] += 1
        if action_id in state.failed_actions:
            c['retry_after_failure'] += 1
        if privileged(state.ad_state):
            c['transitions_from_privileged_state'] += 1
        c['capability:' + str(self._env.actions_dict[action_id].get('capability'))] += 1
        same = (new == old, clone.getstate() == rng.getstate(),
                self._env.decision_key(new[0]) == self._env.decision_key(old[0]))
        if not all(same):
            self.mismatches.append({'kind': 'sampled_transition', 'action': action_id, 'tuple_equal': same[0],
                                    'rng_equal': same[1], 'key_equal': same[2]})
        key = self._env.decision_key(state)
        if key not in self.visited:
            self.visited[key] = state
        return old


def all_actions_check(env, states, cover, mismatches, deadline):
    for state in states:
        if time.perf_counter() > deadline:
            cover['all_actions_deadline_reached'] = 1
            return
        cover['all_actions_states'] += 1
        cover['all_actions_privileged_states'] += privileged(state.ad_state)
        for action_id in env.legal_actions(state):
            for success in (True, False):
                new = ft.outcome(env, state, action_id, success)
                old = env.outcome(state, action_id, success, False)
                cover['all_actions_outcomes_compared'] += 1
                cover['all_actions_capability:' + str(env.actions_dict[action_id].get('capability'))] += 1
                if new != old or env.decision_key(new[0]) != env.decision_key(old[0]):
                    mismatches.append({'kind': 'forced_outcome', 'action': action_id, 'success': success,
                                       'remaining': state.ad_state.remaining_steps})


def hp_of(plan):
    q = plan['q_learning']
    return {k: q[k] for k in ('alpha', 'alpha_schedule', 'gamma', 'epsilon_start', 'epsilon_min', 'epsilon_decay',
                              'reverse_episode_replay', 'reverse_replay_passes', 'exploration')}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('plan')
    parser.add_argument('out')
    parser.add_argument('part', choices=('shadow', 'train'))
    parser.add_argument('--entry', default='1026')
    parser.add_argument('--horizons', default='1,2,3,4')
    parser.add_argument('--horizon', type=int, default=4)
    parser.add_argument('--episodes', type=int, required=True)
    parser.add_argument('--seed', type=int, default=1)
    parser.add_argument('--seeds', default='1')
    parser.add_argument('--checkpoints', default='')
    parser.add_argument('--all-actions-states', type=int, default=60)
    parser.add_argument('--all-actions-seconds', type=float, default=600.0)
    a = parser.parse_args()
    plan = yaml.safe_load(open(a.plan, encoding='utf-8'))
    for path, digest in plan['locked'].items():
        if sha256(ROOT / path) != digest:
            raise SystemExit(f'changed since the r4 plan was written: {path}')
    r3 = yaml.safe_load(open(ROOT / plan['r3_plan'], encoding='utf-8'))
    graph, actions = build(r3)
    cfg = v22.read_config(ROOT / r3['env_config']['path'])
    table, p_max = v22.load_table22(ROOT / r3['risk_table']['path'])
    entry = next(e for e in r3['split']['tuning_entries'] if e.endswith('-' + a.entry))
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    hp = hp_of(plan)

    def env_for(horizon):
        return rr.make_reference_env('base', cfg, table, p_max, graph, actions,
                                     {'entry': entry, 'target': r3['target'], 'horizon': horizon, 'goal_mode': r3['goal_mode']})

    def write(row):
        with open(out / f'{a.part}.jsonl', 'a', encoding='utf-8') as handle:
            handle.write(json.dumps(row, default=str) + '\n')
        print(json.dumps({k: v for k, v in row.items() if k not in ('coverage', 'mismatches', 'runs')}), flush=True)

    with membership_index.fast_membership(), legal_cache.fast_legal_actions():
        if a.part == 'shadow':
            for horizon in [int(h) for h in a.horizons.split(',') if h]:
                env = env_for(horizon)
                cover, mismatches, visited = Counter(), [], {}
                shadow = Shadow(env, cover, mismatches, visited)
                t0 = time.perf_counter()
                _, _, info = v23.train(shadow, a.seed, hp, a.episodes)
                t1 = time.perf_counter()
                sample = [s for s in visited.values() if not env.is_goal(s) and s.ad_state.remaining_steps > 0]
                sample.sort(key=lambda s: (-privileged(s.ad_state), -s.ad_state.remaining_steps))  # privileged first
                all_actions_check(env, sample[:a.all_actions_states], cover, mismatches, time.perf_counter() + a.all_actions_seconds)
                write({'entry': entry, 'horizon': horizon, 'd_star': horizon_of(r3, entry), 'part': 'shadow', 'seed': a.seed,
                       'episodes': a.episodes, 'distinct_decision_states_visited': len(visited),
                       'training_success_rate': info['training_success_rate'], 'shadow_train_seconds': round(t1 - t0, 1),
                       'all_actions_seconds': round(time.perf_counter() - t1, 1), 'mismatch_count': len(mismatches),
                       'mismatches': mismatches[:200], 'coverage': dict(sorted(cover.items())), 'pass': not mismatches})
        else:
            env = env_for(a.horizon)
            checkpoints = tuple(int(c) for c in a.checkpoints.split(',') if c)
            for seed in [int(s) for s in a.seeds.split(',') if s]:
                runs = {}
                for name, make in (('old', GoalFilteredEnv), ('fast', ft.FastTrainEnv)):
                    snaps = []
                    wrapped = make(env)
                    kwargs = {'checkpoints': checkpoints, 'on_checkpoint': lambda ep, q, inf, s=snaps: s.append((ep, q))} if checkpoints else {}
                    t0 = time.perf_counter()
                    q_table, tried, info = v23.train(wrapped, seed, hp, a.episodes, **kwargs)
                    runs[name] = {'q': q_table, 'tried': tried, 'info': info, 'stats': dict(wrapped.stats), 'snaps': snaps,
                                  'seconds': time.perf_counter() - t0}
                o, f = runs['old'], runs['fast']
                drop = lambda d: {k: v for k, v in d.items() if k != 'training_seconds'}  # noqa: E731
                checks = {'q_table_equal': f['q'] == o['q'], 'tried_equal': f['tried'] == o['tried'],
                          'trainer_info_equal_except_time': drop(f['info']) == drop(o['info']),
                          'filter_stats_equal': f['stats'] == o['stats'], 'checkpoint_q_tables_equal': f['snaps'] == o['snaps']}
                write({'entry': entry, 'horizon': a.horizon, 'part': 'train', 'seed': seed, 'episodes': a.episodes,
                       'checkpoints': list(checkpoints), **checks, 'pass': all(checks.values()),
                       'old_seconds': round(o['seconds'], 1), 'fast_seconds': round(f['seconds'], 1),
                       'speedup': round(o['seconds'] / max(1e-9, f['seconds']), 1), 'q_table_size': len(f['q']),
                       'tried_pairs': len(f['tried']), 'training_success_rate': f['info']['training_success_rate'],
                       'first_success_episode': f['info']['first_success_episode'], 'filter_stats': f['stats']})


if __name__ == '__main__':
    main()
