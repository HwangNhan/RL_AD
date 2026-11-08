"""Run the explicitly enumerated V3/V4 code-patch regression gate."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[1]
MODULES=(
 'test_goal_a_v3_integration.py','test_goal_a_v3_memory.py','test_goal_a_v3_predicate.py',
 'test_goal_a_v3_reachability.py','test_goal_a_v3_semantics.py','test_goal_a_v3_stop_slicing.py',
 'test_goal_a_v3_witness_replay.py','test_rl_goal_a_v3_runner.py','test_rl_goal_a_v3_worker_observability.py',
 'test_goal_a_v4_analysis.py','test_goal_a_v4_builder_v2.py','test_goal_a_v4_gpo.py',
 'test_goal_a_v4_job_cache.py','test_goal_a_v4_kerberoast.py','test_goal_a_v4_mdp.py',
 'test_goal_a_v4_registered_tasks.py','test_goal_a_v4_research_runner.py','test_goal_a_v4_sharphound_parity.py',
 'test_goal_a_v4_sharphound_topology.py','test_goal_a_v4_slice.py','test_goal_a_v4_spn_facts.py',
 'test_goal_a_v4_task_profiles.py','test_goal_a_v4_topology_ingest.py','test_goal_a_v4_upload_api.py',
 'test_goal_a_v4_upload_intake.py','test_goal_a_v4_worker.py',
)


def verify_protected():
    path=ROOT/'outputs/review3/rl_goal_a_v4_completion_v1/codex_patch/integrity_before_codex.json'
    expected=json.loads(path.read_text(encoding='utf8'))['locked']
    mismatches=[]
    for rel,digest in expected.items():
        target=ROOT/rel
        actual=hashlib.sha256(target.read_bytes()).hexdigest() if target.is_file() else None
        if actual!=digest:mismatches.append(rel)
    if mismatches:raise RuntimeError('protected files changed: '+', '.join(mismatches))


def main():
    verify_protected()
    missing=[name for name in MODULES if not (ROOT/'tests'/name).is_file()]
    if missing:raise RuntimeError('missing release test modules: '+', '.join(missing))
    temporary=tempfile.mkdtemp(prefix='rl_goal_a_v4_release_')
    env=os.environ.copy();env['PYTHONDONTWRITEBYTECODE']='1';env['PYTHONIOENCODING']='utf-8'
    command=[sys.executable,'-m','pytest','-q','-p','no:cacheprovider',f'--basetemp={temporary}',
             *(str(ROOT/'tests'/name) for name in MODULES)]
    result=subprocess.run(command,cwd=ROOT,env=env,check=False)
    verify_protected()
    return result.returncode


if __name__=='__main__':raise SystemExit(main())
