import json
import subprocess
import sys
from pathlib import Path
import pytest
from snapshot_test_support import make_zip

SCRIPT=Path(__file__).resolve().parents[1]/'scripts/import_snapshot.py'


def run(*args):
    return subprocess.run([sys.executable,str(SCRIPT),*map(str,args)],capture_output=True,text=True)


def test_three_cli_modes_and_read_only_verification(tmp_path):
    source=make_zip(tmp_path/'synthetic source.zip');out=tmp_path/'snapshot with spaces'
    result=run('--stage','A3','--snapshot','acl_abuse','--zip',source,'--verify-only')
    assert result.returncode==0,result.stderr
    assert set(tmp_path.iterdir())=={source}
    assert json.loads(result.stdout)['mode']=='verify_zip'
    result=run('--stage','A3','--snapshot','acl_abuse','--zip',source,'--output',out)
    assert result.returncode==0,result.stderr
    before={str(p):p.read_bytes() for p in out.rglob('*') if p.is_file()}
    result=run('--output',out,'--verify-only');assert result.returncode==0,result.stderr
    assert before=={str(p):p.read_bytes() for p in out.rglob('*') if p.is_file()}
    (out/'json/synthetic_users.json').write_text('{}')
    assert run('--output',out,'--verify-only').returncode!=0


@pytest.mark.parametrize('args',[[],['--stage','A1','--snapshot','baseline','--zip','missing.zip','--verify-only'],
    ['--stage','A3','--snapshot','wrong','--zip','missing.zip','--verify-only'],['--output','missing'],
    ['--zip','missing.zip','--output','missing','--verify-only']])
def test_cli_rejects_invalid_combinations(args):
    assert run(*args).returncode!=0
