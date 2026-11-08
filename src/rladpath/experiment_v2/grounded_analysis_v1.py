"""grounded_analysis_v1: grounded-v2 analysis of ONE task on a dataset the user brings (app path, rl_final_integration_v1).

This is NOT the thesis holdout and never feeds it. The thesis numbers are the frozen evidence served read-only by
GET /api/research/rl-final-results. Nothing here tunes, changes the reward / transition / C5, or touches the V2.2 pipeline.

Pipeline for (graph, actions, entry, target, goal_mode):
  dependency slice -> per-dataset manifest (pf, pd ~ U(0, 0.2) seeded from the dataset hash) -> d* by fewest hops, H = d* + 1
  -> Q-learning C5 (frozen hyper-parameters, 50,000 episodes; Q-table cache keyed by dataset + config + task + seed)
  -> traditional fewest-hop Dijkstra (cost 1, static-abort) -> traditional topology-only Greedy
  -> exact evaluation of the three policies -> choke top-3 per method (exact occupancy; counterfactual removal on a CLONE,
     measured by the exact DP solver used only as the evaluator) -> result dict.

`methods` holds exactly q_learning, dijkstra, greedy. The probability-weighted Dijkstra is computed only when
research_supplementary=True and is returned under metadata.researchSupplementary, never in `methods`.
"""
from __future__ import annotations

import hashlib
import json
import os
import pickle
import statistics as st
import sys
import time
import tracemalloc
from pathlib import Path

import yaml

from rladpath.experiment_v2 import grounded_release_lock as release_lock
from rladpath.paths import CODE_ROOT

ANALYSIS_VERSION = 'grounded-analysis-v1'
K = 3
TOL = 1e-9
MAX_DEPTH = 8                     # fewest-hop search bound used to find d*; tasks deeper than this are refused
DP_MAX_STATES = 2_000_000
DP_SECONDS = 300.0
EVAL_SECONDS = 300.0
FINAL_PLAN = 'outputs/reward_reference_v2_grounded/final_evaluation_v1/plan.yaml'
C5_FREEZE = 'configs/grounded_v2_c5_freeze.yaml'
REWARD_PROFILE = 'configs/reward_profile_rigaki_goel_v1.yaml'
HOLDOUT_SEEDS = frozenset({101, 102, 103, 104, 105})
LABELS = {'q_learning': 'Q-learning — học từ trải nghiệm', 'dijkstra': 'Dijkstra — đường ít bước nhất',
          'greedy': 'Greedy — bước gần mục tiêu nhất'}
DESCRIPTIONS = {
    'q_learning': 'Goal-aware filtered Q-learning, cấu hình C5 đã freeze (50.000 episode, không tuning). Học từ outcome mô phỏng; '
                  'không đọc ps/pf/pd trực tiếp.',
    'dijkstra': 'Dijkstra truyền thống: mỗi edge cost = 1, lập đường một lần, dừng khi một bước thất bại (static-abort). '
                'Không đọc ps/pf/pd.',
    'greedy': 'Greedy truyền thống: chọn action hợp lệ có successor gần goal nhất theo số hop; chọn lại sau failure. '
              'Không đọc xác suất, reward, Q hay DP.'}
VARIANTS = {'q_learning': 'goal_aware_filtered_q_c5', 'dijkstra': 'static_fewest_hop_abort', 'greedy': 'topology_only_hop_greedy'}
READS = {'q_learning': ['topology (qua filter khả năng tới goal)', 'goal', 'action hợp lệ', 'mẫu reward/outcome khi train'],
         'dijkstra': ['topology', 'start', 'goal'], 'greedy': ['topology', 'goal', 'action hợp lệ']}


class AnalysisError(Exception):
    def __init__(self, code, message, status=422, details=None):
        super().__init__(message)
        self.code, self.message, self.status, self.details = code, message, status, details or {}


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(',', ':'), default=str).encode('utf-8')


def enforce_release_lock(root=CODE_ROOT):
    """Fail closed unless the frozen files are byte-identical to grounded_release_lock. Reads only; never rewrites a hash."""
    try:
        release_lock.verify_config(root)
    except release_lock.ReleaseIntegrityError as error:
        raise AnalysisError(error.code, error.message, error.status, {'mismatches': error.mismatches}) from error


def frozen_config(root=CODE_ROOT):
    """C5 hyper-parameters from the locked final plan (fail closed): hashes against the allowlist, then plan against freeze."""
    root = Path(root)
    enforce_release_lock(root)
    plan = yaml.safe_load((root / FINAL_PLAN).read_text(encoding='utf-8'))
    freeze = yaml.safe_load((root / C5_FREEZE).read_text(encoding='utf-8'))
    hp, episodes = dict(plan['hyper_parameters_c5']), int(plan['episodes'])
    fh = freeze['hyper_parameters']
    for name in ('alpha', 'alpha_schedule', 'gamma', 'epsilon_start', 'epsilon_min', 'epsilon_decay', 'exploration',
                 'reverse_episode_replay', 'reverse_replay_passes'):
        if fh[name] != hp[name]:
            raise AnalysisError('frozen_config_violated', f'C5 freeze và plan cuối lệch nhau ở {name}', 409)
    if freeze.get('status') != 'FROZEN' or int(freeze['episodes']) != episodes:
        raise AnalysisError('frozen_config_violated', 'C5 không còn ở trạng thái FROZEN / số episode lệch', 409)
    files = {p: sha256_bytes((root / p).read_bytes()) for p in (FINAL_PLAN, C5_FREEZE, REWARD_PROFILE)}
    body = {'version': ANALYSIS_VERSION, 'profile': 'reward_profile_rigaki_goel_v1', 'hp': hp, 'episodes': episodes,
            'files': files, 'filtered': True, 'counter_mode': 'c5_shared', 'k': K}
    return {'hp': hp, 'episodes': episodes, 'files': files, 'config_sha256': sha256_bytes(canonical(body))}


def derive_seed(*parts):
    """Deterministic 31-bit seed; never one of the thesis holdout seeds 101-105."""
    value = int(sha256_bytes('|'.join(str(p) for p in parts).encode('utf-8'))[:8], 16) % (2 ** 31 - 1)
    return value + 1000 if value in HOLDOUT_SEEDS else value


# Every source that can change a learned Q-table. Editing one gives a new cache key, so an old table is never reused for it.
Q_SOURCE_FILES = ('src/rladpath/env/goal_domain_admin_v1.py', 'src/rladpath/env/grounded_transition_v2.py', 'src/rladpath/env/reward_grounded_v2.py', 'src/rladpath/env/reward_reference_fast_eval.py',
                  'src/rladpath/env/reward_reference_exact.py', 'src/rladpath/env/attack_path_env.py', 'src/rladpath/domain/state.py', 'src/rladpath/domain/capabilities.py',
                  'src/rladpath/actions/action_model.py', 'src/rladpath/graph/capability_graph.py', 'src/rladpath/training/grounded_q_trainer_v2.py', 'src/rladpath/training/q_trainer_counted.py', 'src/rladpath/training/state_keys.py')


def q_source_fingerprint(root=CODE_ROOT):
    return sha256_bytes(canonical({rel: sha256_bytes((Path(root) / rel).read_bytes().replace(b'\r\n', b'\n')) for rel in Q_SOURCE_FILES}))


def cache_key(dataset_sha256, config_sha256, task, seed, manifest_sha256, source_fingerprint=None):
    from rladpath.experiment_v2 import grounded_q_cache_v1 as cache
    return sha256_bytes(canonical({'dataset': dataset_sha256, 'config': config_sha256, 'task': task, 'seed': seed, 'manifest': manifest_sha256, 'version': ANALYSIS_VERSION,
                                   'cache_schema': cache.SCHEMA, 'source': source_fingerprint or q_source_fingerprint()}))


# ---- graph / env --------------------------------------------------------------------------------------------------------------
def load_graph(config_path, root):
    from rladpath.actions.action_model import build_action_candidates
    from rladpath.data.dataset_config import load_dataset_config
    from rladpath.data.loader import load_dataset
    from rladpath.graph.capability_graph import build_multigraph
    config = load_dataset_config(config_path, Path(root))
    if config['action_model_version'] != 'a3-capabilities-v2':
        raise AnalysisError('wrong_action_model', 'grounded-v2 cần action model a3-capabilities-v2.')
    data = load_dataset(config['dataset_dir'], config['manifest'])
    graph = build_multigraph(data, action_model_version=config['action_model_version'])
    return config, graph, build_action_candidates(graph)


def build_env(graph, actions, entry, target, goal_mode, manifest_seed):
    """(env, manifest, sliced, d_star). d* = fewest-hop distance (cost 1) within MAX_DEPTH; H = d* + 1."""
    from rladpath.env import goal_domain_admin_v1 as goal_a
    from rladpath.env import grounded_transition_v2 as gt2
    from rladpath.evaluation import choke_point_ground_truth as gt
    from rladpath.experiment_v2 import traditional_baselines_v1 as tb
    if entry not in graph or target not in graph or entry == target:
        raise AnalysisError('bad_endpoints', 'Start và goal phải là hai đối tượng khác nhau trong graph.')
    if goal_mode == goal_a.GOAL_MODE and goal_a.check_target(graph, target):
        raise AnalysisError('invalid_goal', f'{goal_a.GOAL_MODE} chỉ áp dụng cho nhóm Domain Admins (Group có SID kết thúc bằng -512): {goal_a.check_target(graph, target)}.')
    try:
        # Goal A uses the OBJECT_CONTROL slice: the reverse slice is the same, and the KERBEROAST actions it drops cannot matter
        # because no action reads tickets (proposal_alignment_final_v1/goal_audit.json).
        sliced = gt.dependency_slice(graph, actions, target, 'OBJECT_CONTROL' if goal_mode == goal_a.GOAL_MODE else goal_mode)
        goal_a.make_env(graph, {}, entry, target, MAX_DEPTH, gt2.build_manifest({}, manifest_seed), goal_mode)
    except ValueError as error:   # the environment refuses a goal mode the target type cannot satisfy
        raise AnalysisError('invalid_goal', f'Goal mode {goal_mode} không áp dụng được cho loại đối tượng của goal đã chọn.') from error
    if not sliced:
        raise AnalysisError('no_path', 'Không có action nào liên quan tới goal trong graph này.')
    manifest = gt2.build_manifest(sliced, manifest_seed, scope={'app': ANALYSIS_VERSION})
    probe = goal_a.make_env(graph, sliced, entry, target, MAX_DEPTH, manifest, goal_mode)
    path = tb.fewest_hop_path(probe)
    if path is None:
        raise AnalysisError('no_path', f'Không có đường từ start tới goal trong {MAX_DEPTH} bước.')
    if not path:
        raise AnalysisError('already_goal', 'Start đã thỏa goal.')
    d_star = len(path)
    env = goal_a.make_env(graph, sliced, entry, target, d_star + 1, manifest, goal_mode)
    return env, manifest, sliced, d_star


# ---- measurement --------------------------------------------------------------------------------------------------------------
def _timed(choose, sink):
    def wrapped(state):
        t = time.perf_counter()
        a = choose(state)
        sink.append(time.perf_counter() - t)
        return a
    return wrapped


def _metrics(res):
    return {'expected_return': res['return'], 'p_goal': res['p_goal'], 'p_detected': res['p_detected'],
            'expected_actions': res['expected_actions'], 'identity_error': res['identity_error']}


def success_route(env, choose, graph):
    """The steps a policy takes when every attempted action succeeds (display only)."""
    from rladpath.env.reward_reference_exact import successor_ad
    from rladpath.env.grounded_transition_v2 import GroundedState
    state, steps = env.initial_state(), []
    for _ in range(env.max_steps):
        if env.is_goal(state):
            break
        a = choose(state)
        if a is None:
            break
        steps.append(action_view(env, a, graph))
        state = GroundedState(successor_ad(env.base_env, state.ad_state, a), state.failed_actions)
    return {'steps': steps, 'reaches_goal': env.is_goal(state)}


def action_view(env, a, graph):
    act = env.actions_dict[a]
    name = lambda n: graph.nodes[n].get('name', n) if n in graph else n  # noqa: E731
    p = env.get_action_params(a)
    return {'actionId': a, 'type': act.get('type'), 'source': act.get('source'), 'target': act.get('target'),
            'sourceName': name(act.get('source')), 'targetName': name(act.get('target')), 'edgeKey': p.edge_key}


def q_chooser(env, q):
    from rladpath.experiment_v2.pilot_v22 import q_chooser as qc
    return qc(env, q)


def measure_q(env, q):
    from rladpath.env import grounded_eval_contract_v1 as ev
    from rladpath.experiment_v2 import grounded_q_cache_v1 as cache
    data = cache.encode(q, '0' * 64)
    t = time.perf_counter()
    qc = q_chooser(env, q)
    qc(env.initial_state())
    cold = time.perf_counter() - t
    warm = []
    res = ev.evaluate(env, _timed(q_chooser(env, q), warm), deadline=time.perf_counter() + EVAL_SECONDS,
                      expected_manifest_sha256=env.manifest_sha256)
    tracemalloc.start()
    q_chooser(env, q)(env.initial_state())
    ram = tracemalloc.get_traced_memory()[1]   # first-decision allocations of the loaded table; the table itself is reported as q_cache_bytes
    tracemalloc.stop()
    return {**_metrics(res), 'cold_latency_s': cold, 'warm_latency_s': st.mean(warm) if warm else 0.0,
            'serving_ram_bytes': ram, 'q_states': len(q), 'q_cache_bytes': len(data)}


def train_or_load(env, cfg, key, seed, cache_dir, provenance, progress, root=CODE_ROOT):
    """(q, info). A corrupt cache is reported in info and replaced by a fresh training (never silently trusted).
    The frozen files are checked again here: right before the cache is read, and right before a long training starts."""
    from rladpath.experiment_v2 import grounded_q_cache_v1 as cache
    from rladpath.training import grounded_q_trainer_v2 as gq
    info = {'key': key, 'status': 'miss', 'corrupt_reason': None}
    progress('Kiểm tra cache Q-table', 0.15, 'cache_load')
    enforce_release_lock(root)
    try:
        hit = cache.load(cache_dir, key, expected_provenance=provenance)
    except cache.CacheCorrupt as error:
        hit, info['status'], info['corrupt_reason'] = None, 'corrupt', error.reason
    if hit is not None:
        q, meta = hit
        info.update(status='hit', created=meta.get('created'), states=meta.get('states'), training_seconds=meta['provenance'].get('training_seconds'))
        return q, info
    enforce_release_lock(root)
    progress('Đang train Q-learning C5 (50.000 episode)', 0.2, 'training_q')
    t = time.perf_counter()
    q, tel = gq.train(env, seed, cfg['hp'], cfg['episodes'], filtered=True, expected_manifest_sha256=env.manifest_sha256)
    secs = time.perf_counter() - t
    meta = cache.save(cache_dir, key, q, {**provenance, 'training_seconds': secs, 'episodes': cfg['episodes'],
                                          'sampled_outcomes': tel.get('sampled_outcomes')})
    info.update(training_seconds=secs, states=len(q), created=meta['created'], status='corrupt_retrained' if info['status'] == 'corrupt' else 'miss')
    return q, info


def remediation(env, graph, actions, manifest, sets, deadline):
    """Exact DP (evaluator only) before / after removing each method's top-3 on a clone of the task graph."""
    from rladpath.env import grounded_eval_contract_v1 as ev
    from rladpath.env import goal_domain_admin_v1 as goal_a
    from rladpath.experiment_v2 import choke_ranking_v1 as cr
    sha = manifest['sha256']

    def measure(e):
        dp = ev.solve(e, deadline=deadline, max_states=DP_MAX_STATES, expected_manifest_sha256=sha)
        res = ev.evaluate(e, dp['choose'], deadline=deadline, expected_manifest_sha256=sha)
        return {'value': dp['value'], 'p_goal': res['p_goal'], 'p_detected': res['p_detected'], 'occupancy': cr.policy_occupancy(e, dp['choose'])}
    before = measure(env)
    total = sum(before['occupancy'].values())
    cache, out = {}, {}
    for name, removed in sets.items():
        key = frozenset(removed)
        if key not in cache:
            cache[key] = measure(goal_a.remove_edges(env, graph, actions, removed, manifest))
        a = cache[key]
        out[name] = {'delta_V': before['value'] - a['value'], 'delta_P_goal': before['p_goal'] - a['p_goal'],
                     'delta_P_detected': a['p_detected'] - before['p_detected'],
                     'alternative_edge_coverage': sum(before['occupancy'].get(x, 0.0) for x in removed) / total if total else 0.0,
                     'dp_value_after': a['value'], 'dp_p_goal_after': a['p_goal'], 'dp_policy_goal_probability_zero': a['p_goal'] == 0.0,
                     'goal_unreachable_after': a['p_goal'] == 0.0}   # deprecated: same value as dp_policy_goal_probability_zero; never a reachability verdict
    return out


DIRECTIONS = {'expected_return': 'higher', 'p_goal': 'higher', 'p_detected': 'lower', 'expected_actions': 'lower',
              'cold_latency_s': 'lower', 'warm_latency_s': 'lower', 'serving_ram_bytes': 'lower', 'training_seconds': 'lower'}
METRIC_LABELS = {'expected_return': 'Expected return', 'p_goal': 'P(goal)', 'p_detected': 'P(detected)',
                 'expected_actions': 'Số action kỳ vọng', 'cold_latency_s': 'Cold latency (s)', 'warm_latency_s': 'Warm latency (s/quyết định)',
                 'serving_ram_bytes': 'RAM phục vụ (byte)', 'training_seconds': 'Thời gian train (s)',
                 'choke_delta_V': 'ΔV khi loại bỏ top-3', 'choke_delta_P_goal': 'ΔP(goal) khi loại bỏ top-3', 'choke_coverage': 'Tỷ trọng occupancy của attacker DP trên top-3 (alternative-edge coverage)'}
QUALITY_TOL = 1e-9


def comparison(methods, choke):
    """Per-metric descriptive comparison on THIS task (one task: no confidence interval, no statistical claim)."""
    rows = []
    values = {k: {m: methods[m].get(k) for m in methods} for k in DIRECTIONS}
    if choke.get('status') == 'complete':
        for k, src in (('choke_delta_V', 'delta_V'), ('choke_delta_P_goal', 'delta_P_goal'), ('choke_coverage', 'alternative_edge_coverage')):
            values[k] = {m: choke['methods'][m][src] for m in methods}
    for metric, vals in values.items():
        direction = DIRECTIONS.get(metric, 'higher')
        present = {m: v for m, v in vals.items() if isinstance(v, (int, float))}
        if len(present) < 2:
            continue
        best = max(present.values()) if direction == 'higher' else min(present.values())
        tol = QUALITY_TOL if metric not in ('cold_latency_s', 'warm_latency_s', 'serving_ram_bytes', 'training_seconds') else 0.0
        leaders = sorted(m for m, v in present.items() if abs(v - best) <= tol)
        q = present.get('q_learning')
        vs = {}
        for opp in ('dijkstra', 'greedy'):
            if q is None or opp not in present:
                continue
            diff = (q - present[opp]) if direction == 'higher' else (present[opp] - q)
            vs[opp] = {'favour_q': diff, 'outcome': 'q_better' if diff > tol else 'q_worse' if diff < -tol else 'tie'}
        rows.append({'metric': metric, 'label': METRIC_LABELS.get(metric, metric), 'direction': direction, 'values': present,
                     'best': leaders, 'q_vs': vs})
    strengths = [f"{r['label']}: Q tốt hơn cả Dijkstra và Greedy trên task này" for r in rows
                 if all(v['outcome'] == 'q_better' for v in r['q_vs'].values()) and len(r['q_vs']) == 2]
    limitations = [f"{r['label']}: Q kém hơn {', '.join(LABELS[o].split(' — ')[0] for o, v in r['q_vs'].items() if v['outcome'] == 'q_worse')} trên task này"
                   for r in rows if any(v['outcome'] == 'q_worse' for v in r['q_vs'].values())]
    limitations.append('Kết quả của MỘT task, không có khoảng tin cậy; không phải bằng chứng luận văn. Kết luận thống kê xem '
                       'GET /api/research/rl-final-results (holdout 41 entry).')
    return {'scope': 'single_task_descriptive', 'rows': rows, 'strengths': strengths, 'limitations': limitations}


def analyze(graph, actions, request, *, cache_dir, root=CODE_ROOT, progress=lambda phase, fraction, stage=None: None):
    """`request`: entry, target, goalMode, datasetId, datasetSha256, seed (optional), researchSupplementary (bool)."""
    from rladpath.env import grounded_eval_contract_v1 as ev
    from rladpath.env import membership_index
    from rladpath.experiment_v2 import choke_ranking_v1 as cr
    from rladpath.env.grounded_transition_v2 import GroundedState
    from rladpath.experiment_v2 import choke_semantics_v1 as cs
    from rladpath.experiment_v2 import goal_semantics_v1 as goal_semantics
    from rladpath.experiment_v2 import traditional_baselines_v1 as tb
    from rladpath.env import goal_domain_admin_v1 as goal_a
    started, spans = time.perf_counter(), {}
    entry, target = request['entry'], request['target']
    goal_mode = request.get('goalMode') or 'OBJECT_CONTROL'
    dataset_sha = request['datasetSha256']
    progress('Kiểm tra cấu hình C5 đã freeze', 0.02, 'checking_config')
    cfg = frozen_config(root)
    manifest_seed = derive_seed('grounded-v2-manifest', dataset_sha)
    task = {'entry': entry, 'target': target, 'goal_mode': goal_mode}
    seed = int(request['seed']) if request.get('seed') is not None else derive_seed('grounded-v2-q-seed', dataset_sha, cfg['config_sha256'],
                                                                                   entry, target, goal_mode)
    if seed in HOLDOUT_SEEDS:
        raise AnalysisError('holdout_seed', 'Seed 101–105 dành riêng cho holdout luận văn.')
    with membership_index.fast_membership():
        progress('Dựng graph grounded-v2 và manifest xác suất', 0.06, 'building_env')
        t = time.perf_counter()
        env, manifest, sliced, d_star = build_env(graph, actions, entry, target, goal_mode, manifest_seed)
        spans['build_env'] = time.perf_counter() - t
        sha = manifest['sha256']
        source_fingerprint = q_source_fingerprint(root)
        key = cache_key(dataset_sha, cfg['config_sha256'], {**task, 'horizon': env.max_steps}, seed, sha, source_fingerprint)
        q, cache_info = train_or_load(env, cfg, key, seed, cache_dir,
                                      {'datasetSha256': dataset_sha, 'configSha256': cfg['config_sha256'], 'task': task,
                                       'seed': seed, 'manifestSha256': sha, 'sourceFingerprint': source_fingerprint}, progress, root=root)
        spans['q_train_or_load'] = time.perf_counter() - t - spans['build_env']
        progress('Đánh giá chính xác Q-learning', 0.6, 'evaluating')
        qm = measure_q(env, q)
        progress('Dijkstra ít hop và Greedy topology', 0.7, 'evaluating')
        t = time.perf_counter()
        path = tb.fewest_hop_path(env)
        d_cold = time.perf_counter() - t
        tracemalloc.start()
        tb.fewest_hop_path(env)
        d_ram = tracemalloc.get_traced_memory()[1]
        tracemalloc.stop()
        # Same interface as the two other methods: legal actions, then a choice. Reading one element of a stored list would be another measurement.
        def d_choose(state):
            legal = set(env.legal_actions(state))
            return next((a for a in path or [] if a in legal), None)
        d_warm = []
        ev.evaluate(env, _timed(d_choose, d_warm), deadline=time.perf_counter() + EVAL_SECONDS, expected_manifest_sha256=sha)
        d_cached = st.mean(d_warm) if d_warm else 0.0
        d_eval = ev.static_path_evaluate(env, path, 'stop', deadline=time.perf_counter() + EVAL_SECONDS, expected_manifest_sha256=sha)
        t = time.perf_counter()
        tb.TopologyGreedy(env)(env.initial_state())
        g_cold = time.perf_counter() - t
        tracemalloc.start()
        tb.TopologyGreedy(env)(env.initial_state())
        g_ram = tracemalloc.get_traced_memory()[1]
        tracemalloc.stop()
        g_warm = []
        g_eval = ev.evaluate(env, _timed(tb.TopologyGreedy(env), g_warm), deadline=time.perf_counter() + EVAL_SECONDS,
                             expected_manifest_sha256=sha)
        methods = {
            'q_learning': {**qm, 'training_seconds': cache_info.get('training_seconds'), 'route': success_route(env, q_chooser(env, q), graph),
                           'seed': seed, 'episodes': cfg['episodes'], 'cache': cache_info},
            'dijkstra': {**_metrics(d_eval), 'cold_latency_s': d_cold, 'warm_latency_s': d_cached, 'serving_ram_bytes': d_ram,
                         'stored_path_bytes': len(pickle.dumps(path, protocol=4)), 'training_seconds': 0.0,
                         'route': {'steps': [action_view(env, a, graph) for a in path], 'reaches_goal': True}, 'execution': 'static_abort'},
            'greedy': {**_metrics(g_eval), 'cold_latency_s': g_cold, 'warm_latency_s': st.mean(g_warm) if g_warm else 0.0,
                       'serving_ram_bytes': g_ram, 'training_seconds': 0.0, 'route': success_route(env, tb.TopologyGreedy(env), graph)}}
        for name, m in methods.items():
            m.update(key=name, variant=VARIANTS[name], label=LABELS[name], description=DESCRIPTIONS[name], reads=READS[name])
        progress('Xếp hạng choke point top-3 và kiểm chứng phản thực tế', 0.8, 'ranking_choke')
        candidates = sorted(env.actions_dict)
        edge_key = lambda a: env.get_action_params(a).edge_key  # noqa: E731
        occupancies = {'q_learning': cr.policy_occupancy(env, q_chooser(env, q)), 'dijkstra': cr.static_path_occupancy(env, path),
                       'greedy': cr.policy_occupancy(env, tb.TopologyGreedy(env))}
        ranks = {m: cr.rank_edges(occupancy, candidates, K, edge_key) for m, occupancy in occupancies.items()}
        # B for the two policies, from the exact outcome tree. A static-abort path attempts each edge at most once by construction.
        attempts = {'q_learning': cs.edge_attempt_statistics(env, q_chooser(env, q)), 'greedy': cs.edge_attempt_statistics(env, tb.TopologyGreedy(env)),
                    'dijkstra': {'status': 'complete', 'repeat_possible': False, 'edges': {a: {'expected_attempts': v, 'attempt_probability': v} for a, v in occupancies['dijkstra'].items()}}}
        choke = {'k': K, 'scope': 'counterfactual_on_graph_clone',
                 'note': 'Gỡ edge trên bản sao graph và đo lại attacker tối ưu bằng DP chính xác (chỉ dùng làm bộ đánh giá). '
                         'Không thực hiện hay khuyến nghị thay đổi trên Active Directory thật.',
                 'paddingNote': 'Edge padding (occupancy = 0) chỉ để đủ 3 edge theo giao thức; không phải choke point của policy.',
                 'semantics_version': cs.SEMANTICS_VERSION, 'occupancy_unit': cs.OCCUPANCY_UNIT, 'occupancy_horizon': env.max_steps,
                 'deprecated_fields': {'goal_unreachable_after': 'Means the DP attacker has P(goal) = 0 after removal. Use goal_reachability_after_removal for path existence.'},
                 'methods': {m: {'top3': [{**action_view(env, a, graph), 'padding': i >= len(r[0]) - r[1], 'occupancy': occupancies[m].get(a, 0.0),
                                           'attempt_probability': attempts[m]['edges'].get(a, {}).get('attempt_probability', 0.0 if attempts[m]['status'] == 'complete' else None)} for i, a in enumerate(r[0])],
                                 'padded': r[1], 'repeat_attempt_possible': attempts[m]['repeat_possible'],
                                 'edge_usage': cs.edge_usage(env, occupancies[m], attempts[m], set(r[0]), lambda a: action_view(env, a, graph))} for m, r in ranks.items()}}
        evidence_horizon = request.get('evidenceHorizon')
        horizons = () if evidence_horizon is None else (int(evidence_horizon),)
        for m, r in ranks.items():
            choke['methods'][m]['goal_reachability_after_removal'] = cs.removal_semantics(env, graph, sliced, manifest, r[0], horizons)
        choke['required_edges'] = [{**cs.required_edges(copy), 'views': []} for copy in [env, *(goal_a.with_horizon(env, graph, sliced, manifest, h) for h in horizons if h != env.max_steps)]]
        for row in choke['required_edges']:
            row['views'] = [action_view(env, a, graph) for a in row['required']]
        checks = []
        for group in request.get('verifyRemovals') or []:
            removed = [a for a in group['action_ids'] if a in env.actions_dict]
            checks.append({'key': group['key'], 'action_ids': removed, 'semantics': cs.removal_semantics(env, graph, sliced, manifest, removed, horizons)})
        choke['removal_checks'] = checks
        t = time.perf_counter()
        try:
            rem = remediation(env, graph, sliced, manifest, {m: r[0] for m, r in ranks.items()}, time.perf_counter() + DP_SECONDS)
            for m in ranks:
                choke['methods'][m].update(rem[m])
            choke['status'] = 'complete'
        except (ev.Timeout, ev.TooManyStates) as error:
            choke['status'] = 'inconclusive'
            choke['reason'] = type(error).__name__
        spans['choke'] = time.perf_counter() - t
        supplementary = None
        if request.get('researchSupplementary'):
            from rladpath.experiment_v2 import grounded_static_baselines as gsb
            wpath = gsb.plan_max_success_path(env, expected_manifest_sha256=sha)
            w = ev.static_path_evaluate(env, wpath, 'stop', expected_manifest_sha256=sha)
            supplementary = {'weighted_dijkstra': {'label': 'Dijkstra −ln(ps) (đối chứng mạnh, đọc xác suất)', **_metrics(w),
                                                   'route': {'steps': [action_view(env, a, graph) for a in wpath or []]}},
                             'note': 'Chỉ dùng cho nghiên cứu; không thuộc ba phương pháp chính.'}
    progress('Tổng hợp kết quả', 0.97, 'finalizing')
    witness = cs.goal_reachability(env)
    final_state_meaning = None
    if witness['status'] == cs.REACHABLE:
        walk = env.initial_state().ad_state
        for action in witness['witness_actions']:
            walk = env.next_state(GroundedState(walk), action, 'success').ad_state
        final_state_meaning = {**goal_semantics.classify(env.base_env, walk, target), 'domain_admin_accounts': goal_a.admin_accounts(env.base_env, walk, target) if goal_a.check_target(graph, target) is None else None}
    name = lambda n: graph.nodes[n].get('name', n)  # noqa: E731
    return {
        'contract_version': 'grounded-v2-analysis-v1',
        'methods': methods,
        'comparison': comparison(methods, choke),
        'choke_points': choke,
        'metadata': {
            'analysisVersion': ANALYSIS_VERSION, 'datasetId': request.get('datasetId'), 'datasetSha256': dataset_sha,
            'task': {**task, 'entryName': name(entry), 'targetName': name(target), 'dStar': d_star, 'horizon': env.max_steps},
            'manifest': {'seed': manifest_seed, 'sha256': sha, 'edgeCount': manifest['manifest']['edge_count'],
                         'distribution': 'pf, pd ~ U(0; 0,2) mỗi edge, lấy một lần theo dataset (Goel và cộng sự, GECCO 2022)'},
            'reward': {'profile': 'reward_profile_rigaki_goel_v1', 'step': -1, 'goal': 100, 'detection': -50,
                       'source': 'Rigaki và cộng sự, ICAART 2024'},
            'config': {'sha256': cfg['config_sha256'], 'files': cfg['files'], 'hyperParameters': cfg['hp'], 'episodes': cfg['episodes']},
            'engine': 'Goal-aware filtered tabular Q-learning C5 + Dijkstra fewest-hop + topology Greedy', 'schemaVersion': 'grounded-v2-analysis-v1', 'semanticsVersion': cs.SEMANTICS_VERSION,
            'qSourceFingerprint': source_fingerprint, 'goalMeaning': {**goal_semantics.GOAL_MODE_MEANING, goal_a.GOAL_MODE: goal_a.MEANING}.get(goal_mode),
            'finishedAt': time.strftime('%Y-%m-%dT%H:%M:%S%z'),
            'finalStateMeaning': final_state_meaning,
            'graph': {'nodes': graph.number_of_nodes(), 'edges': graph.number_of_edges(), 'actions': len(actions), 'sliceActions': len(sliced)},
            'seed': seed, 'seedSource': 'request' if request.get('seed') is not None else 'derived',
            'thesisEvidence': False, 'holdoutIncluded': False,
            'researchSupplementary': supplementary,
            'timings': {k: round(v, 3) for k, v in spans.items()}, 'wallSeconds': round(time.perf_counter() - started, 3)}}


# ---- worker -------------------------------------------------------------------------------------------------------------------
REPLACE_RETRY_WINERRORS = frozenset({5, 32, 33})   # access / sharing / lock violation while the API reads the same file


def _is_sharing_violation(error):
    """Decided by the Windows error code, not by the exception class: every other OSError is a real failure."""
    return getattr(error, 'winerror', None) in REPLACE_RETRY_WINERRORS


def _atomic(path, obj, attempts=40):
    """Write-then-rename. On Windows the rename fails while a reader holds the target open, so retry a bounded number of times."""
    tmp = Path(path).with_name(Path(path).name + f'.tmp{os.getpid()}')
    tmp.write_text(json.dumps(obj, ensure_ascii=False, default=str), encoding='utf-8')
    for attempt in range(attempts):
        try:
            os.replace(tmp, path)
            return
        except OSError as error:
            if not _is_sharing_violation(error) or attempt == attempts - 1:
                try:
                    tmp.unlink()
                except OSError:
                    pass
                raise
            time.sleep(0.05)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    request_path, out = Path(argv[0]), Path(argv[1])
    request = json.loads(request_path.read_text(encoding='utf-8'))

    history = []

    def progress(phase, fraction, stage=None):
        if stage and (not history or history[-1]['stage'] != stage):
            history.append({'stage': stage, 'at': time.strftime('%Y-%m-%dT%H:%M:%S%z')})
        try:   # progress is best effort: it must never turn a running analysis into a failure
            _atomic(out / 'progress.json', {'phase': phase, 'fraction': fraction, 'stage': stage, 'history': history,
                                            'at': time.strftime('%Y-%m-%dT%H:%M:%S%z')})
        except OSError:
            pass
    try:
        progress('Nạp dataset và dựng graph', 0.01, 'loading_dataset')
        config, graph, actions = load_graph(request['configPath'], request['root'])
        result = analyze(graph, actions, request, cache_dir=request['cacheDir'], root=CODE_ROOT, progress=progress)
        result['metadata']['analysisId'] = request['analysisId']
        result['metadata']['datasetName'] = request.get('datasetName')
        result['metadata']['createdAt'] = request.get('startedAt')
        result['metadata']['stageHistory'] = [*history, {'stage': 'completed', 'at': time.strftime('%Y-%m-%dT%H:%M:%S%z')}]
        _atomic(out / 'result.json', result)
        progress('Hoàn tất', 1.0, 'completed')
        return 0
    except AnalysisError as error:
        _atomic(out / 'error.json', {'code': error.code, 'message': error.message, 'status': error.status, **error.details})
        return 2
    except Exception as error:  # noqa: BLE001 - every failure must leave a terminal record for the API
        print(f'{type(error).__name__}: {error}', file=sys.stderr)     # full detail stays in worker.log; the API never shows it
        _atomic(out / 'error.json', {'code': 'worker_error', 'message': 'Phân tích gặp lỗi nội bộ; xem worker.log của lượt chạy.', 'status': 500})
        return 1


if __name__ == '__main__':
    sys.exit(main())
