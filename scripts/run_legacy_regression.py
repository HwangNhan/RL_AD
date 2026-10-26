"""Run unchanged historical tests/data with current backend source in an external workspace."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import zipfile

ROOT=Path(__file__).resolve().parents[1]


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-dir',required=True,type=Path,help='New, short path outside this repository (Windows path limits apply)')
    parser.add_argument('--generated-fixtures',action='store_true',help='Overlay migrated test setup and remove archived synthetic input files before testing')
    args=parser.parse_args();target=args.output_dir.resolve()
    if target==ROOT or ROOT in target.parents:raise ValueError('Legacy regression must stay outside the active workspace')
    index=json.loads((ROOT/'docs/WORKSPACE_ARCHIVE_INDEX.json').read_text())
    archive=Path(index['archive']['archive'])
    with archive.open('rb') as stream:actual=hashlib.file_digest(stream,'sha256').hexdigest()
    if actual!=index['archive']['sha256']:raise ValueError('Historical archive checksum mismatch')
    target.mkdir(parents=True,exist_ok=False)
    with zipfile.ZipFile(archive) as z:
        for item in z.infolist():
            relative=Path(item.filename)
            if relative.is_absolute() or '..' in relative.parts:raise ValueError('Unsafe archive member')
            if item.filename.startswith('outputs/') and not item.filename.startswith('outputs/A1/source_audit/'):continue
            if item.filename.startswith(('validation_20261018/','validation_security_20261018/')):continue
            destination=('\\\\?\\'+str(target)) if os.name=='nt' else target
            z.extract(item,destination)
    # Keep archived tests/configs/data/golden intact; exercise the current implementation.
    for name in ('src','scripts'):
        shutil.copytree(ROOT/name,target/name,dirs_exist_ok=True,ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
    shutil.copyfile(ROOT/'run_pipeline.py',target/'run_pipeline.py')
    if args.generated_fixtures:
        for name in ('synthetic_inputs.py','test_rl_metrics.py','test_cli_integration.py','test_phase01_layers.py',
                     'test_baseline_golden.py','test_experiment_readiness.py','test_a3_intake.py',
                     'test_ui_export.py','test_api_research.py','test_package_modes.py','test_kap_dataset.py'):
            shutil.copyfile(ROOT/'tests'/name,target/'tests'/name)
        for relative in ('datasets/ToyGraph','datasets/fixtures'):
            path=(target/relative).resolve()
            if target not in path.parents or path.is_symlink():raise ValueError('Unsafe removal target')
            if path.exists():shutil.rmtree(path)
        for relative in ('configs/datasets/toy.yaml','configs/datasets/mock_negative.yaml',
                         'configs/datasets/synthetic_stealth.yaml','configs/scenarios/toy.yaml',
                         'configs/scenarios/synthetic_stealth.yaml','configs/risk/synthetic_stealth.yaml'):
            (target/relative).unlink(missing_ok=True)
    command=[sys.executable,'-m','pytest','-q','--basetemp=.pytest_legacy_regression']
    env={**os.environ,'RLADPATH_HISTORICAL_ARCHIVE':str(archive),'PYTHONDONTWRITEBYTECODE':'1','PYTHONIOENCODING':'utf-8'}
    with (target/'legacy_regression.log').open('w',encoding='utf-8') as log:
        result=subprocess.run(command,cwd=target,stdout=log,stderr=subprocess.STDOUT,env=env)
    (target/'legacy_regression_receipt.json').write_text(json.dumps({'archive':str(archive),'archive_sha256':actual,
        'current_backend_source':str(ROOT),'unchanged_archived_tests':not args.generated_fixtures,'generated_fixture_test_setup':args.generated_fixtures,'command':command,'exit_code':result.returncode},indent=2))
    print('Historical regression exit:',result.returncode,'log:',target/'legacy_regression.log')
    return result.returncode


if __name__=='__main__':raise SystemExit(main())
