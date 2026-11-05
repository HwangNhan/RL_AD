"""Tabular Q-learning trainer with a configurable initial Q-value (plan r6, optimistic initialisation; 2026-11-02).

Verbatim copy of the locked rladpath/training/q_trainer.py (sha256 f1df7f13...) in which EVERY literal initial / default
Q-value 0.0 (21 lines: new rows for the decision state and for a non-terminal next state, actions added to an existing row,
and the `.get(a, 0.0)` defaults of the reverse replay / double merge) is replaced by the parameter `q_init`, and nothing else.
With q_init = 0.0 the source is identical to the locked trainer after substituting `q_init` -> `0.0` and dropping the added
parameter / validation lines (tests/test_q_trainer_optimistic.py checks this, and bit-identical training).
Terminal transitions keep `target = reward` (terminal value 0); rewards and TD targets are unchanged; after its first update
an entry follows the unchanged update rule (it is never reset to q_init); the learning-rate schedule, exploration, tie-breaks
and RNG streams are unchanged.
"""
import random, collections, math, copy, time
from typing import Dict, Any, Tuple, List, Optional, Callable
from rladpath.domain.security_state import SecurityAwareState
from rladpath.env.security_aware_env import SecurityAwareEnv
from rladpath.training.state_keys import decision_key


def train_q_learning(
    env: SecurityAwareEnv,
    seeds: List[int],
    episodes_per_seed: int = 500,
    alpha: float = 0.1,
    gamma: float = 0.9,
    epsilon_start: float = 1.0,
    epsilon_min: float = 0.05,
    epsilon_decay: float = 0.99,
    *, rng_protocol: str = "legacy-shared-v1", alpha_schedule: str = "fixed",
    state_representation: str = 'full-v1',
    variant: str = 'standard',
    exploration: str = 'epsilon_greedy',
    temperature_start: float = 25.0,
    temperature_min: float = 0.5,
    temperature_decay: float = 0.995,
    reverse_episode_replay: bool = False,
    reverse_replay_passes: int = 1,
    q_init: float = 0.0,
    checkpoint_episodes: Optional[List[int]] = None,
    checkpoint_observer: Optional[Callable[[int, Dict[Any, Dict[str, float]], Dict[str, Any]], None]] = None,
) -> Tuple[Dict[Any, Dict[str, float]], Dict[str, Any]]:
    """Trains a tabular Q-learning policy across given training seeds."""
    if rng_protocol not in {'legacy-shared-v1', 'split-v1'} or alpha_schedule not in {'fixed', 'visit'}:
        raise ValueError('Invalid trainer protocol')
    if variant not in {'standard', 'double'}:
        raise ValueError(f'Invalid variant: {variant}')
    if exploration not in {'epsilon_greedy', 'boltzmann', 'count_based', 'type_balanced'}:
        raise ValueError(f'Invalid exploration: {exploration}')
    if type(reverse_episode_replay) is not bool:
        raise ValueError('reverse_episode_replay must be boolean')
    checkpoints=sorted(set(checkpoint_episodes or []))
    if checkpoint_observer is not None and len(seeds)!=1:
        raise ValueError('Checkpoint observation requires exactly one independent training seed')
    if any(type(ep) is not int or ep<0 or ep>episodes_per_seed for ep in checkpoints):
        raise ValueError('Checkpoint episodes must be integers within the training budget')
    if checkpoints and checkpoint_observer is None:
        raise ValueError('checkpoint_observer is required when checkpoint_episodes are configured')
    if not seeds or episodes_per_seed < 1 or not 0 < alpha <= 1 or not 0 <= gamma <= 1:
        raise ValueError('Invalid training budget/alpha/gamma')
    if not 0 <= epsilon_min <= epsilon_start <= 1 or not 0 < epsilon_decay <= 1:
        raise ValueError('Invalid epsilon schedule')
    if exploration == 'boltzmann' and (not 0 < temperature_min <= temperature_start or not 0 < temperature_decay <= 1):
        raise ValueError('Invalid temperature schedule')
    if not math.isfinite(q_init):
        raise ValueError('q_init must be finite')

    visits = collections.Counter()
    q_table: Dict[Any, Dict[str, float]] = {}
    q_table_a: Dict[Any, Dict[str, float]] = {}
    q_table_b: Dict[Any, Dict[str, float]] = {}
    episode_returns: List[float] = []
    episode_successes: List[bool] = []
    training_seconds=0.0;observer_seconds=0.0

    def observe(episode):
        nonlocal observer_seconds
        if checkpoint_observer is None or episode not in checkpoints:return
        started=time.perf_counter()
        checkpoint_observer(episode,copy.deepcopy(q_table),{
            'q_table_size':len(q_table),'training_seconds':training_seconds,
            'recorded_episodes':len(episode_returns)})
        observer_seconds+=time.perf_counter()-started

    observe(0)

    for seed in seeds:
        rng = random.Random(seed)
        choice_rng = rng if rng_protocol == 'legacy-shared-v1' else random.Random(f'{seed}:selection:split-v1')
        outcome_rng = rng if rng_protocol == 'legacy-shared-v1' else random.Random(f'{seed}:outcome:split-v1')
        update_rng = rng if rng_protocol == 'legacy-shared-v1' else random.Random(f'{seed}:double_split:split-v1')
        if rng_protocol == 'split-v1':
            rng = random.Random(f'{seed}:exploration:split-v1')
        epsilon = epsilon_start
        temperature = temperature_start

        for ep in range(episodes_per_seed):
            episode_started=time.perf_counter()
            state = env.initial_state()
            ep_return = 0.0
            is_success = False
            ep_transitions = []

            for _ in range(env.max_steps):
                if env.is_goal(state):
                    is_success = True
                    break

                legal = env.legal_actions(state)
                if not legal:
                    break

                s_key = decision_key(state, env, state_representation)
                if variant == 'standard':
                    if s_key not in q_table:
                        q_table[s_key] = {a: q_init for a in legal}
                    else:
                        for a in legal:
                            if a not in q_table[s_key]:
                                q_table[s_key][a] = q_init
                    effective_q = q_table[s_key]
                else:
                    if s_key not in q_table_a:
                        q_table_a[s_key] = {a: q_init for a in legal}
                        q_table_b[s_key] = {a: q_init for a in legal}
                    else:
                        for a in legal:
                            if a not in q_table_a[s_key]:
                                q_table_a[s_key][a] = q_init
                            if a not in q_table_b[s_key]:
                                q_table_b[s_key][a] = q_init
                    effective_q = {a: 0.5 * (q_table_a[s_key][a] + q_table_b[s_key][a]) for a in legal}

                # Action selection: epsilon-greedy, type-balanced, count-based, or Boltzmann
                if exploration == 'type_balanced':
                    if rng.random() < epsilon:
                        groups = {}
                        for a in legal:
                            act_type = None
                            if hasattr(env, 'get_action_params'):
                                try:
                                    act_type = env.get_action_params(a).action_type
                                except Exception:
                                    pass
                            if not act_type and hasattr(env, 'actions_dict'):
                                act_type = env.actions_dict.get(a, {}).get('type')
                            if not act_type:
                                act_type = 'UNKNOWN'
                            groups.setdefault(act_type, []).append(a)
                        chosen_type = choice_rng.choice(sorted(groups.keys()))
                        action = choice_rng.choice(groups[chosen_type])
                    else:
                        best_q = max(effective_q[a] for a in legal)
                        best_actions = [a for a in legal if effective_q[a] == best_q]
                        action = choice_rng.choice(best_actions)
                elif exploration == 'epsilon_greedy':
                    if rng.random() < epsilon:
                        action = choice_rng.choice(legal)
                    else:
                        best_q = max(effective_q[a] for a in legal)
                        best_actions = [a for a in legal if effective_q[a] == best_q]
                        action = choice_rng.choice(best_actions)
                elif exploration == 'count_based':
                    if rng.random() < epsilon:
                        min_v = min(visits[(s_key, a)] for a in legal)
                        candidates = [a for a in legal if visits[(s_key, a)] == min_v]
                        action = choice_rng.choice(candidates)
                    else:
                        best_q = max(effective_q[a] for a in legal)
                        best_actions = [a for a in legal if effective_q[a] == best_q]
                        if len(best_actions) > 1:
                            min_v = min(visits[(s_key, a)] for a in best_actions)
                            candidates = [a for a in best_actions if visits[(s_key, a)] == min_v]
                            action = choice_rng.choice(candidates)
                        else:
                            action = best_actions[0]
                else:  # Boltzmann / Softmax exploration
                    q_vals = [effective_q[a] for a in legal]
                    max_q = max(q_vals)
                    safe_temp = max(1e-6, temperature)
                    weights = [math.exp((q - max_q) / safe_temp) for q in q_vals]
                    action = choice_rng.choices(legal, weights=weights)[0]

                # Sampled transition
                next_state, reward, done, info = env.sampled_transition(state, action, rng=outcome_rng)
                ep_return += reward

                # Learning update
                s_prime_key = decision_key(next_state, env, state_representation)
                legal_prime = env.legal_actions(next_state)
                ep_transitions.append((s_key, action, reward, s_prime_key, legal_prime, done))

                visits[(s_key, action)] += 1
                rate = alpha if alpha_schedule == 'fixed' else alpha / math.sqrt(visits[(s_key, action)])

                if variant == 'standard':
                    if done or not legal_prime:
                        target = reward
                    else:
                        if s_prime_key not in q_table:
                            q_table[s_prime_key] = {a: q_init for a in legal_prime}
                        else:
                            for a in legal_prime:
                                if a not in q_table[s_prime_key]:
                                    q_table[s_prime_key][a] = q_init
                        max_next_q = max(q_table[s_prime_key][a] for a in legal_prime)
                        target = reward + gamma * max_next_q

                    old_q = q_table[s_key][action]
                    q_table[s_key][action] = old_q + rate * (target - old_q)
                else:  # Tabular Double Q-learning update
                    if not done and legal_prime:
                        if s_prime_key not in q_table_a:
                            q_table_a[s_prime_key] = {a: q_init for a in legal_prime}
                            q_table_b[s_prime_key] = {a: q_init for a in legal_prime}
                        else:
                            for a in legal_prime:
                                if a not in q_table_a[s_prime_key]:
                                    q_table_a[s_prime_key][a] = q_init
                                if a not in q_table_b[s_prime_key]:
                                    q_table_b[s_prime_key][a] = q_init

                    if update_rng.random() < 0.5:
                        if done or not legal_prime:
                            target = reward
                        else:
                            best_a = max(q_table_a[s_prime_key][a] for a in legal_prime)
                            candidates = [a for a in legal_prime if q_table_a[s_prime_key][a] == best_a]
                            a_star = choice_rng.choice(candidates)
                            target = reward + gamma * q_table_b[s_prime_key][a_star]
                        old_val = q_table_a[s_key][action]
                        q_table_a[s_key][action] = old_val + rate * (target - old_val)
                    else:
                        if done or not legal_prime:
                            target = reward
                        else:
                            best_b = max(q_table_b[s_prime_key][a] for a in legal_prime)
                            candidates = [a for a in legal_prime if q_table_b[s_prime_key][a] == best_b]
                            b_star = choice_rng.choice(candidates)
                            target = reward + gamma * q_table_a[s_prime_key][b_star]
                        old_val = q_table_b[s_key][action]
                        q_table_b[s_key][action] = old_val + rate * (target - old_val)

                state = next_state
                if done:
                    is_success = info.get('is_goal', False)
                    break

            if reverse_episode_replay and ep_transitions:
                for _ in range(max(1, reverse_replay_passes)):
                    for s_k, act, rwd, sp_k, leg_p, dn in reversed(ep_transitions):
                        visits[(s_k, act)] += 1
                        r_rate = alpha if alpha_schedule == 'fixed' else alpha / math.sqrt(visits[(s_k, act)])
                        if variant == 'standard':
                            if dn or not leg_p:
                                tgt = rwd
                            else:
                                if sp_k not in q_table:
                                    q_table[sp_k] = {a: q_init for a in leg_p}
                                tgt = rwd + gamma * max(q_table[sp_k].get(a, q_init) for a in leg_p)
                            o_q = q_table[s_k][act]
                            q_table[s_k][act] = o_q + r_rate * (tgt - o_q)
                        else:
                            if update_rng.random() < 0.5:
                                if dn or not leg_p:
                                    tgt = rwd
                                else:
                                    best_a = max(q_table_a[sp_k].get(a, q_init) for a in leg_p)
                                    cand = [a for a in leg_p if q_table_a[sp_k].get(a, q_init) == best_a]
                                    a_s = choice_rng.choice(cand)
                                    tgt = rwd + gamma * q_table_b[sp_k].get(a_s, q_init)
                                o_v = q_table_a[s_k][act]
                                q_table_a[s_k][act] = o_v + r_rate * (tgt - o_v)
                            else:
                                if dn or not leg_p:
                                    tgt = rwd
                                else:
                                    best_b = max(q_table_b[sp_k].get(a, q_init) for a in leg_p)
                                    cand = [a for a in leg_p if q_table_b[sp_k].get(a, q_init) == best_b]
                                    b_s = choice_rng.choice(cand)
                                    tgt = rwd + gamma * q_table_a[sp_k].get(b_s, q_init)
                                o_v = q_table_b[s_k][act]
                                q_table_b[s_k][act] = o_v + r_rate * (tgt - o_v)

            epsilon = max(epsilon_min, epsilon * epsilon_decay)
            temperature = max(temperature_min, temperature * temperature_decay)
            episode_returns.append(ep_return)
            episode_successes.append(is_success)
            training_seconds+=time.perf_counter()-episode_started
            observe(ep+1)

    if variant == 'double':
        all_states = set(q_table_a.keys()) | set(q_table_b.keys())
        q_table = {
            s: {
                a: 0.5 * (q_table_a.get(s, {}).get(a, q_init) + q_table_b.get(s, {}).get(a, q_init))
                for a in (set(q_table_a.get(s, {}).keys()) | set(q_table_b.get(s, {}).keys()))
            }
            for s in all_states
        }

    trace = {
        'total_episodes': len(episode_returns),
        'independent_model_count': 1,
        'seed_semantics': 'sequential streams within ONE model; call separately for independent models',
        'rng_protocol': rng_protocol, 'episode_returns': episode_returns,
        'episode_successes': episode_successes, 'training_interactions': sum(visits.values()),
        'mean_return_final_100': sum(episode_returns[-100:]) / min(100, len(episode_returns)),
        'success_rate_final_100': sum(episode_successes[-100:]) / min(100, len(episode_successes)),
        'q_table_size': len(q_table),
        'training_seconds_excluding_observers':training_seconds,
        'checkpoint_observer_seconds':observer_seconds,
        'hyperparameters': {
            'alpha': alpha, 'alpha_schedule': alpha_schedule, 'state_representation': state_representation,
            'gamma': gamma,
            'epsilon_start': epsilon_start,
            'epsilon_min': epsilon_min,
            'epsilon_decay': epsilon_decay,
            'episodes_per_seed': episodes_per_seed,
            'seeds': seeds,
            'variant': variant,
            'exploration': exploration,
            'exploration_strategy': exploration,
            'reverse_episode_replay': reverse_episode_replay,
            'reverse_replay_passes': reverse_replay_passes if reverse_episode_replay else 0,
            'reverse_replay_enabled': reverse_episode_replay,
            'q_init': q_init,
            'temperature_start': temperature_start,
            'temperature_min': temperature_min,
            'temperature_decay': temperature_decay,
        },
    }
    return q_table, trace



def train(env, seed, hp, episodes, checkpoints=(), on_checkpoint=None):
    """rladpath.experiment_v2.v23.train (locked) with this trainer and q_init = hp.get('q_init', 0.0); same wrapper, same
    CountingEnv, same returned (q_table, tried, info)."""
    from time import perf_counter
    from rladpath.experiment_v2.v23 import CountingEnv
    counting = CountingEnv(env)
    started = perf_counter()
    kwargs = {}
    if checkpoints:
        kwargs = {'checkpoint_episodes': [c for c in checkpoints if c <= episodes], 'checkpoint_observer': on_checkpoint}
    q_table, trace = train_q_learning(
        counting, [seed], episodes_per_seed=episodes, alpha=hp['alpha'], gamma=hp['gamma'], epsilon_start=hp['epsilon_start'],
        epsilon_min=hp['epsilon_min'], epsilon_decay=hp['epsilon_decay'], rng_protocol='split-v1',
        alpha_schedule=hp['alpha_schedule'], state_representation='decision-v3', exploration=hp['exploration'],
        reverse_episode_replay=hp['reverse_episode_replay'], reverse_replay_passes=hp['reverse_replay_passes'],
        q_init=float(hp.get('q_init', 0.0)), **kwargs)
    successes = trace['episode_successes']
    return q_table, counting.tried, {'training_seconds': perf_counter() - started, 'episodes': len(successes),
                                     'first_success_episode': next((i + 1 for i, s in enumerate(successes) if s), None),
                                     'training_success_rate': sum(successes) / len(successes), 'q_table_size': trace['q_table_size']}
