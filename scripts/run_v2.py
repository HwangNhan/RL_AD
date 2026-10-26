"""Experiment V2 driver: tasks (structure-only selection), trial (one task, small run). Config: configs/v2.yaml."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
from time import perf_counter

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
sys.path.insert(0, str(ROOT))

from rladpath.env.attack_path_env import AttackPathEnv  # noqa: E402, F401
from rladpath.evaluation import choke_point_ground_truth as gt  # noqa: E402
from rladpath.experiment_v2 import policies as pol  # noqa: E402
from rladpath.experiment_v2 import tasks as task_module  # noqa: E402
from rladpath.experiment_v2.action_table import load_table, resolve_all  # noqa: E402
from rladpath.experiment_v2.context import build_env, prepared, read_config  # noqa: E402,F401
from rladpath.experiment_v2.data import config_hash  # noqa: E402,F401
from rladpath.experiment_v2.lock import (LOCK_EXCLUDED, LOCKED_FILES, file_hashes, locked_hash,  # noqa: E402,F401
                                         verify_lock)

CONFIG = ROOT / 'configs/v2.yaml'
MARKER = '# --- selected tasks (written by run_v2.py tasks) ---'


def cmd_tasks(args):
    cfg = read_config()
    table = load_table(ROOT / cfg['data']['action_table'])
    t = cfg['tasks']
    selected, logs = {}, []
    for which in ('development', 'report'):
        info, graph, actions, highvalue = prepared(cfg, which)
        params = resolve_all(table, actions)
        log = []
        qualified, meta = task_module.screen_graph(cfg['data'][which]['name'], graph, actions, highvalue, params, t, log,
                                                   t['per_file_wanted'], cfg['env'])
        selected[which] = qualified
        logs += log
        print(which, 'qualified', len(qualified), 'scheduled pairs', meta['pairs_scheduled'], flush=True)
    out = ROOT / cfg['data']['output_root'] / 'tasks'
    out.mkdir(parents=True, exist_ok=True)
    (out / 'screening_log.json').write_text(json.dumps(logs, indent=1, default=str), encoding='utf-8')
    if args.write:
        text = CONFIG.read_text(encoding='utf-8').split(MARKER)[0]
        CONFIG.write_text(text + MARKER + '\n' + yaml.safe_dump({'selected_tasks': selected}, sort_keys=False),
                          encoding='utf-8')
        print('selected tasks written to', CONFIG)
    return selected


def cmd_trial(args):
    cfg = read_config()
    table = load_table(ROOT / cfg['data']['action_table'])
    trial = cfg['evaluation']['trial']
    info, graph, actions, highvalue = prepared(cfg, 'development')
    params = resolve_all(table, actions)
    if cfg.get('selected_tasks', {}).get('development'):
        task = cfg['selected_tasks']['development'][0]
    else:
        qualified, _ = task_module.screen_graph(cfg['data']['development']['name'], graph, actions, highvalue, params,
                                                {**cfg['tasks'], 'screen_seconds': 120}, [], 1, cfg['env'])
        task = qualified[0]
    env = build_env(cfg, table, graph, actions, task)
    seeds = [cfg['evaluation']['seed_base'] + i for i in range(trial['episodes'])]
    bl = cfg['baselines']
    rows = {}
    started = perf_counter()
    bfs = pol.static_bfs_path(env, bl['planner_max_states'], bl['planner_max_seconds'])
    rows['bfs'] = {'plan_status': bfs['status'], 'plan_seconds': perf_counter() - started,
                   **pol.evaluate(env, pol.StaticPath(env, bfs.get('path'), 'bfs'), seeds)}
    started = perf_counter()
    dj = pol.static_dijkstra_path(env, bl['dijkstra_lambda'], bl['dijkstra_effort_weight'], bl['planner_max_states'],
                                  bl['planner_max_seconds'])
    rows['dijkstra'] = {'plan_status': dj['status'], 'plan_seconds': perf_counter() - started,
                        **pol.evaluate(env, pol.StaticPath(env, dj.get('path'), 'dijkstra'), seeds)}
    rows['dijkstra_replan'] = pol.evaluate(env, pol.ReplanDijkstra(env, bl['dijkstra_lambda'], bl['dijkstra_effort_weight'],
                                                                   bl['replan_observes_alert']), seeds)
    qcfg = {**cfg['q_learning'], 'episodes': trial['q_episodes']}
    qrows = []
    for seed in cfg['q_learning']['train_seeds'][:trial['q_seeds']]:
        table_q, trace = pol.train_q(env, seed, qcfg)
        qrows.append({'train_seed': seed, **{k: v for k, v in trace.items() if k != 'episode_returns'},
                      'learning_curve_mean_return_per_300': [round(sum(trace['episode_returns'][i:i + 300]) / len(
                          trace['episode_returns'][i:i + 300]), 2) for i in range(0, len(trace['episode_returns']), 300)],
                      **pol.evaluate(env, pol.QPolicy(env, table_q), seeds)})
    rows['q_learning'] = qrows[0]
    try:
        started = perf_counter()
        dp = pol.exact_dp(env, cfg['exact_dp']['max_states'])
        rows['exact_dp'] = {'dp_seconds': perf_counter() - started, 'dp_states': dp['states'],
                            'dp_expected_return': dp['value'], **pol.evaluate(env, pol.TablePolicy(env, dp['table']), seeds)}
    except pol.TooLarge as error:
        rows['exact_dp'] = {'status': 'not_computed', 'reason': str(error)}
    paths = {'bfs': bfs.get('path'), 'dijkstra': dj.get('path')}
    run_id = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    out = ROOT / cfg['data']['output_root'] / 'trial' / run_id
    out.mkdir(parents=True)
    summary = {'run_id': run_id, 'config_sha256': config_hash(cfg), 'task': task, 'slice_actions': len(env.actions_dict),
               'catalog_actions': len(actions), 'episodes': trial['episodes'], 'paths': paths,
               'raw_sha256': info['raw_sha256'], 'zip_sha256': info['zip_sha256'], 'methods': {
                   k: {m: v for m, v in row.items() if m != 'returns'} for k, row in rows.items()}}
    (out / 'trial.json').write_text(json.dumps(summary, indent=1, default=str), encoding='utf-8')
    print(f"{'method':16} {'mean_ret':>9} {'goal':>6} {'blocked':>8} {'abandon':>8} {'detect':>7} {'steps':>6}")
    for name, row in rows.items():
        if 'mean_return' in row:
            print(f"{name:16} {row['mean_return']:9.2f} {row['goal_rate']:6.3f} {row['blocked_rate']:8.3f} "
                  f"{row['abandon_rate']:8.3f} {row['mean_detections']:7.2f} {row['mean_steps']:6.2f}")
        else:
            print(name, row)
    print('dp_expected_return', rows['exact_dp'].get('dp_expected_return'), 'states', rows['exact_dp'].get('dp_states'))
    print('q hit rate', rows['q_learning'].get('q_table_hit_rate'), 'train s', round(rows['q_learning']['training_seconds'], 1))
    print(out)


def cmd_gap(args):
    """Step (a): does a gap open between exact DP and static Dijkstra on the SAME trial task as the env is tightened?"""
    cfg = read_config()
    table = load_table(ROOT / cfg['data']['action_table'])
    info, graph, actions, highvalue = prepared(cfg, 'development')
    params = resolve_all(table, actions)
    qualified, _ = task_module.screen_graph(cfg['data']['development']['name'], graph, actions, highvalue, params,
                                            {**cfg['tasks'], 'screen_seconds': 120}, [], 1, cfg['env'])
    task = qualified[0]
    variants = json.loads(args.variants)
    bl = cfg['baselines']
    seeds = [cfg['evaluation']['seed_base'] + i for i in range(args.episodes)]
    rows = []
    for variant in variants:
        env = build_env(cfg, table, graph, actions, task, env_override=variant)
        dp = pol.exact_dp(env, cfg['exact_dp']['max_states'])
        dj = pol.static_dijkstra_path(env, bl['dijkstra_lambda'], bl['dijkstra_effort_weight'])
        bfs = pol.static_bfs_path(env)
        static = pol.evaluate(env, pol.StaticPath(env, dj.get('path'), 'dijkstra'), seeds)
        bfs_row = pol.evaluate(env, pol.StaticPath(env, bfs.get('path'), 'bfs'), seeds)
        replan = pol.evaluate(env, pol.ReplanDijkstra(env, bl['dijkstra_lambda'], bl['dijkstra_effort_weight'],
                                                      bl['replan_observes_alert']), seeds)
        import statistics
        se = statistics.stdev(static['returns']) / len(seeds) ** 0.5
        gap = dp['value'] - static['mean_return']
        row = {'env': variant, 'dp_expected_return': round(dp['value'], 3), 'dp_states': dp['states'],
               'dijkstra_static': round(static['mean_return'], 3), 'bfs': round(bfs_row['mean_return'], 3),
               'dijkstra_replan': round(replan['mean_return'], 3), 'gap_dp_minus_static': round(gap, 3),
               'static_standard_error': round(se, 3), 'gap_opens': bool(gap > 2 * se and gap >= 1.0),
               'static_goal_rate': static['goal_rate'], 'static_blocked_rate': static['blocked_rate'],
               'same_first_route_as_dp': dj.get('path') is not None}
        rows.append(row)
        print(row, flush=True)
        if row['gap_opens']:
            break
    out = ROOT / cfg['data']['output_root'] / 'env_tuning'
    out.mkdir(parents=True, exist_ok=True)
    (out / 'gap_search.json').write_text(json.dumps({'task': task, 'criterion': 'gap > 2*SE and gap >= 1.0 return units',
                                                    'episodes': args.episodes, 'rows': rows}, indent=1), encoding='utf-8')


def cmd_screen(args):
    """Structure-only screening of one file for one or all goal modes; prints gate counts and the pool."""
    import collections
    cfg = read_config()
    table = load_table(ROOT / cfg['data']['action_table'])
    info, graph, actions, highvalue = prepared(cfg, args.file)
    params = resolve_all(table, actions)
    t = {**cfg['tasks'], 'per_file_wanted': 60}
    if args.max_per_target:
        t['max_per_target'] = args.max_per_target
    modes = list(task_module.GOAL_MODES) if args.goal_mode == 'all' else [args.goal_mode]
    all_qualified, all_log = [], []
    for mode in modes:
        log = []
        qualified, meta = task_module.screen_graph(cfg['data'][args.file]['name'], graph, actions, highvalue, params, t,
                                                   log, 60, cfg['env'], require_branching=not args.no_branching,
                                                   goal_mode=mode)
        all_qualified += qualified
        all_log += log
        print(f"{args.file} {mode:20} qualified {len(qualified):3} screened {len(log):4} seconds {meta['seconds']:.0f}",
              dict(collections.Counter(r['decision'] for r in log)), flush=True)
    print('targets', dict(collections.Counter((q['goal_mode'], q['target_name']) for q in all_qualified)))
    print('structures', dict(collections.Counter((q['goal_mode'], q['minimal_paths'], q['route_groups'],
                                                round(q['block_spread'], 2)) for q in all_qualified)))
    out = ROOT / cfg['data']['output_root'] / 'tasks'
    out.mkdir(parents=True, exist_ok=True)
    tag = f"{args.file}_{args.goal_mode}{'_nobranch' if args.no_branching else '_branching'}"
    (out / f'screen_{tag}.json').write_text(json.dumps({'qualified': all_qualified, 'log': all_log}, indent=1,
                                                       default=str), encoding='utf-8')

def cmd_branching(args):
    """Re-evaluate earlier screening logs with the branching criterion (re-enumerates only multi-route pairs)."""
    import collections
    cfg = read_config()
    table = load_table(ROOT / cfg['data']['action_table'])
    info, graph, actions, highvalue = prepared(cfg, args.file)
    params = resolve_all(table, actions)
    t = cfg['tasks']
    limits = {'max_states': t['screen_max_states'], 'max_seconds': t['screen_pair_seconds'],
              'max_raw_paths': t['screen_max_states']}
    pairs = {}
    for path in args.logs:
        for row in json.loads(Path(path).read_text(encoding='utf-8'))['log']:
            if row.get('block_spread') is not None and row['block_spread'] >= t['min_risk_spread']:
                pairs[(row['entry'], row['target'], row.get('goal_mode', 'OBJECT_CONTROL'))] = row.get('sequence', 0)
    print('multi-route pairs passing the risk gate in the given logs:', len(pairs), flush=True)
    names = {n: d.get('name') for n, d in graph.nodes(data=True)}
    results, qualified, entries, per_target = [], [], set(), {}
    for (entry, target, mode), sequence in sorted(pairs.items(), key=lambda kv: (kv[1], kv[0])):
        outcome = task_module.screen_pair(graph, actions, params, entry, target, t['horizon'], limits,
                                          t['min_route_groups'], t['min_risk_spread'], cfg['env'], True, mode)
        results.append({'entry': entry, 'target': target, 'goal_mode': mode, 'target_name': names[target], **outcome})
        if outcome['decision'] != 'qualified' or entry in entries or per_target.get(target, 0) >= t['max_per_target']:
            continue
        entries.add(entry)
        per_target[target] = per_target.get(target, 0) + 1
        qualified.append({'task_id': task_module.task_id(cfg['data'][args.file]['name'], entry, target, t['horizon'], mode),
                          'dataset': cfg['data'][args.file]['name'], 'entry': entry, 'target': target,
                          'entry_name': names[entry], 'target_name': names[target], 'horizon': t['horizon'],
                          'goal_mode': mode, 'minimal_paths': outcome['minimal_paths'],
                          'route_groups': outcome['route_groups'], 'block_spread': outcome['block_spread'],
                          'branching_points': outcome['branching_points'],
                          'max_branching_factor': outcome['max_branching_factor']})
    print('decisions', dict(collections.Counter(r['decision'] for r in results)))
    print('qualified', len(qualified), 'targets', dict(collections.Counter(q['target_name'] for q in qualified)))
    print('structures', dict(collections.Counter((q['minimal_paths'], q['route_groups'], round(q['block_spread'], 2),
                                                q['branching_points']) for q in qualified)))
    out = ROOT / cfg['data']['output_root'] / 'tasks'
    (out / f'branching_{args.file}.json').write_text(json.dumps({'qualified': qualified, 'log': results},
                                                                indent=1, default=str), encoding='utf-8')


# the lock logic lives in rladpath.experiment_v2.lock (shared with the web API); re-exported here
def _lock_lines(digest, files, history=None):
    lines = [f'config_sha256: {digest}', 'lock_version: 2', 'locked_files:']
    lines += [f'  {name}: {sha}' for name, sha in files.items()]
    if history:
        lines.append('lock_history:')
        for item in history:
            lines += [f"  - previous_config_sha256: {item['previous_config_sha256']}",
                      f"    previous_scheme: {item['previous_scheme']}",
                      f"    reason: \"{item['reason']}\"", f"    relocked_at: \"{item['relocked_at']}\""]
    return '\n'.join(lines)


def cmd_lock(args):
    cfg = read_config()
    if cfg.get('status') == 'locked':
        raise SystemExit('already locked; use `relock --reason ...` to extend or change a lock (the old hash is kept in lock_history)')
    if not cfg.get('selected_tasks', {}).get('tasks'):
        raise SystemExit('no selected tasks to lock')
    files = file_hashes()
    text = CONFIG.read_text(encoding='utf-8')
    marker = 'status: draft            # draft -> locked (set by `lock`; the hash is stored next to it)'
    if marker not in text:
        raise SystemExit('unexpected status line in configs/v2.yaml')
    placeholder = 'PENDING'
    staged = {**cfg, 'status': 'locked', 'config_sha256': placeholder, 'lock_version': 2, 'locked_files': files}
    digest = locked_hash(staged)
    text = text.replace(marker, 'status: locked           # set by `lock` after the task list was fixed from structure only\n'
                        + _lock_lines(digest, files), 1)
    CONFIG.write_text(text, encoding='utf-8')
    verify_lock(read_config())
    print('locked', digest)


def cmd_relock(args):
    """Re-issue the lock after widening what it covers. Allowed only if the previous lock still verifies in its own scheme."""
    cfg = read_config()
    if cfg.get('status') != 'locked':
        raise SystemExit('nothing to relock: the config is a draft')
    previous = cfg['config_sha256']
    if previous != locked_hash(cfg):
        raise SystemExit('the existing lock is already broken; refusing to relock a modified config')
    if 'locked_files' in cfg:
        changed = [n for n, d in file_hashes().items() if cfg['locked_files'].get(n) != d]
        if changed:
            raise SystemExit(f'locked files changed since the last lock: {changed}; relock only widens, it never accepts edits')
    text = CONFIG.read_text(encoding='utf-8')
    files = file_hashes()
    history = list(cfg.get('lock_history') or [])
    history.append({'previous_config_sha256': previous,
                    'previous_scheme': 'config_and_tables' if 'locked_files' in cfg else 'config_only',
                    'reason': args.reason.replace('"', "'"),
                    'relocked_at': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')})
    body = {k: v for k, v in cfg.items() if k not in LOCK_EXCLUDED + ('lock_version', 'locked_files', 'lock_history')}
    staged = {**body, 'status': 'locked', 'config_sha256': 'PENDING', 'lock_version': 2, 'locked_files': files,
              'lock_history': history}
    digest = locked_hash(staged)
    import re
    start = text.index('config_sha256:')
    end_candidates = [text.index(m, start) for m in ('\nversion:', '\ncalibrated:', '\ndata:') if m in text[start:]]
    end = min(end_candidates)
    text = text[:start] + _lock_lines(digest, files, history) + text[end:]
    CONFIG.write_text(text, encoding='utf-8')
    verify_lock(read_config())
    print('relocked', digest, '(previous', previous + ')')


def cmd_run(args):
    """Step 5: BFS, static Dijkstra, replanning Dijkstra, tabular Q-learning and exact DP on the 4 locked tasks."""
    import csv
    import statistics
    from rladpath.experiment_v2 import benchmark as bm
    cfg = read_config()
    digest = verify_lock(cfg)
    table = load_table(ROOT / cfg['data']['action_table'])
    info, graph, actions, highvalue = prepared(cfg, 'development')
    episodes = args.episodes or cfg['evaluation']['episodes']
    official = args.episodes is None
    seeds = [cfg['evaluation']['seed_base'] + i for i in range(episodes)]
    bl, q = cfg['baselines'], cfg['q_learning']
    rows, qseed_rows, stats, mech, per_task = [], [], [], [], {}
    started_all = perf_counter()
    for task in cfg['selected_tasks']['tasks']:
        env = build_env(cfg, table, graph, actions, task)
        tid = task['task_id']
        returns, extra = {}, {}

        def record(name, result, **more):
            returns[name] = result['returns']
            rows.append({'task_id': tid, 'target': task['target_name'], 'method': name,
                         'mean_return': result['mean_return'], 'se': statistics.stdev(result['returns']) / len(seeds) ** 0.5,
                         'goal_rate': result['goal_rate'], 'blocked_rate': result['blocked_rate'],
                         'abandon_rate': result['abandon_rate'], 'mean_detections': result['mean_detections'],
                         'mean_steps': result['mean_steps'], **more})

        t0 = perf_counter()
        bfs = pol.static_bfs_path(env, bl['planner_max_states'], bl['planner_max_seconds'])
        record('bfs', pol.evaluate(env, pol.StaticPath(env, bfs.get('path'), 'bfs'), seeds),
               plan_seconds=perf_counter() - t0, plan_status=bfs['status'])
        t0 = perf_counter()
        dj = pol.static_dijkstra_path(env, bl['dijkstra_lambda'], bl['dijkstra_effort_weight'], bl['planner_max_states'],
                                      bl['planner_max_seconds'])
        record('dijkstra', pol.evaluate(env, pol.StaticPath(env, dj.get('path'), 'dijkstra'), seeds),
               plan_seconds=perf_counter() - t0, plan_status=dj['status'])
        record('dijkstra_replan', pol.evaluate(env, pol.ReplanDijkstra(env, bl['dijkstra_lambda'], bl['dijkstra_effort_weight'],
                                                                        bl['replan_observes_alert']), seeds))
        dp = pol.exact_dp(env, cfg['exact_dp']['max_states'])
        record('exact_dp', pol.evaluate(env, pol.TablePolicy(env, dp['table']), seeds), dp_expected_return=dp['value'],
               dp_states=dp['states'])
        per_seed = []
        for seed in q['train_seeds']:
            table_q, trace = pol.train_q(env, seed, q)
            result = pol.evaluate(env, pol.QPolicy(env, table_q), seeds)
            per_seed.append(result['returns'])
            qseed_rows.append({'task_id': tid, 'train_seed': seed, 'mean_return': result['mean_return'],
                               'goal_rate': result['goal_rate'], 'blocked_rate': result['blocked_rate'],
                               'q_table_hit_rate': result.get('q_table_hit_rate'), 'q_table_size': trace['q_table_size'],
                               'training_seconds': trace['training_seconds'],
                               'final_100_success_rate': trace['success_rate_final_100']})
        averaged = [statistics.fmean(vals) for vals in zip(*per_seed)]
        returns['q_learning'] = averaged
        rows.append({'task_id': tid, 'target': task['target_name'], 'method': 'q_learning',
                     'mean_return': statistics.fmean(averaged),
                     'se': statistics.stdev(averaged) / len(seeds) ** 0.5,
                     'goal_rate': statistics.fmean(r['goal_rate'] for r in qseed_rows if r['task_id'] == tid),
                     'blocked_rate': statistics.fmean(r['blocked_rate'] for r in qseed_rows if r['task_id'] == tid),
                     'q_seed_spread': max(r['mean_return'] for r in qseed_rows if r['task_id'] == tid)
                     - min(r['mean_return'] for r in qseed_rows if r['task_id'] == tid)})
        per_task[tid] = returns
        for a, b, label in (('exact_dp', 'dijkstra', 'dp_vs_dijkstra'), ('bfs', 'dijkstra', 'bfs_vs_dijkstra'),
                            ('dijkstra_replan', 'dijkstra', 'replan_vs_dijkstra'), ('q_learning', 'dijkstra', 'q_vs_dijkstra'),
                            ('q_learning', 'exact_dp', 'q_vs_dp')):
            s = bm.paired_stats(returns[a], returns[b])
            stats.append({'task_id': tid, 'comparison': label, 'mean_diff': s['mean_diff'], 'paired_se': s['paired_se'],
                          'ci95_low': s['ci95'][0], 'ci95_high': s['ci95'][1], 'z': s['z'],
                          'a_better_share': s['a_better_share']})
        mech += bm.mechanism_rows(env, table, bfs.get('path') or [], f'{tid}:bfs')
        mech += bm.mechanism_rows(env, table, dj.get('path') or [], f'{tid}:dijkstra')
        extra['bfs_route'] = bm.route_summary(env, bfs.get('path') or [])
        extra['dijkstra_route'] = bm.route_summary(env, dj.get('path') or [])
        per_task[tid + ':routes'] = extra
        print(tid, 'done', round(perf_counter() - started_all), 's', flush=True)

    task_stats = {}
    for label in ('dp_vs_dijkstra', 'bfs_vs_dijkstra', 'replan_vs_dijkstra', 'q_vs_dijkstra', 'q_vs_dp'):
        diffs = [r['mean_diff'] for r in stats if r['comparison'] == label]
        low, high = bm.task_bootstrap_ci(diffs)
        task_stats[label] = {'task_mean_diffs': diffs, 'mean': statistics.fmean(diffs),
                             'bootstrap_ci95_over_tasks': [low, high], 'sign_flip_p': bm.sign_flip_p(diffs),
                             'wilcoxon': bm.wilcoxon_exact_p(diffs), 'tasks': len(diffs)}
    run_id = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    out = ROOT / cfg['data']['output_root'] / 'run' / run_id
    out.mkdir(parents=True)

    def write_csv(name, items):
        fields = []
        for item in items:
            fields += [k for k in item if k not in fields]
        with (out / name).open('w', newline='', encoding='utf-8') as handle:
            writer = csv.DictWriter(handle, fieldnames=fields)
            writer.writeheader()
            writer.writerows(items)

    write_csv('results.csv', rows)
    write_csv('q_learning_per_seed.csv', qseed_rows)
    write_csv('paired_stats_per_task.csv', stats)
    write_csv('mechanism_routes.csv', mech)
    manifest = {'run_id': run_id, 'official': official, 'episodes': episodes, 'config_sha256': digest,
                'raw_sha256': info['raw_sha256'], 'zip_sha256': info['zip_sha256'], 'task_level_tests': task_stats,
                'routes': {k: v for k, v in per_task.items() if k.endswith(':routes')},
                'seconds': round(perf_counter() - started_all, 1),
                'q_learning_note': 'tabular Q-learning via training/q_trainer.train_q_learning (the trainer for the stochastic '
                                   'security environment); agents/qlearning.py expects the deterministic AttackPathEnv API',
                'rng_protocol': 'ActionIndexedRNG: one uniform per (eval seed, step, action id, outcome type), shared by all methods'}
    (out / 'run_manifest.json').write_text(json.dumps(manifest, indent=1, default=str), encoding='utf-8')
    print(out)


def cmd_dptable(args):
    """Exact DP vs static Dijkstra on every task of a screening result (no RL): how many have a real gap?"""
    import statistics
    cfg = read_config()
    table = load_table(ROOT / cfg['data']['action_table'])
    source = json.loads(Path(args.screen).read_text(encoding='utf-8'))
    which = args.file
    info, graph, actions, highvalue = prepared(cfg, which)
    bl = cfg['baselines']
    seeds = [cfg['evaluation']['seed_base'] + i for i in range(args.episodes)]
    rows = []
    for task in source['qualified']:
        env = build_env(cfg, table, graph, actions, task)
        try:
            dp = pol.exact_dp(env, cfg['exact_dp']['max_states'])
        except pol.TooLarge as error:
            rows.append({'task_id': task['task_id'], 'goal_mode': task['goal_mode'], 'target': task['target_name'],
                         'dp': 'not_computed', 'reason': str(error)})
            print(rows[-1], flush=True)
            continue
        dj = pol.static_dijkstra_path(env, bl['dijkstra_lambda'], bl['dijkstra_effort_weight'])
        bfs = pol.static_bfs_path(env)
        static = pol.evaluate(env, pol.StaticPath(env, dj.get('path'), 'dijkstra'), seeds)
        bfs_row = pol.evaluate(env, pol.StaticPath(env, bfs.get('path'), 'bfs'), seeds)
        replan = pol.evaluate(env, pol.ReplanDijkstra(env, bl['dijkstra_lambda'], bl['dijkstra_effort_weight'],
                                                      bl['replan_observes_alert']), seeds)
        se = statistics.stdev(static['returns']) / len(seeds) ** 0.5
        gap = dp['value'] - static['mean_return']
        rows.append({'task_id': task['task_id'], 'goal_mode': task['goal_mode'], 'target': task['target_name'],
                     'hops_bfs': len(bfs.get('path') or []), 'hops_dijkstra': len(dj.get('path') or []),
                     'dp_states': dp['states'], 'dp_expected_return': round(dp['value'], 3),
                     'dijkstra_static': round(static['mean_return'], 3), 'bfs_static': round(bfs_row['mean_return'], 3),
                     'dijkstra_replan': round(replan['mean_return'], 3), 'gap_dp_minus_static': round(gap, 3),
                     'static_se': round(se, 3), 'gap_opens': bool(gap > 2 * se and gap >= 1.0)})
        print(rows[-1], flush=True)
    done = [r for r in rows if r.get('dp') != 'not_computed']
    summary = {'tasks': len(rows), 'dp_computed': len(done), 'gap_opens': sum(r['gap_opens'] for r in done),
               'share_with_gap': (sum(r['gap_opens'] for r in done) / len(done)) if done else None,
               'criterion': f'gap > 2*SE and gap >= 1.0 return units ({args.episodes} CRN episodes)'}
    out = ROOT / cfg['data']['output_root'] / 'tasks'
    (out / f'dptable_{which}_{args.episodes}.json').write_text(json.dumps({'summary': summary, 'rows': rows}, indent=1), encoding='utf-8')
    print(summary)


def cmd_choke(args):
    """Step 6: choke-point rankings (policy rollouts vs graph baselines vs exact ground truth) + counterfactual removal."""
    import csv
    from concurrent.futures import ProcessPoolExecutor
    from rladpath.experiment_v2 import choke_run
    cfg = read_config()
    digest = verify_lock(cfg)
    overrides = {'rollout_episodes': 300, 'posture_episodes': 300} if args.smoke else None
    tasks = cfg['selected_tasks']['tasks'][:args.tasks] if args.tasks else cfg['selected_tasks']['tasks']
    started = perf_counter()
    with ProcessPoolExecutor(max_workers=min(len(tasks), 4)) as pool:
        results = list(pool.map(choke_run.analyze_task, tasks, [overrides] * len(tasks)))
    ks = cfg['choke']['topk']
    out = ROOT / cfg['data']['output_root'] / 'choke' / datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    out.mkdir(parents=True)
    metric_rows, posture_rows, gt_rows = [], [], []
    for r in results:
        for name, m in r['metrics'].items():
            metric_rows.append({'task_id': r['task_id'], 'target': r['target'], 'ranking': name,
                                'ranking_size': r['ranking_sizes'][name], **m})
        base = r['baseline_posture']['best']
        posture_rows.append({'task_id': r['task_id'], 'ranking': 'none', 'k': 0, 'posture': base, 'removed': 0,
                             'baseline_posture': base, 'reduction_pct': 0.0})
        for name, per_k in r['after_removal'].items():
            for k, v in per_k.items():
                posture_rows.append({'task_id': r['task_id'], 'ranking': name, 'k': k, 'posture': v['posture'],
                                     'removed': v['removed'], 'baseline_posture': base,
                                     'reduction_pct': 100.0 * (base - v['posture']) / base if base else 0.0})
        for key, (scope, label, coverage) in r['ground_truth_summary'].items():
            gt_rows.append({'task_id': r['task_id'], 'key': key, 'scope': scope, 'label': label, 'coverage': coverage})

    def write_csv(name, items):
        fields = []
        for item in items:
            fields += [k for k in item if k not in fields]
        with (out / name).open('w', newline='', encoding='utf-8') as handle:
            writer = csv.DictWriter(handle, fieldnames=fields)
            writer.writeheader()
            writer.writerows(items)

    write_csv('ranking_metrics.csv', metric_rows)
    write_csv('posture_after_removal.csv', posture_rows)
    write_csv('ground_truth_candidates.csv', gt_rows)
    (out / 'choke_results.json').write_text(json.dumps({'config_sha256': digest, 'smoke': bool(args.smoke), 'tasks': results},
                                                       indent=1, default=str), encoding='utf-8')
    print(out, round(perf_counter() - started), 's')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    tasks = sub.add_parser('tasks')
    tasks.add_argument('--write', action='store_true')
    sub.add_parser('trial')
    screen = sub.add_parser('screen')
    screen.add_argument('--file', choices=['development', 'report'], required=True)
    screen.add_argument('--no-branching', action='store_true')
    screen.add_argument('--goal-mode', default='OBJECT_CONTROL')
    screen.add_argument('--max-per-target', type=int)
    sub.add_parser('lock')
    rl = sub.add_parser('relock')
    rl.add_argument('--reason', required=True)
    ch = sub.add_parser('choke')
    ch.add_argument('--smoke', action='store_true', help='tiny episode counts to check the pipeline only')
    ch.add_argument('--tasks', type=int, help='first N tasks only')
    run = sub.add_parser('run')
    run.add_argument('--episodes', type=int, help='smoke test only; the official run uses the config value')
    br = sub.add_parser('branching')
    br.add_argument('--file', choices=['development', 'report'], required=True)
    br.add_argument('--logs', nargs='+', required=True)
    dpt = sub.add_parser('dptable')
    dpt.add_argument('--screen', required=True)
    dpt.add_argument('--file', choices=['development', 'report'], required=True)
    dpt.add_argument('--episodes', type=int, default=4000)
    gap = sub.add_parser('gap')
    gap.add_argument('--variants', required=True)
    gap.add_argument('--episodes', type=int, default=4000)
    args = parser.parse_args(argv)
    {'tasks': cmd_tasks, 'trial': cmd_trial, 'gap': cmd_gap, 'screen': cmd_screen, 'dptable': cmd_dptable,
     'branching': cmd_branching, 'lock': cmd_lock, 'relock': cmd_relock, 'run': cmd_run, 'choke': cmd_choke}[args.command](args)


if __name__ == '__main__':
    main()
