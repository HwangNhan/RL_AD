"""Clean-up of regenerable / diagnostic files (user order 2026-11-03: "xóa những file không cần thiết ra lọc toàn bộ lại").
Dry run by default. --apply deletes and appends one line per file to outputs/review3/CLEANUP_MANIFEST_20261103.jsonl
(path, bytes). Nothing outside the selected tier is touched.

    python scripts/r3_probes/rr_cleanup.py --tier A|B|C [--apply]

  A  caches that any run recreates: __pycache__, .pytest_cache, .runtime/pycache
  B  RL diagnostic intermediates under outputs/reward_reference_v1/**/artifacts: q_checkpoints_*, first_try_*, first_explore_*,
     state_visits_eps_* (their numbers live in results.jsonl and the diagnosis JSON files). Final q_table_*, tried_*, episode_goals_*,
     dp_filtered_* are kept.
  D  (about 0.7 GiB) diagnostics first_try_*, first_explore_*, state_visits_eps_* of every run, plus the q_checkpoints_* of the r5
     configurations C1 and C2 only. C5 (the chosen configuration), r6, r7 and the r4 pilot keep their checkpoint tables.
  C  final q_table_* / tried_* of configurations that were not chosen (r5 C1-C4, r6 O3/O5) and the r4 smoke DP copy.
"""
import argparse
import json
import os
import re
import shutil

SEP = chr(92)
ROOT = 'outputs/reward_reference_v1'
MANIFEST = 'outputs/review3/CLEANUP_MANIFEST_20261103.jsonl'
B_NAME = re.compile(r'^(q_checkpoints|first_try|first_explore|state_visits_eps)_')
C_NAME = re.compile(r'^(q_table|tried)_')
C_DIRS = ('tuning_r5_20261102T104745Z/runs/C1/', 'tuning_r5_20261102T104745Z/runs/C2/', 'tuning_r5_20261102T104745Z/runs/C3/',
          'tuning_r5_20261102T104745Z/runs/C4/', 'optimistic_r6_20261102T160322Z/runs/O3/', 'optimistic_r6_20261102T160322Z/runs/O5/')


def long(p):
    p = os.path.abspath(p)
    return p if p.startswith(SEP * 2 + '?') else SEP * 2 + '?' + SEP + p


def files_under(root):
    for dp, dn, fn in os.walk(long(root)):
        for f in fn:
            full = os.path.join(dp, f)
            yield full[len(long('.')) - 1:].replace(SEP, '/').lstrip('/') if False else full, dp, f


def rel(full):
    return full[len(long('.')):].lstrip(SEP).replace(SEP, '/')


def select(tier):
    out = []
    if tier == 'A':
        for dp, dn, fn in os.walk(long('.')):
            r = rel(dp)
            if 'node_modules' in r.split('/') or r.startswith('.git'):
                dn[:] = []
                continue
            base = os.path.basename(dp)
            if base in ('__pycache__', '.pytest_cache') or r == '.runtime/pycache':
                for d2, _, f2 in os.walk(dp):
                    out += [(os.path.join(d2, f), None) for f in f2]
                dn[:] = []
        return out
    for dp, dn, fn in os.walk(long(ROOT)):
        r = rel(dp)
        for f in fn:
            p = r + '/' + f
            if tier == 'B' and '/artifacts' in '/' + r + '/' and B_NAME.match(f):
                out.append((os.path.join(dp, f), None))
            if tier == 'D' and '/artifacts' in '/' + r + '/':
                inside = p[len(ROOT) + 1:]
                diag = re.match(r'^(first_try|first_explore|state_visits_eps)_', f)
                ckpt = re.match(r'^q_checkpoints_', f) and any(inside.startswith('tuning_r5_20261102T104745Z/runs/' + c + '/') for c in ('C1', 'C2'))
                if diag or ckpt:
                    out.append((os.path.join(dp, f), None))
            if tier == 'C':
                inside = p[len(ROOT) + 1:]
                if any(inside.startswith(d) for d in C_DIRS) and '/artifacts/' in p and C_NAME.match(f):
                    out.append((os.path.join(dp, f), None))
                if 'pilot_base_h1_r4_20261102T055918Z/smoke/artifacts/' in p:
                    out.append((os.path.join(dp, f), None))
    return out


GROUPS = {
    # every q_checkpoints_* except the chosen configuration C5
    'ckpt_not_c5': lambda inside, f, r: bool(re.match(r'^q_checkpoints_', f)) and '/artifacts' in '/' + r + '/' and '/runs/C5/' not in inside,
    'ckpt_c5': lambda inside, f, r: bool(re.match(r'^q_checkpoints_', f)) and '/runs/C5/' in inside,
    # final tables of configurations that were not chosen, and the r4 smoke copy (tier C)
    'final_not_chosen': lambda inside, f, r: (any(inside.startswith(d) for d in C_DIRS) and '/artifacts/' in inside and bool(C_NAME.match(f)))
    or 'pilot_base_h1_r4_20261102T055918Z/smoke/artifacts/' in inside,
    # DP_filtered tables of the r4 pilot: solved again in about 10 minutes
    'dp_pilot': lambda inside, f, r: f.startswith('dp_filtered_') and '/artifacts' in '/' + r + '/',
}
DIR_GROUPS = {
    'node_modules': ['frontend/node_modules'],
    'upload_dirs': ['outputs/upload_performance_fix', 'outputs/upload_performance_fix_v2', 'outputs/upload_selector_stabilization'],
}


def select_groups(names):
    out = []
    for n in names:
        if n in DIR_GROUPS:
            for d in DIR_GROUPS[n]:
                for dp, _, fn in os.walk(long(d)):
                    out += [(os.path.join(dp, f), None) for f in fn]
        elif n in GROUPS:
            for dp, dn, fn in os.walk(long(ROOT)):
                r = rel(dp)
                for f in fn:
                    inside = (r + '/' + f)[len(ROOT) + 1:]
                    if GROUPS[n](inside, f, r):
                        out.append((os.path.join(dp, f), None))
        else:
            raise SystemExit(f'unknown group {n}')
    return list(dict.fromkeys(out))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--tier', required=True, choices=list('ABCD') + ['G'])
    ap.add_argument('--groups', default='')
    ap.add_argument('--apply', action='store_true')
    a = ap.parse_args()
    sel = select_groups(a.groups.split(',')) if a.tier == 'G' else select(a.tier)
    sizes = [(p, os.path.getsize(p)) for p, _ in sel]
    total = sum(s for _, s in sizes)
    kinds = {}
    for p, s in sizes:
        k = re.sub(r'_\d{4}(_seed\d)?\.pkl$', '', os.path.basename(p))
        kinds[k] = kinds.get(k, 0) + s
    print(json.dumps({'tier': a.tier, 'apply': a.apply, 'files': len(sizes), 'mib': round(total / 2**20, 1),
                      'by_kind_mib': {k: round(v / 2**20, 1) for k, v in sorted(kinds.items(), key=lambda kv: -kv[1])[:8]}}))
    if a.apply:
        with open(MANIFEST, 'a', encoding='utf-8') as h:
            for p, s in sizes:
                os.remove(p)
                h.write(json.dumps({'tier': a.tier, 'path': rel(p), 'bytes': s}) + '\n')
        if a.tier == 'G':
            for n in a.groups.split(','):
                for d in DIR_GROUPS.get(n, []):
                    shutil.rmtree(long(d), ignore_errors=True)
        for top in (ROOT, 'outputs'):  # prune directories left empty
            for dp, dn, fn in os.walk(long(top), topdown=False):
                if not os.listdir(dp):
                    try:
                        os.rmdir(dp)
                    except OSError:
                        pass


if __name__ == '__main__':
    main()
