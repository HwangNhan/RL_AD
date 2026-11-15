"""Full re-run of 2026-11-14 (copy of scripts/r3_probes/v4_closure_repro615.py, output folder changed only): re-execute all 615 registered runs and compare with the stored rows (REPRODUCTION_PLAN.json).

  <venv python> scripts/r3_probes/v4_closure_repro615.py run SHARD NSHARDS   # own JSONL per shard; resumable
  <venv python> scripts/r3_probes/v4_closure_repro615.py finalize             # REPRODUCTION_615.csv + summary

The computation is v4_learning_repro.research_result (research_runner.validate_task + analysis.analyze_research with the
frozen C5 config, 50,000 episodes). The original rows and markers are only read."""
import csv
import hashlib
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'src'))
OUT = ROOT / 'outputs/review3/v4_full_rerun_20261114'          # new output folder; the 2026-11-11 evidence is only read
RUNS = OUT / 'logs/runs'
PLAN = ROOT / 'outputs/review3/rl_goal_a_v4_final_technical_closure_v1/REPRODUCTION_PLAN.json'
PLAN_SHA = '85c45249fa59632db465e0373fd1b65540d43c186e7f033865b6daf60919ee65'
V4 = ROOT / 'outputs/review3/rl_goal_a_v4_completion_v1'
FULL_PLAN = V4 / 'FULL_PLAN_V4.json'
ROWS = V4 / 'full_runs_v4/rows'
CONFIG = ROOT / 'configs/grounded_v2_c5_freeze.yaml'
TOL = 1e-9
METRIC_KEYS = ('return', 'value', 'p_goal', 'p_detected', 'p_stop', 'expected_real_actions')
METHODS = ('q', 'dp', 'dijkstra', 'greedy')
TIMEOUT_S = 1800
RSS_GUARD = 3 * 1024 ** 3


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def grid():
    full = json.loads(FULL_PLAN.read_text(encoding='utf8'))
    tasks = json.loads((ROOT / full['task_plan']).read_text(encoding='utf8'))['tasks']
    return full, [(i, ms, qs) for i in range(len(tasks)) for ms in full['manifest_seeds'] for qs in full['q_seeds']]


def rid(i, ms, qs):
    return f'task_{i}_m{ms}_q{qs}'


def done():
    seen = {}
    for f in sorted(RUNS.glob('repro_shard*.jsonl')):
        for line in f.read_text(encoding='utf8').splitlines():
            if line.strip():
                r = json.loads(line)
                seen.setdefault(r['run_id'], []).append(r)
    return seen


def run(shard, nshards):
    import psutil
    import yaml
    from rladpath.env.goal_a_v4.analysis import analyze_research
    from rladpath.env.goal_a_v4.facts import facts_from_adsynth
    from rladpath.env.goal_a_v4.research_runner import CONFIG_SHA, validate_task
    if sha(PLAN) != PLAN_SHA:
        raise SystemExit('REPRODUCTION_PLAN.json changed after locking')
    full, cells = grid()
    if sha(CONFIG) != CONFIG_SHA or CONFIG_SHA != full['config_sha256']:
        raise SystemExit('frozen config mismatch')
    hp = yaml.safe_load(CONFIG.read_text(encoding='utf8'))['hyper_parameters']
    facts, _ = facts_from_adsynth(ROOT / full['dataset'])
    RUNS.mkdir(parents=True, exist_ok=True)
    out = RUNS / f'repro_shard{shard}.jsonl'
    have = done()
    todo = [c for i, c in enumerate(cells) if i % nshards == shard and rid(*c) not in have]
    proc = psutil.Process()
    print(f'repro shard {shard}/{nshards}: {len(todo)} to do, pid {os.getpid()}, python {sys.executable}', flush=True)
    for index, ms, qs in todo:
        row_path = ROWS / f'{rid(index, ms, qs)}.json'
        original = json.loads(row_path.read_text(encoding='utf8'))
        task = validate_task(ROOT / full['dataset'], ROOT / full['task_plan'], index, ms, full['task_plan_sha256'])
        t0 = time.perf_counter()
        result = analyze_research(facts, task['entry'], task['target'], dataset_sha256=task['dataset_sha256'], profile=task['profile'],
                                  manifest_seed=ms, q_seed=qs, hp=hp, episodes=full['episodes'])
        result.update(plan_sha256=full['task_plan_sha256'], config_sha256=CONFIG_SHA, task_index=index,
                      diagnostic=full['episodes'] != 50000, dataset_source='ADSynth-derived synthetic V2', a3_used=False)
        seconds = time.perf_counter() - t0
        peak = proc.memory_info().peak_wset
        diffs = {f'{m}_{k}': abs(original['metrics'][m][k] - result['metrics'][m][k]) for m in METHODS for k in METRIC_KEYS}
        rec = {'run_id': rid(index, ms, qs), 'task_index': index, 'profile': task['profile'], 'manifest_seed': ms, 'q_seed': qs,
               'original_row_sha256': sha(row_path), 'q_sha256_original': original['q_sha256'], 'q_sha256_new': result['q_sha256'],
               'q_sha_match': original['q_sha256'] == result['q_sha256'], 'max_metric_absdiff': max(diffs.values()),
               'metrics_within_tolerance': max(diffs.values()) <= TOL,
               'row_identical': json.dumps(original, sort_keys=True) == json.dumps(result, sort_keys=True),
               'row_sha256_new': hashlib.sha256(json.dumps(result, sort_keys=True).encode()).hexdigest(),
               'q_return': result['metrics']['q']['return'], 'dp_return': result['metrics']['dp']['return'],
               'q_above_dp': result['metrics']['q']['return'] > result['metrics']['dp']['return'] + TOL,
               'seconds': round(seconds, 2), 'peak_rss_bytes': peak, 'terminal_status': result.get('status', 'complete'),
               'pid': os.getpid(), 'utc': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}
        with out.open('a', encoding='utf8') as f:
            f.write(json.dumps(rec) + '\n')
            f.flush()
            os.fsync(f.fileno())
        print(rec['run_id'], rec['q_sha_match'], rec['row_identical'], f'{seconds:.0f}s', flush=True)
        if seconds > TIMEOUT_S or peak > RSS_GUARD:
            raise SystemExit(f'guard breached on {rec["run_id"]}: {seconds:.0f}s, {peak} bytes')


def finalize():
    full, cells = grid()
    have = done()
    expected = [rid(*c) for c in cells]
    rows = [have[r][0] for r in expected if r in have]
    with (OUT / 'REPRODUCTION_615.csv').open('w', newline='', encoding='utf8') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    s = {'expected': len(expected), 'complete': len(rows), 'missing': [r for r in expected if r not in have],
         'duplicates': [r for r, v in have.items() if len(v) > 1], 'unexpected': [r for r in have if r not in set(expected)],
         'q_sha_match': sum(r['q_sha_match'] for r in rows), 'metrics_within_tolerance': sum(r['metrics_within_tolerance'] for r in rows),
         'row_identical': sum(r['row_identical'] for r in rows), 'q_above_dp': sum(r['q_above_dp'] for r in rows),
         'max_metric_absdiff': max(r['max_metric_absdiff'] for r in rows),
         'seconds_total': round(sum(r['seconds'] for r in rows), 1), 'seconds_max': max(r['seconds'] for r in rows),
         'peak_rss_max_bytes': max(r['peak_rss_bytes'] for r in rows)}
    s['accepted'] = (s['complete'] == 615 and not s['missing'] and not s['duplicates'] and s['q_sha_match'] == 615
                     and s['row_identical'] == 615 and s['q_above_dp'] == 0)
    (OUT / 'logs/REPRODUCTION_SUMMARY.json').write_text(json.dumps(s, indent=1), encoding='utf8')
    print(json.dumps(s, indent=1))


if __name__ == '__main__':
    if sys.argv[1] == 'run':
        run(int(sys.argv[2]), int(sys.argv[3]))
    else:
        finalize()
