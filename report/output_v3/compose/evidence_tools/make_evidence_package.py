"""Build the RL-ADPath evidence package (v3): copies the git-ignored evidence used by the report, keeping repository-
relative paths, so that the package can be extracted into a clean checkout of commit d333dd2. Read-only on the sources."""
import fnmatch
import hashlib
import os
import re
import shutil
import sys
import zipfile

A1 = r'C:\Users\NguyenNhan\Desktop\A1'
HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.join(A1, 'report', 'RL_ADPath_Evidence_Package_v3')
R3 = 'outputs/review3'

# (repository-relative source, include patterns) — whole folders or single files
ITEMS = [
    # original C5 study (V4 plan, task plan, statistics plan, source lock, 615 locked result rows)
    (f'{R3}/rl_goal_a_v4_completion_v1/FULL_PLAN_V4.json', None),
    (f'{R3}/rl_goal_a_v4_completion_v1/FULL_PLAN_V4.sha256', None),
    (f'{R3}/rl_goal_a_v4_completion_v1/PRE_REGISTERED_STATISTICS.md', None),
    (f'{R3}/rl_goal_a_v4_completion_v1/SOURCE_LOCK_V4.json', None),
    (f'{R3}/rl_goal_a_v4_completion_v1/SOURCE_LOCK_V4.sha256', None),
    (f'{R3}/rl_goal_a_v4_completion_v1/codex_patch/TASK_PLAN_V4.json', None),
    (f'{R3}/rl_goal_a_v4_completion_v1/codex_patch/TASK_SELECTION_PLAN_V4.json', None),
    (f'{R3}/rl_goal_a_v4_completion_v1/codex_patch/EXPERIMENT_PROTOCOL_V4.md', None),
    (f'{R3}/rl_goal_a_v4_completion_v1/codex_patch/RISK_MODEL_V4.md', None),
    (f'{R3}/rl_goal_a_v4_completion_v1/codex_patch/TOPOLOGY_AMENDMENT.md', None),
    (f'{R3}/rl_goal_a_v4_completion_v1/codex_patch/SHA256SUMS.json', None),
    (f'{R3}/rl_goal_a_v4_completion_v1/full_runs_v4/RUN_SUMMARY.json', None),
    (f'{R3}/rl_goal_a_v4_completion_v1/full_runs_v4/rows', ['*.json']),
    # reproduction plan of the technical-closure round and the development rounds (Appendix B)
    (f'{R3}/rl_goal_a_v4_final_technical_closure_v1/REPRODUCTION_PLAN.json', None),
    (f'{R3}/rl_goal_a_v4_final_technical_closure_v1/PREREGISTERED_PLAN.json', None),
    (f'{R3}/rl_goal_a_v4_final_technical_closure_v1/PREREGISTERED_PLAN.sha256', None),
    (f'{R3}/rl_goal_a_v4_final_technical_closure_v1/DEVELOPMENT_PLAN.json', None),
    (f'{R3}/rl_goal_a_v4_final_technical_closure_v1/DEVELOPMENT_RESULTS.csv', None),
    (f'{R3}/rl_goal_a_v4_final_technical_closure_v1/ROOT_CAUSE_REPORT.md', None),
    (f'{R3}/rl_goal_a_v4_k4_hybrid_v1/PREREGISTERED_PLAN.json', None),
    (f'{R3}/rl_goal_a_v4_k4_hybrid_v1/PREREGISTERED_PLAN.sha256', None),
    (f'{R3}/rl_goal_a_v4_k4_hybrid_v1/DEVELOPMENT_RESULTS.csv', None),
    (f'{R3}/rl_goal_a_v4_k4_hybrid_v1/DEVELOPMENT_SELECTION.json', None),
    (f'{R3}/rl_goal_a_v4_k4_hybrid_v1/DEVELOPMENT_TASK_LOCK.csv', None),
    (f'{R3}/rl_goal_a_v4_k4_hybrid_v1/OOS_RESULTS.csv', None),
    (f'{R3}/rl_goal_a_v4_t2_staged_v1/PREREGISTERED_PLAN.json', None),
    (f'{R3}/rl_goal_a_v4_t2_staged_v1/PREREGISTERED_PLAN.sha256', None),
    (f'{R3}/rl_goal_a_v4_t2_staged_v1/DEVELOPMENT_RESULTS.csv', None),
    (f'{R3}/rl_goal_a_v4_t2_staged_v1/DEVELOPMENT_SELECTION.json', None),
    (f'{R3}/rl_goal_a_v4_t2_staged_v1/DEVELOPMENT_TASK_LOCK.csv', None),
    (f'{R3}/rl_goal_a_v4_t2_staged_v1/OOS_RESULTS.csv', None),
    (f'{R3}/rl_goal_a_v4_t2_staged_v1/CONTROL_EVIDENCE_LOCK.json', None),
    (f'{R3}/rl_goal_a_v4_t2_staged_v1/T2_DESIGN.md', None),
    # Demo-readiness check (plan, result, scripts)
    (f'{R3}/rl_goal_a_v4_t2_demo_readiness_v1', ['*.json', '*.sha256', '*.py', 'plan_locked_at.txt']),
    # plan read by the sensitivity scripts
    (f'{R3}/rl_goal_a_v4_learning_repro_v1/PLAN.json', None),
    (f'{R3}/rl_goal_a_v4_learning_repro_v1/PLAN.sha256', None),
    # 2026-11-14: full C5 re-run, choke recomputation, sensitivity re-runs, audits
    (f'{R3}/v4_full_rerun_20261114', ['*.py', '*.json', '*.jsonl', '*.csv', '*.md', '*.sha256']),
    # 2026-11-14: T2 on the 615 registered identities
    (f'{R3}/v4_t2_registered_tasks_20261114', ['*.py', '*.json', '*.jsonl', '*.csv', '*.md', '*.sha256']),
]
SECRET = re.compile(r'(?i)(password|passwd|secret|api[_-]?key|token|bearer |BEGIN [A-Z ]*PRIVATE KEY)')


def copy_item(src_rel, pats, files):
    src = os.path.join(A1, src_rel)
    if os.path.isfile(src):
        cands = [src_rel]
    elif os.path.isdir(src):
        cands = []
        for d, _, fs in os.walk(src):
            for f in fs:
                if any(fnmatch.fnmatch(f, p) for p in pats):
                    cands.append(os.path.relpath(os.path.join(d, f), A1).replace(os.sep, '/'))
    else:
        sys.exit(f'missing source: {src_rel}')
    for rel in cands:
        dst = os.path.join(PKG, rel)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copy2(os.path.join(A1, rel), dst)
        files.append(rel)


def sha(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()


def main():
    refresh = '--refresh' in sys.argv
    if os.path.exists(PKG) and not refresh:
        sys.exit(f'{PKG} exists; use --refresh to re-copy the sources and rebuild README, sums and zip in place')
    files = []
    for src, pats in ITEMS:
        copy_item(src, pats, files)
    os.makedirs(os.path.join(PKG, 'tools'), exist_ok=True)
    for f in ('verify_report_numbers.py',):
        shutil.copy2(os.path.join(HERE, f), os.path.join(PKG, 'tools', f)); files.append('tools/' + f)
    shutil.copy2(os.path.join(HERE, 'README_PACKAGE.md'), os.path.join(PKG, 'README.md')); files.append('README.md')
    # secret scan of all text files (report only; nothing is altered)
    hits = []
    for rel in files:
        p = os.path.join(PKG, rel)
        if os.path.getsize(p) > 50_000_000:
            continue
        try:
            txt = open(p, encoding='utf-8').read()
        except UnicodeDecodeError:
            continue
        for m in SECRET.finditer(txt):
            hits.append((rel, txt[max(0, m.start() - 40):m.end() + 40].replace('\n', ' ')))
    with open(os.path.join(PKG, 'SECRET_SCAN.txt'), 'w', encoding='utf-8') as f:
        f.write(f'Pattern: {SECRET.pattern}\nFiles scanned: {len(files)}\nMatches: {len(hits)}\n')
        for rel, ctx in hits:
            f.write(f'{rel}: ...{ctx}...\n')
    files.append('SECRET_SCAN.txt')
    with open(os.path.join(PKG, 'SHA256SUMS.txt'), 'w', encoding='utf-8', newline='\n') as f:
        for rel in sorted(files):
            f.write(f'{sha(os.path.join(PKG, rel))}  {rel}\n')
    z = PKG + '.zip'
    with zipfile.ZipFile(z, 'w', zipfile.ZIP_DEFLATED) as zf:
        for rel in sorted(files) + ['SHA256SUMS.txt']:
            zf.write(os.path.join(PKG, rel), 'RL_ADPath_Evidence_Package_v3/' + rel)
    size = sum(os.path.getsize(os.path.join(PKG, r)) for r in files)
    print(f'files {len(files) + 1}, bytes {size}, secret-pattern matches {len(hits)}, zip {os.path.getsize(z)} bytes, zip sha256 {sha(z)}')


if __name__ == '__main__':
    main()
