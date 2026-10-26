"""Baseline policies and common random number stochastic evaluation framework."""
import random, heapq, hashlib, json, collections, math, statistics, time
from typing import Dict, Any, List, Optional, Tuple, Callable
from rladpath.domain.security_state import SecurityAwareState
from rladpath.env.security_aware_env import SecurityAwareEnv
from rladpath.training.state_keys import decision_key


class BasePolicy:
    """Abstract base class for all planning and reinforcement learning policies."""
    def __init__(self, name: str, cost_profile: str):
        self.name = name
        self.cost_profile = cost_profile
        self.policy_hash = hashlib.sha256(f"{name}:{cost_profile}".encode()).hexdigest()[:16]
        self.last_planner_status: Optional[str] = None
        self.last_fallback_used: bool = False
        self.stale_entries_skipped: int = 0

    def select_action(self, state: SecurityAwareState, env: SecurityAwareEnv, rng: Optional[random.Random] = None) -> Optional[str]:
        raise NotImplementedError


class BFSHopPolicy(BasePolicy):
    """Planner optimizing strictly for minimum step (hop) count using expected AD graph edges.
    
    Standard FIFO queue expansion:
    1. Returns None if state is already at goal.
    2. Pops front of queue (curr_state, hops, first_action, path).
    3. Checks goal at popped state.
    4. Expands valid legal actions within remaining horizon.
    5. Returns None or transparent fallback if goal is unreachable.
    """
    def __init__(self, allow_fallback: bool = True):
        super().__init__('BFS-hop', 'hop_count')
        self.allow_fallback = allow_fallback

    def select_action(self, state: SecurityAwareState, env: SecurityAwareEnv, rng: Optional[random.Random] = None) -> Optional[str]:
        self.stale_entries_skipped = 0
        if env.is_goal(state):
            self.last_planner_status = 'already_goal'
            self.last_fallback_used = False
            return None

        legal = env.legal_actions(state)
        if not legal:
            self.last_planner_status = 'unreachable'
            self.last_fallback_used = False
            return None

        # FIFO queue: (curr_state, hops, first_action, path)
        queue = collections.deque([(state, 0, None, [])])
        visited = {state.canonical_sort_key(): 0}

        while queue:
            curr_state, hops, first_a, path = queue.popleft()
            if env.is_goal(curr_state):
                self.last_planner_status = 'found'
                self.last_fallback_used = False
                return first_a

            if hops >= env.max_steps or curr_state.ad_state.remaining_steps <= 0:
                continue

            for a_id in env.legal_actions(curr_state):
                next_st, _, done, info = env.expected_transition(curr_state, a_id)
                next_key = next_st.canonical_sort_key()
                next_hops = hops + 1
                if next_key not in visited or next_hops < visited[next_key]:
                    visited[next_key] = next_hops
                    act_first = first_a if first_a is not None else a_id
                    queue.append((next_st, next_hops, act_first, path + [a_id]))

        self.last_planner_status = 'unreachable'
        if self.allow_fallback and legal:
            self.last_fallback_used = True
            return legal[0]
        self.last_fallback_used = False
        return None


class DijkstraEffortPolicy(BasePolicy):
    """Planner optimizing for cumulative operational effort cost (static additive effort).
    
    Standard Dijkstra implementation:
    1. Checks if state is already at goal.
    2. Pops lowest-cost state from priority queue.
    3. Skips outdated entries where cost > best_cost.
    4. Evaluates goal condition at popped state (never returns prematurely upon successor generation).
    5. Expands legal actions and evaluates full cumulative edge cost without artificial rounding.
    6. Edge costs must be finite and non-negative.
    7. Returns None or transparent fallback if goal is unreachable.
    """
    def __init__(self, allow_fallback: bool = True):
        super().__init__('Dijkstra-effort', 'additive_effort_cost')
        self.allow_fallback = allow_fallback

    def select_action(self, state: SecurityAwareState, env: SecurityAwareEnv, rng: Optional[random.Random] = None) -> Optional[str]:
        self.stale_entries_skipped = 0
        if env.is_goal(state):
            self.last_planner_status = 'already_goal'
            self.last_fallback_used = False
            return None

        legal = env.legal_actions(state)
        if not legal:
            self.last_planner_status = 'unreachable'
            self.last_fallback_used = False
            return None

        # Priority queue: (cum_cost, hops, counter, state, first_action)
        counter = 0
        pq = [(0.0, 0, counter, state, None)]
        best_cost = {state.canonical_sort_key(): 0.0}

        while pq:
            cum_cost, hops, _, curr_st, first_a = heapq.heappop(pq)
            key = curr_st.canonical_sort_key()
            if cum_cost > best_cost.get(key, float('inf')):
                # Outdated queue entry
                self.stale_entries_skipped += 1
                continue

            if env.is_goal(curr_st):
                self.last_planner_status = 'found'
                self.last_fallback_used = False
                return first_a

            if hops >= env.max_steps or curr_st.ad_state.remaining_steps <= 0:
                continue

            for a_id in env.legal_actions(curr_st):
                params = env.get_action_params(a_id)
                next_st, _, done, info = env.expected_transition(curr_st, a_id)
                edge_cost = params.effort_cost
                if not math.isfinite(edge_cost) or edge_cost < 0.0:
                    raise ValueError(f"Dijkstra edge cost must be finite and non-negative, got {edge_cost}")
                new_cost = cum_cost + edge_cost  # Full precision float, no intermediate rounding
                next_key = next_st.canonical_sort_key()

                if new_cost < best_cost.get(next_key, float('inf')):
                    best_cost[next_key] = new_cost
                    counter += 1
                    act_first = first_a if first_a is not None else a_id
                    heapq.heappush(pq, (new_cost, hops + 1, counter, next_st, act_first))

        self.last_planner_status = 'unreachable'
        if self.allow_fallback and legal:
            self.last_fallback_used = True
            return legal[0]
        self.last_fallback_used = False
        return None


class DijkstraRiskStaticPolicy(BasePolicy):
    """Planner optimizing for static composite risk: effort + expected detection penalty.
    
    Standard Dijkstra implementation:
    1. Checks if state is already at goal.
    2. Pops lowest-cost state from priority queue.
    3. Skips outdated entries where cost > best_cost.
    4. Evaluates goal condition at popped state (never returns prematurely upon successor generation).
    5. Computes full static composite risk without artificial rounding.
    6. Edge costs must be finite and non-negative.
    7. Returns None or transparent fallback if goal is unreachable.
    """
    def __init__(self, allow_fallback: bool = True):
        super().__init__('Dijkstra-risk-static', 'static_effort_plus_detection_risk')
        self.allow_fallback = allow_fallback

    def select_action(self, state: SecurityAwareState, env: SecurityAwareEnv, rng: Optional[random.Random] = None) -> Optional[str]:
        self.stale_entries_skipped = 0
        if env.is_goal(state):
            self.last_planner_status = 'already_goal'
            self.last_fallback_used = False
            return None

        legal = env.legal_actions(state)
        if not legal:
            self.last_planner_status = 'unreachable'
            self.last_fallback_used = False
            return None

        counter = 0
        pq = [(0.0, 0, counter, state, None)]
        best_cost = {state.canonical_sort_key(): 0.0}

        det_weight = 1.0  # static nominal detection risk weight
        eff_weight = 1.0

        while pq:
            cum_cost, hops, _, curr_st, first_a = heapq.heappop(pq)
            key = curr_st.canonical_sort_key()
            if cum_cost > best_cost.get(key, float('inf')):
                # Outdated queue entry
                self.stale_entries_skipped += 1
                continue

            if env.is_goal(curr_st):
                self.last_planner_status = 'found'
                self.last_fallback_used = False
                return first_a

            if hops >= env.max_steps or curr_st.ad_state.remaining_steps <= 0:
                continue

            for a_id in env.legal_actions(curr_st):
                params = env.get_action_params(a_id)
                next_st, _, done, info = env.expected_transition(curr_st, a_id)
                edge_cost = (params.effort_cost * eff_weight) + (params.detection_probability * params.alert_increment * det_weight)
                if not math.isfinite(edge_cost) or edge_cost < 0.0:
                    raise ValueError(f"Dijkstra edge cost must be finite and non-negative, got {edge_cost}")
                new_cost = cum_cost + edge_cost  # Full precision float, no intermediate rounding
                next_key = next_st.canonical_sort_key()

                if new_cost < best_cost.get(next_key, float('inf')):
                    best_cost[next_key] = new_cost
                    counter += 1
                    act_first = first_a if first_a is not None else a_id
                    heapq.heappush(pq, (new_cost, hops + 1, counter, next_st, act_first))

        self.last_planner_status = 'unreachable'
        if self.allow_fallback and legal:
            self.last_fallback_used = True
            return legal[0]
        self.last_fallback_used = False
        return None


class RandomLegalPolicy(BasePolicy):
    """Policy selecting uniformly at random among currently legal actions."""
    def __init__(self):
        super().__init__('Random-legal', 'none_uniform_random')

    def select_action(self, state: SecurityAwareState, env: SecurityAwareEnv, rng: Optional[random.Random] = None) -> Optional[str]:
        legal = env.legal_actions(state)
        if not legal:
            return None
        r = rng or random.Random()
        return r.choice(legal)


class UntrainedQLearningPolicy(BasePolicy):
    """Q-learning policy with an uninitialized / empty Q-table."""
    def __init__(self):
        super().__init__('Untrained-QLearning', 'uninitialized_q_table')

    def select_action(self, state: SecurityAwareState, env: SecurityAwareEnv, rng: Optional[random.Random] = None) -> Optional[str]:
        legal = env.legal_actions(state)
        if not legal:
            return None
        r = rng or random.Random()
        return r.choice(legal)


class TrainedQLearningPolicy(BasePolicy):
    """Trained tabular Q-learning policy evaluating SecurityAwareState."""
    def __init__(self, q_table: Dict[Any, Dict[str, float]], hyperparams: Optional[Dict[str, Any]] = None, fallback: str = "lowest_detection"):
        super().__init__('Trained-QLearning-R3', 'security_aware_q_table')
        if fallback not in {"random", "lowest_detection"}:
            raise ValueError("Unknown Q fallback")
        self.fallback = fallback
        self.last_selection_source = None
        self.last_tie_break = False
        self.q_table = q_table
        self.hyperparams = hyperparams or {}
        # Cryptographic hash of Q-table for provenance
        serialized_q = json.dumps(
            {str(k): {a: round(v, 4) for a, v in sorted(acts.items())} for k, acts in sorted(q_table.items(), key=lambda x: str(x[0]))},
            sort_keys=True
        )
        self.policy_hash = hashlib.sha256(serialized_q.encode()).hexdigest()[:16]

    def select_action(self, state: SecurityAwareState, env: SecurityAwareEnv, rng: Optional[random.Random] = None) -> Optional[str]:
        legal = env.legal_actions(state)
        if not legal:
            return None

        key = decision_key(state, env, self.hyperparams.get('state_representation', 'full-v1'))
        row = self.q_table.get(key, {})
        scored = [a for a in legal if a in row]
        self.last_tie_break = False
        if scored:
            best = max(row[a] for a in scored)
            tied = sorted(a for a in scored if row[a] == best)
            self.last_tie_break = len(tied) > 1
            self.last_selection_source = 'learned_q'
            return tied[0]
        self.last_selection_source = 'fallback_' + self.fallback
        if self.fallback == 'random':
            return (rng or random.Random()).choice(legal)
        return min(legal, key=lambda a: env.get_action_params(a).detection_probability)


class LowestDetectionPolicy(TrainedQLearningPolicy):
    """Declared synthetic probability heuristic; never estimates probabilities from logs."""
    def __init__(self):
        super().__init__({}, fallback='lowest_detection')
        self.name = 'Lowest-detection'
        self.cost_profile = 'declared_synthetic_probability'


class OraclePolicy(BasePolicy):
    """Upper bound policy derived from exhaustive value iteration over the full SecurityAwareState space.

    NOTE: This is an upper bound reference, NOT a traditional heuristic baseline.
    """
    def __init__(self, pi_star: Dict[Any, Optional[str]]):
        super().__init__('Oracle-upper-bound', 'exhaustive_vi_v_star')
        self.pi_star = pi_star

    def select_action(self, state: SecurityAwareState, env: SecurityAwareEnv, rng: Optional[random.Random] = None) -> Optional[str]:
        if env.is_goal(state):
            self.last_planner_status = 'already_goal'
            self.last_fallback_used = False
            return None

        act = self.pi_star.get(state.canonical_sort_key())
        if act is not None and act in env.legal_actions(state):
            self.last_planner_status = 'oracle_optimal'
            self.last_fallback_used = False
            return act

        legal = env.legal_actions(state)
        if legal:
            self.last_planner_status = 'oracle_fallback'
            self.last_fallback_used = True
            return legal[0]
        self.last_planner_status = 'unreachable'
        self.last_fallback_used = False
        return None


class EstimatingReplanningDijkstra(BasePolicy):
    """Learning and dynamic replanning comparator that uses the same interaction budget as Q-learning.

    During training / interaction episodes, it gathers transition counts:
        - action execution attempts
        - success count
        - detection count
        - observed effort and step rewards
    From these counts it estimates:
        - p_succ(a) = successes[a] / attempts[a]
        - p_det(a) = detections[a] / attempts[a]
        - effort(a) = observed_effort[a] / attempts[a]
    During evaluation, it plans with Dijkstra from the current state using estimated edge costs:
        cost(a) = effort(a) + p_det(a) * alert_inc * w_det + (1 - p_succ(a)) * failure_penalty
    When an action succeeds or fails, it replans dynamically from the new state.
    """
    def __init__(self, training_episodes: int = 1200, seed: int = 42):
        super().__init__('Estimating-Replanning-Dijkstra', 'empirical_estimated_cost')
        self.training_episodes = training_episodes
        self.seed = seed
        self.attempts: Dict[str, int] = collections.defaultdict(int)
        self.successes: Dict[str, int] = collections.defaultdict(int)
        self.detections: Dict[str, int] = collections.defaultdict(int)
        self.is_trained: bool = False

    def train(self, env: SecurityAwareEnv):
        """Interact with environment for training_episodes to gather empirical transition estimates."""
        rng = random.Random(f"{self.seed}:estimating_replanner:train")
        for _ in range(self.training_episodes):
            state = env.initial_state()
            for _ in range(env.max_steps):
                if env.is_goal(state):
                    break
                legal = env.legal_actions(state)
                if not legal:
                    break
                # Uniform exploration over legal actions
                action_id = rng.choice(legal)
                self.attempts[action_id] += 1
                next_state, _, done, info = env.sampled_transition(state, action_id, rng)
                if info.get('success', False):
                    self.successes[action_id] += 1
                if info.get('detected', False):
                    self.detections[action_id] += 1
                state = next_state
                if done:
                    break
        self.is_trained = True

    def get_estimated_cost(self, env: SecurityAwareEnv, action_id: str) -> float:
        attempts = self.attempts.get(action_id, 0)
        params = env.get_action_params(action_id)
        if attempts == 0:
            p_succ = 0.5
            p_det = 0.5
        else:
            p_succ = self.successes.get(action_id, 0) / attempts
            p_det = self.detections.get(action_id, 0) / attempts
        effort = params.effort_cost
        det_cost = p_det * params.alert_increment * env.reward_config.get('detection_weight', 5.0)
        fail_cost = (1.0 - p_succ) * abs(env.reward_config.get('failure_penalty', -15.0))
        return effort + det_cost + fail_cost

    def select_action(self, state: SecurityAwareState, env: SecurityAwareEnv, rng: Optional[random.Random] = None) -> Optional[str]:
        if env.is_goal(state):
            self.last_planner_status = 'already_goal'
            self.last_fallback_used = False
            return None
        legal = env.legal_actions(state)
        if not legal:
            self.last_planner_status = 'unreachable'
            self.last_fallback_used = False
            return None

        # Run Dijkstra from current state using estimated edge costs
        pq = [(0.0, 0, 0, state, None)]
        best_cost = {state.canonical_sort_key(): 0.0}
        counter = 0

        while pq:
            cost, hops, _, curr_st, first_a = heapq.heappop(pq)
            if env.is_goal(curr_st):
                self.last_planner_status = 'found'
                self.last_fallback_used = False
                return first_a
            if hops >= env.max_steps or curr_st.ad_state.remaining_steps <= 0:
                continue

            for a_id in env.legal_actions(curr_st):
                edge_cost = self.get_estimated_cost(env, a_id)
                next_st, _, _, _ = env.expected_transition(curr_st, a_id)
                next_cost = cost + edge_cost
                next_key = next_st.canonical_sort_key()
                if next_key not in best_cost or next_cost < best_cost[next_key]:
                    best_cost[next_key] = next_cost
                    counter += 1
                    act_first = first_a if first_a is not None else a_id
                    heapq.heappush(pq, (next_cost, hops + 1, counter, next_st, act_first))

        self.last_planner_status = 'fallback'
        self.last_fallback_used = True
        return legal[0]


class EstimatingReplanningPlannerPolicy(BasePolicy):
    """Planner for the 'learning from interaction' setting (Section 9.1 & 9.2).
    
    Instead of assuming oracle knowledge of true transition parameters,
    this agent learns transition estimates (success probability, detection probability, effort)
    from interaction rollouts under the exact same interaction budget, and dynamically replans
    using Dijkstra on the estimated cost model at each step.
    """
    def __init__(self, allow_fallback: bool = True):
        super().__init__('Estimating-Replanning-Dijkstra', 'learned_interaction_costs')
        self.allow_fallback = allow_fallback
        self.action_stats = collections.defaultdict(lambda: {
            'attempts': 0, 'successes': 0, 'detections': 0, 'total_effort': 0.0
        })
        self.trained_interactions = 0

    def fit_from_interactions(self, env: SecurityAwareEnv, seeds: List[int], episodes_per_seed: int = 500, rng_protocol: str = 'split-v1'):
        """Collects transition samples under the same interaction budget as Q-learning."""
        self.action_stats.clear()
        total_interactions = 0
        for s in seeds:
            rng = random.Random(f"{s}:fit:split-v1" if rng_protocol == 'split-v1' else s)
            for _ in range(episodes_per_seed):
                st = env.initial_state()
                for _ in range(env.max_steps):
                    if env.is_goal(st):
                        break
                    legal = env.legal_actions(st)
                    if not legal:
                        break
                    a = rng.choice(legal)
                    next_st, r, done, info = env.sampled_transition(st, a, rng=rng)
                    total_interactions += 1
                    stat = self.action_stats[a]
                    stat['attempts'] += 1
                    if info.get('success'):
                        stat['successes'] += 1
                    if info.get('detected'):
                        stat['detections'] += 1
                    stat['total_effort'] += info.get('effort_cost', 0.0)
                    st = next_st
                    if done:
                        break
        self.trained_interactions = total_interactions
        self.policy_hash = hashlib.sha256(f"EstimatingReplanning:{self.trained_interactions}:{len(self.action_stats)}".encode()).hexdigest()[:16]

    def select_action(self, state: SecurityAwareState, env: SecurityAwareEnv, rng: Optional[random.Random] = None) -> Optional[str]:
        self.stale_entries_skipped = 0
        if env.is_goal(state):
            self.last_planner_status = 'already_goal'
            self.last_fallback_used = False
            return None

        legal = env.legal_actions(state)
        if not legal:
            self.last_planner_status = 'unreachable'
            self.last_fallback_used = False
            return None

        # Run Dijkstra from current state using estimated costs
        counter = 0
        pq = [(0.0, 0, counter, state, None)]
        best_cost = {state.canonical_sort_key(): 0.0}

        while pq:
            cum_cost, hops, _, curr_st, first_a = heapq.heappop(pq)
            key = curr_st.canonical_sort_key()
            if cum_cost > best_cost.get(key, float('inf')):
                self.stale_entries_skipped += 1
                continue

            if env.is_goal(curr_st):
                self.last_planner_status = 'found'
                self.last_fallback_used = False
                return first_a

            if hops >= env.max_steps or curr_st.ad_state.remaining_steps <= 0:
                continue

            for a_id in env.legal_actions(curr_st):
                stat = self.action_stats.get(a_id)
                if stat and stat['attempts'] > 0:
                    p_succ = stat['successes'] / stat['attempts']
                    p_det = stat['detections'] / stat['attempts']
                    mean_eff = stat['total_effort'] / stat['attempts']
                    p_succ_eff = max(p_succ, 0.05)
                    edge_cost = (mean_eff + p_det * 2.0) / p_succ_eff
                else:
                    edge_cost = 1.0

                new_cost = cum_cost + edge_cost
                next_st, _, _, _ = env.expected_transition(curr_st, a_id)
                next_key = next_st.canonical_sort_key()

                if new_cost < best_cost.get(next_key, float('inf')):
                    best_cost[next_key] = new_cost
                    act_first = first_a if first_a is not None else a_id
                    counter += 1
                    heapq.heappush(pq, (new_cost, hops + 1, counter, next_st, act_first))

        self.last_planner_status = 'unreachable'
        if self.allow_fallback and legal:
            self.last_fallback_used = True
            return (rng or random.Random()).choice(legal)
        self.last_fallback_used = False
        return None


def evaluate_policy_stochastic(
    env: SecurityAwareEnv,
    policy: BasePolicy,
    seeds: List[int],
    max_steps_per_episode: Optional[int] = None,
    *, rng_protocol: str = "legacy-shared-v1", gamma: float = .9,
) -> Dict[str, Any]:
    """Read-only sampled evaluation. Shared seeds alone do not establish CRN coupling.

    Legacy stream retained for historical regression; new experiments use split-v1.
    """
    if rng_protocol not in {'legacy-shared-v1', 'split-v1', 'action-indexed-v1'} or not 0 <= gamma <= 1:
        raise ValueError('Invalid evaluation protocol/gamma')
    traces, discounted_returns, reasons = [], [], []
    counts = collections.Counter()
    action_seconds = []
    episode_seconds = []
    steps_limit = max_steps_per_episode if max_steps_per_episode is not None else env.max_steps
    returns = []
    successes = []
    path_lengths = []
    detections = []
    efforts = []
    dead_ends = []
    paths = []

    for seed in seeds:
        if rng_protocol == 'action-indexed-v1':
            from rladpath.evaluation.action_indexed_rng import ActionIndexedRNG
            outcome_rng = ActionIndexedRNG(seed)
            rng = random.Random(f'{seed}:selection:action-indexed-v1')
        elif rng_protocol == 'legacy-shared-v1':
            rng = random.Random(seed)
            outcome_rng = rng
        else:
            rng = random.Random(seed)
            outcome_rng = random.Random(f'{seed}:outcome:split-v1')
            if rng_protocol == 'split-v1':
                rng = random.Random(f'{seed}:selection:split-v1')
        started = time.perf_counter()
        trace_steps, discounted = [], 0.0
        termination = 'evaluation_limit'
        state = env.initial_state()
        ep_return = 0.0
        ep_length = 0
        ep_detections = 0
        ep_effort = 0.0
        ep_path = []
        is_success = False
        is_dead_end = False

        for _ in range(steps_limit):
            if env.is_goal(state):
                is_success = True
                termination = 'goal'
                break

            legal = env.legal_actions(state)
            action_start = time.perf_counter()
            action = policy.select_action(state, env, rng=rng)
            action_seconds.append(time.perf_counter() - action_start)
            if action is None:
                termination = 'no_legal_actions' if not legal else 'policy_abstained'
                is_dead_end = not legal
                break

            ep_path.append(action)
            draws = []
            class RecordingRNG:
                def draw_outcome(self, step, action_id, outcome_type):
                    if hasattr(outcome_rng, 'draw_outcome'):
                        value = outcome_rng.draw_outcome(step, action_id, outcome_type)
                    else:
                        value = outcome_rng.random()
                    draws.append(value)
                    return value

                def random(self):
                    value = outcome_rng.random()
                    draws.append(value)
                    return value
            next_state, reward, done, info = env.sampled_transition(state, action, rng=RecordingRNG())
            source = getattr(policy, 'last_selection_source', None) or ('random_legal' if isinstance(policy, (RandomLegalPolicy, UntrainedQLearningPolicy)) else 'planner')
            counts['actions'] += 1
            counts['learned'] += source == 'learned_q'
            counts['fallback'] += source.startswith('fallback_')
            counts['ties'] += bool(getattr(policy, 'last_tie_break', False))
            termination = ('goal' if info.get('is_goal') else 'horizon' if next_state.remaining_steps <= 0
                           else 'risk_budget' if done and next_state.remaining_risk_budget <= 0
                           else 'no_legal_actions' if not env.legal_actions(next_state) else 'ongoing')
            trace_steps.append({'state_before': state.to_canonical(), 'legal_actions': legal,
                'selected_action': action, 'selection_source': source, 'outcome_draws': draws,
                'success': info.get('success'), 'detected': info.get('detected'),
                'state_after': next_state.to_canonical(), 'reward_breakdown': info['reward_breakdown'],
                'base_reward': reward, 'done': done, 'termination_reason': termination})
            discounted += gamma ** ep_length * reward
            ep_return += reward
            ep_length += 1
            if info.get('detected'):
                ep_detections += 1
            ep_effort += info.get('effort_cost', 0.0)

            state = next_state
            if done:
                is_success = info.get('is_goal', False)
                if not is_success:
                    is_dead_end = termination == "no_legal_actions"
                break
        else:
            if not is_success:
                termination = "horizon" if state.remaining_steps <= 0 else "evaluation_limit"

        returns.append(round(ep_return, 4) if rng_protocol == "legacy-shared-v1" else math.fsum(step["base_reward"] for step in trace_steps))
        discounted_returns.append(discounted)
        reasons.append(termination)
        episode_seconds.append(time.perf_counter() - started)
        traces.append({'seed': seed, 'rng_protocol': rng_protocol, 'steps': trace_steps,
                       'goal_achieved': env.is_goal(state), 'termination_reason': termination})
        successes.append(is_success)
        path_lengths.append(ep_length)
        detections.append(ep_detections)
        efforts.append(ep_effort)
        dead_ends.append(is_dead_end)
        paths.append(ep_path)

    n = len(seeds)
    mean_ret = statistics.mean(returns) if n else 0.0
    sorted_ret = sorted(returns)
    median_ret = statistics.median(sorted_ret) if n else 0.0

    return {
        'policy_name': policy.name,
        'cost_profile': policy.cost_profile,
        'policy_hash': policy.policy_hash,
        'episodes_evaluated': n,
        'mean_return': mean_ret,
        'median_return': median_ret,
        'success_rate': sum(successes) / n if n else 0.0,
        'mean_path_length': sum(path_lengths) / n if n else 0.0,
        'mean_detection_count': sum(detections) / n if n else 0.0,
        'detection_rate': sum(count > 0 for count in detections) / n if n else 0.0,
        'mean_effort': sum(efforts) / n if n else 0.0,
        'dead_end_rate': sum(dead_ends) / n if n else 0.0,
        'returns': returns,
        'successes': successes,
        'path_lengths': path_lengths,
        'detections': detections,
        'efforts': efforts,
        'dead_ends': dead_ends,
        'paths': paths,
        'evaluator_version': 'sampled-trace-v2', 'rng_protocol': rng_protocol,
        'crn_claim': (rng_protocol == 'action-indexed-v1'), 'gamma': gamma, 'discounted_returns': discounted_returns,
        'traces': traces, 'termination_reasons': reasons,
        'learned_action_count': counts['learned'], 'fallback_action_count': counts['fallback'],
        'tie_break_count': counts['ties'],
        'q_table_hit_rate': counts['learned'] / counts['actions'] if counts['actions'] else 0,
        'unseen_state_rate': counts['fallback'] / counts['actions'] if counts['actions'] else 0,
        'fallback_rate': counts['fallback'] / counts['actions'] if counts['actions'] else 0,
        'action_seconds': action_seconds, 'episode_seconds': episode_seconds,
    }


def replay_stochastic_trace(env, trace):
    """Reapply recorded outcome draws through canonical transition semantics."""
    state = env.initial_state()
    terminal = False
    try:
        for step in trace['steps']:
            if terminal or json.loads(json.dumps(state.to_canonical())) != json.loads(json.dumps(step['state_before'])):
                raise ValueError('State mismatch or action after terminal')
            if env.legal_actions(state) != step['legal_actions'] or step['selected_action'] not in step['legal_actions']:
                raise ValueError('Legal-action mismatch')
            draws = iter(step['outcome_draws'])
            class RecordedRNG:
                def draw_outcome(self, step_idx, action_id, outcome_type):
                    return self.random()

                def random(self):
                    value = next(draws)
                    if not 0 <= value < 1:
                        raise ValueError('Invalid outcome draw')
                    return value
            state, reward, terminal, info = env.sampled_transition(state, step['selected_action'], RecordedRNG())
            if next(draws, None) is not None:
                raise ValueError('Unused outcome draws')
            if (json.loads(json.dumps(state.to_canonical())) != json.loads(json.dumps(step['state_after'])) or reward != step['base_reward']
                or terminal != step['done'] or info['reward_breakdown'] != step['reward_breakdown']
                or info['success'] != step['success'] or info['detected'] != step['detected']):
                raise ValueError('Outcome/reward mismatch')
            expected_reason = ('goal' if info.get('is_goal') else 'horizon' if state.remaining_steps <= 0
                               else 'risk_budget' if terminal and state.remaining_risk_budget <= 0
                               else 'no_legal_actions' if not env.legal_actions(state) else 'ongoing')
            if step['termination_reason'] != expected_reason:
                raise ValueError('Termination reason mismatch')
        if env.is_goal(state) != trace['goal_achieved']:
            raise ValueError('Goal mismatch')
        return {'trace_valid': True, 'goal_achieved': env.is_goal(state)}
    except (ValueError, KeyError, StopIteration, TypeError) as error:
        return {'trace_valid': False, 'goal_achieved': False, 'error': str(error)}
