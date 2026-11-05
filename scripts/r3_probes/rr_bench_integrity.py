"""Integrity check for the speed benchmark: every earlier lock set, the r5 freeze, the r6 / r7 result files, the C5 Q-tables,
the r4 DP_filtered tables, and (when given) the benchmark plan's own lock set. Reads only; writes one JSON file.

    python scripts/r3_probes/rr_bench_integrity.py <out json> [<benchmark_plan.yaml>]
"""
import hashlib
import json
import sys
import time
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
PLANS = {
    'r3': ('outputs/reward_reference_v1/pilot_base_h1_r3_20261102T023801Z/pilot_plan.yaml', 'd6dde3fbe2dc76a235649e22a256f63cb9dcd48376192e6f9a500adbabec4220'),
    'r4': ('outputs/reward_reference_v1/pilot_base_h1_r4_20261102T055918Z/pilot_plan.yaml', 'bb4b7b3931f7e7695aa7636713fa42bec3d0558dfd307bcc00e70073d41d102d'),
    'r4_full_pilot': ('outputs/reward_reference_v1/pilot_base_h1_r4full_20261102T081956Z/pilot_plan.yaml', '4637f04cdd7356a4a1b01aa665404274563b31be9dc98095d29683f5023102a6'),
    'r5': ('outputs/reward_reference_v1/tuning_r5_20261102T104745Z/r5_tuning_plan.yaml', '4357e0854a03774c4a20edcb2549fbaba1dee4da0e88db146fdea6e3df5d9530'),
    'r6': ('outputs/reward_reference_v1/optimistic_r6_20261102T160322Z/r6_plan.yaml', 'b313687441b5a23360d3a45d2d7de6a83b627889941a90c204cf302b7ffa0f85'),
    'r7_historical': ('outputs/reward_reference_v1/visited_r7_20261103T062403Z/r7_plan.yaml', '1a37f636d704ddb80a22525bc8f23146954eb5e946b9dbcc8622204f3e389f2a'),
    'r7_amend1': ('outputs/reward_reference_v1/visited_r7_20261103T062403Z/r7_plan_amend1.yaml', '325094bebfec1a45d927b16d27cea89d24ca1be209f41d10e30ae69d5193b9a2'),
}
FREEZE = ('outputs/reward_reference_v1/tuning_r5_20261102T104745Z/r5_final_freeze.yaml', 'e129508b3b89fa3b2af1d1c035dfb97b7b99f8f2cd87cc615d30e15066317b86')
R7_RESULTS = {'V3': ('outputs/reward_reference_v1/visited_r7_20261103T062403Z/runs/V3/results.jsonl', '73b2f9f4504097bd0f10d160a5708f970bbded78bbcc9f48c8d8891bb52144cf'),
              'V5': ('outputs/reward_reference_v1/visited_r7_20261103T062403Z/runs/V5/results.jsonl', 'fd1963da356337dfa343153e8056b13b2067a339df62672d004e3acd9d997ed2')}


def sha(path):
    return hashlib.sha256((ROOT / path).read_bytes()).hexdigest()


def lock_set(plan_path, digest):
    plan = yaml.safe_load(open(ROOT / plan_path, encoding='utf-8'))
    return {'plan_sha256_ok': sha(plan_path) == digest, 'locked_files': len(plan.get('locked', {})),
            'mismatch': [p for p, d in plan.get('locked', {}).items() if sha(p) != d]}


def lines(path):
    return [json.loads(x) for x in (ROOT / path).read_text(encoding='utf-8').splitlines() if x.strip()]


def main(out, bench_plan=None):
    report = {'time': time.strftime('%Y-%m-%dT%H:%M:%S'), **{k: lock_set(*v) for k, v in PLANS.items()},
              'r5_freeze_sha256_ok': sha(FREEZE[0]) == FREEZE[1], 'r7_results_unchanged': {k: sha(p) == d for k, (p, d) in R7_RESULTS.items()}}
    c5 = [r for r in lines('outputs/reward_reference_v1/tuning_r5_20261102T104745Z/runs/C5/results.jsonl') if r.get('stage') == 'q_learning']
    bad = []
    for r in c5:
        for name in ('q_table', 'tried'):
            a = r['artifacts'][name]
            if sha(a['path']) != a['sha256']:
                bad.append(a['path'])
    report['c5_artifacts'] = {'checked': 2 * len(c5), 'mismatch': bad}
    r4 = [r for r in lines('outputs/reward_reference_v1/pilot_base_h1_r4full_20261102T081956Z/pilot/results.jsonl') if r.get('stage') == 'dp_filtered']
    report['r4_dp_filtered_artifacts'] = {'checked': len(r4), 'mismatch': [r['artifact']['path'] for r in r4 if sha(r['artifact']['path']) != r['artifact']['sha256']]}
    if bench_plan:
        plan = yaml.safe_load(open(ROOT / bench_plan, encoding='utf-8'))
        report['benchmark'] = {'plan': bench_plan, 'plan_sha256': sha(bench_plan), 'locked_files': len(plan['locked']),
                               'mismatch': [p for p, d in plan['locked'].items() if sha(p) != d]}
    ok = all(v['plan_sha256_ok'] and not v['mismatch'] for k, v in report.items() if k in PLANS) and report['r5_freeze_sha256_ok'] \
        and all(report['r7_results_unchanged'].values()) and not bad and not report['r4_dp_filtered_artifacts']['mismatch'] \
        and not report.get('benchmark', {}).get('mismatch')
    report['all_ok'] = ok
    Path(out).write_text(json.dumps(report, indent=1), encoding='utf-8')
    print(json.dumps({'all_ok': ok, **{k: (v['locked_files'], len(v['mismatch'])) for k, v in report.items() if k in PLANS}}))


if __name__ == '__main__':
    main(*sys.argv[1:3])
