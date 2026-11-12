"""Upload-demo analysis contract goal-a-v4-demo-h8-four-methods-v2.

Fixed horizon H = 8 and FULL_PROFILE for every method of a demo task, as announced by the task survey. d* is reported as
the length of the shortest witness only; it never sets the horizon.

Exactly four methods, all on the same facts, action mask, manifest, H = 8 and the environment's own C5 reward:
- q          tabular Q-learning: grounded_v4_q_policy.train with the hyper-parameters of the training contract of
             Q_POLICY_CONTRACT (C5), resolved from the frozen C5 config (grounded_v4_q_policy.resolve_hyperparameters),
             evaluated through the canonical policy of Q_POLICY_CONTRACT. The reward is the C5 Frozen environment reward for every method;
- dijkstra   fixed fewest-hop plan (`goal_a_v3.baselines.shortest_path`, unchanged), stops at the first failure;
- greedy     MyopicGreedyV1: one-step expected immediate reward, no future value;
- dp         exact optimum (`goal_a_v3.exact.solve`, unchanged).

The steps are the same calls, in the same order and with the same arguments, as the locked research analysis
(`env.goal_a_v4.analysis._analyze_task`) — that function is not called here only because it also builds and evaluates
the historical topology baseline, which is not part of this contract. Q/Dijkstra/DP numbers are therefore identical to
the previous contract (tested against `analyze_research`).

Previous contract goal-a-v4-demo-fixed-h8-myopic-v1 also reported a fifth, historical method; results of that contract
stay readable through the API (labelled historical) but are never produced again.

This module lives outside `env.goal_a_v4`, so the research model source digest is unchanged. Demo results are never
written to research evidence and are not part of the 615 registered runs.
"""
import hashlib

from rladpath.env.goal_a_v3 import choke, exact
from rladpath.env.goal_a_v3.adapter import v3_edge_key
from rladpath.env.goal_a_v3.baselines import shortest_path
from rladpath.env.goal_a_v3.reachability import bounded_shortest_distance
from rladpath.env.goal_a_v4.analysis import model_source_digest
from rladpath.env.goal_a_v4.mdp import build_research_task, make_env, remove_edges
from rladpath.env.goal_a_v4.model import MODEL_VERSION
from rladpath.env.goal_a_v4.task_profiles import FULL_PROFILE
from rladpath.training.grounded_telemetry_v2 import q_sha256

from . import grounded_v4_q_policy as qp

DEMO_CONTRACT_VERSION = 'goal-a-v4-demo-h8-four-methods-v2'
# Earlier fixed-H8 contract (H = 8, Myopic Greedy = 'greedy'); its stored results are read, never produced.
PREVIOUS_FIXED_H8_CONTRACT = 'goal-a-v4-demo-fixed-h8-myopic-v1'
FIXED_H8_CONTRACTS = (DEMO_CONTRACT_VERSION, PREVIOUS_FIXED_H8_CONTRACT)
DEMO_HORIZON = 8
GREEDY_VERSION = 'myopic-greedy-v1'
edge_identity = v3_edge_key
# Method-set contract of every new Demo job: the single source of the method list for analysis, API, cache and exports.
METHOD_SET_CONTRACT = 'goal-a-v4-demo-four-method-v1'
METHOD_KEYS = ('q', 'dijkstra', 'greedy', 'dp')
# Canonical Q policy of new Demo jobs (grounded_v4_q_policy.CONTRACTS / training_contract): T2 Staged, production contract
# goal-a-v4-demo-q-policy-t2-staged-v1 (200,000 episodes: 0.5/sqrt(n) for episodes 1-50,000, then 0.1/sqrt(n); C5 Frozen
# reward), released by the engineering decision rl_goal_a_v4_t2_engineering_release_v1 (post-hoc, with a published limitation;
# development-frozen, no fresh confirmatory holdout). C5, K1, K4 and the experimental T2 stay readable contracts; historical
# jobs keep their own policy. The 615 registered runs are C5 and unchanged.
Q_POLICY_CONTRACT = qp.T2_PRODUCTION_CONTRACT
# 50,000 is the end of C5 / K1 / K4 training and the T2 phase boundary (a T2 job records its C5-phase table there)
Q_CHECKPOINTS = (1000, 5000, 10000, 25000, 50000)


def demo_episodes(contract=None):
    """Episode budget of a Demo job: the training contract's own (C5 / K1 / K4 50,000; T2 200,000), never the C5 config's."""
    return qp.training_contract(Q_POLICY_CONTRACT if contract is None else contract)['episodes']


class MyopicGreedyV1:
    """Greedy in the one-step sense.

    At each state: among the real legal actions (STOP is not an attack edge), pick the action with the largest
    immediate expected reward  sum over outcomes of P(outcome | state, action) * reward(outcome), both taken from the
    environment's own outcome_distribution / outcome API. No future value, no shortest path, no reachability, no
    topology distance, no Q table, no DP. Ties: smallest stable edge identity. After a failure the failed action is no
    longer a real legal action, so the same rule re-chooses among the rest. With no real action left it returns None and
    the exact evaluator applies its own STOP rule.
    """
    version = GREEDY_VERSION

    def __init__(self, env):
        self.env = env
        self._identity = {}

    def identity(self, action):
        if action not in self._identity:
            self._identity[action] = edge_identity(action, self.env.actions_dict[action])
        return self._identity[action]

    def immediate_value(self, state, action):
        total = 0.0
        for probability, kind in self.env.outcome_distribution(state, action):
            if probability:
                _, reward, _, _ = self.env.outcome(state, action, kind)
                total += probability * reward
        return total

    def __call__(self, state):
        actions = self.env.real_legal_actions(state)
        if not actions:
            return None
        return min(actions, key=lambda action: (-self.immediate_value(state, action), self.identity(action)))


def _plain(result):
    return {k: v for k, v in result.items() if k not in ('choose', 'stats')}


def _contract():
    return {'demo_contract_version': DEMO_CONTRACT_VERSION, 'greedy_version': GREEDY_VERSION,
            'method_set_contract': METHOD_SET_CONTRACT, 'methods': list(METHOD_KEYS), 'q_policy_contract': Q_POLICY_CONTRACT,
            'reward_contract': qp.REWARD_CONTRACT, 'mode': 'demo', 'part_of_registered_615': False}


def _research_fields(task, dataset_sha256):
    """Identity fields `analyze_research` adds to its result (same values, same sources)."""
    return {'dataset_sha256': dataset_sha256, 'profile': FULL_PROFILE, 'profile_sha256': task.get('profile_sha256'),
            'model_sha256': model_source_digest(), 'horizon_sha256': hashlib.sha256(b'fixed-horizon:8').hexdigest(),
            'value_equivalence_claimed': False}


def _policies(env, task, dp, q_seed, hp, episodes, progress, training_progress=None):
    """DP, Dijkstra, Myopic Greedy and Q-learning on one environment, built exactly as the research analysis builds
    DP / Dijkstra / Q (same calls, same order: DP, Dijkstra plan, then training)."""
    horizon = task['horizon']
    path = shortest_path(env)
    if path is None:
        raise RuntimeError('bounded witness exists but Dijkstra has no path')

    def dijkstra(state):
        if state.failed_actions:
            return None
        index = horizon - state.ad_state.remaining_steps
        return path[index] if index < len(path) else None
    myopic = MyopicGreedyV1(env)
    progress('training')
    contract = qp.CONTRACTS[Q_POLICY_CONTRACT]
    hp = qp.resolve_hyperparameters(Q_POLICY_CONTRACT, hp)   # fails closed unless the input is the frozen C5 config
    table, telemetry = qp.train(env, q_seed, hp, episodes, filter_mode=contract['trainingFilter'],
                                checkpoints=sorted({c for c in Q_CHECKPOINTS if c <= episodes} | {episodes}),
                                episode_progress=training_progress)
    # one canonical Q policy for evaluation, remediation occupancy, verification occupancy and diagnostics
    q_policy = qp.make_policy(env, table, Q_POLICY_CONTRACT, trials=telemetry['actionTrials'])
    return path, table, telemetry, hp, {'dp': dp['choose'], 'dijkstra': dijkstra, 'greedy': myopic, 'q': q_policy}


def _termination_counts(ends):
    """The C5 trainer's end-reason keys (goal / terminal_failure / dead_end / horizon) from the finer Demo classification."""
    return {'goal': ends['goal'], 'terminal_failure': ends['detected'] + ends['failure_other'] + ends['stop'],
            'dead_end': ends['dead_end'], 'horizon': ends['horizon']}


def analyze_demo(facts, entry, target, *, dataset_sha256, manifest_seed, q_seed, hp, episodes, choke_budget=3,
                 progress=lambda stage: None, loaded=None, verify_chokes=True, training_progress=None):
    """training_progress(n), if given, is called as Q-learning episode n starts (progress display only)."""
    progress('topology')
    task = build_research_task(facts, entry, target, dataset_sha256=dataset_sha256, profile=FULL_PROFILE,
                               manifest_seed=manifest_seed)
    if task['status'] != 'valid':
        return {'status': task['status'], 'model_version': MODEL_VERSION, 'task': task,
                **_research_fields(task, dataset_sha256), 'slice_claim': 'REGISTERED_EXPERIMENT_SLICE',
                **_contract(), 'horizon': DEMO_HORIZON}
    if task['horizon'] != DEMO_HORIZON:
        raise RuntimeError('demo contract requires H=8')
    env = make_env(facts, entry, target, task)
    horizon = task['horizon']
    progress('exact_dp')
    dp = exact.solve(env)
    path, table, telemetry, q_hp, policies = _policies(env, task, dp, q_seed, hp, episodes, progress, training_progress)
    progress('evaluation')
    metrics = {name: _plain(exact.evaluate(env, policy)) for name, policy in policies.items()}
    if metrics['q']['return'] > dp['value'] + 1e-9:
        raise RuntimeError('Q policy exceeds exact DP')
    if metrics['greedy']['return'] > dp['value'] + 1e-9:
        raise RuntimeError('MyopicGreedyV1 exceeds exact DP')
    dp_occ = choke.exact_policy_occupancy(env, dp['choose'])['edge_attempt_occupancy']
    progress('remediation')
    remediation = {}
    for name, policy in policies.items():
        occupancy = choke.exact_policy_occupancy(env, policy)['edge_attempt_occupancy']
        selected, padding = choke.rank_edges(env, occupancy, choke_budget)
        after = remove_edges(env, selected)
        post = _plain(exact.solve(after))
        distance, _ = bounded_shortest_distance(after.base_env, horizon)
        remediation[name] = {'removed': list(selected), 'padding': padding, 'delta_V': dp['value'] - post['value'],
                             'delta_P_goal': metrics['dp']['p_goal'] - post['p_goal'],
                             'delta_P_detected': post['p_detected'] - metrics['dp']['p_detected'],
                             'bounded_reachable': distance is not None,
                             'alternative_edge_coverage': choke.alternative_edge_coverage(env, dp_occ, selected)}
    result = {'status': 'complete', 'model_version': MODEL_VERSION, 'd_star': task['d_star'], 'horizon': horizon,
              'witness': task['witness'], 'full_witness_replay': True, 'slice_certificate': task['slice_certificate'],
              'actions': {a: dict(v) for a, v in env.actions_dict.items()}, 'dijkstra_path': path,
              'manifest_sha256': task['manifest']['sha256'], 'q_sha256': q_sha256(table), 'metrics': metrics,
              'remediation': remediation, 'q_seed': q_seed, 'manifest_seed': manifest_seed, 'episodes': episodes,
              'termination_counts': _termination_counts(telemetry['episodeEnds']), 'a3_used': False,
              **_research_fields(task, dataset_sha256)}
    fresh = qp.make_policy(env, table, Q_POLICY_CONTRACT, trials=telemetry['actionTrials'])
    if _plain(exact.evaluate(env, fresh)) != metrics['q']:
        raise RuntimeError('canonical Q policy is not deterministic')
    result['q_policy_contract'] = Q_POLICY_CONTRACT
    result['q_training'] = {**qp.training_contract(Q_POLICY_CONTRACT), 'hyperParameters': dict(q_hp), 'episodes': episodes}
    try:  # measurement only, after training and evaluation: a failure here must never lose the job or change its result
        result['q_diagnostics'] = qp.diagnostics(env, table, telemetry, fresh, contract=Q_POLICY_CONTRACT, dp_value=dp['value'])
    except Exception as error:  # noqa: BLE001 - the error type is reported, never a traceback or a path
        result['q_diagnostics'] = {'schema': qp.DIAGNOSTICS_SCHEMA, 'status': 'unavailable', 'errorType': type(error).__name__}
    if verify_chokes:
        progress('choke_verification')
        result['choke_verification'] = _verify_chokes(facts, entry, target, task, env, dp, policies, result,
                                                      dataset_sha256=dataset_sha256, loaded=loaded, budget=choke_budget)
        result['verification_contract'] = result['choke_verification']['verificationContract']
    result.update(_contract(), horizon=DEMO_HORIZON, profile=FULL_PROFILE,
                  slice_claim='UPLOAD_DEMO_SLICE_H8', value_equivalence_claimed=False,
                  method_environment={'horizon': DEMO_HORIZON, 'manifest_sha256': task['manifest']['sha256'],
                                      'profile': FULL_PROFILE, 'reward': 'C5 frozen (environment reward, not re-implemented)'})
    return result


def _verify_chokes(facts, entry, target, task, env, dp, policies, result, *, dataset_sha256, loaded, budget):
    """Contract goal-a-v4-verified-choke-v1 on the same task build. Occupancy (the four methods) only describes the
    policies; every classification comes from an independent exact counterfactual on the original environment."""
    from . import goal_a_v4_verified_choke as vc
    occupancy = vc.policy_occupancy(env, {m: policies[m] for m in ('dp', 'dijkstra', 'greedy', 'q')})
    sets = {m: list(result['remediation'][m]['removed']) for m in METHOD_KEYS if m in result['remediation']}
    recomputed = vc.top_k_sets(env, occupancy, budget)
    if any(recomputed[m] != sets[m] for m in sets):
        raise RuntimeError('recomputed occupancy ranking differs from the analysed remediation proposal')
    ctx = vc.VerificationContext(facts, entry, target, task, env, profile=FULL_PROFILE, dataset_sha256=dataset_sha256,
                                 model_digest=result.get('model_sha256'), loaded=loaded, budget_seconds=900,
                                 per_check_seconds=300)
    payload = vc.verify_task(ctx, occupancy=occupancy, remediation_sets=sets)
    if abs(payload['baseline']['value'] - result['metrics']['dp']['return']) > 1e-9:
        raise RuntimeError('verification baseline differs from the analysed DP value')
    return payload
