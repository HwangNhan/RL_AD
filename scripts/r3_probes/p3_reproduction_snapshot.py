"""P3 reproduction snapshot (before|after): HEAD, branch, git status, SHA of v3 source, spec, dataset, tests, quarantine; python processes.
Reads only, apart from its own JSON file."""
from datetime import datetime
import hashlib, json, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'outputs/review3/rl_goal_a_action_model_v3_final'
V3 = OUT


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def git(*a):
    return subprocess.run(['git', '-c', 'safe.directory=*', *a], cwd=ROOT, capture_output=True, text=True, encoding='utf-8').stdout.strip()


def group(paths):
    return {p.relative_to(ROOT).as_posix(): sha(p) for p in sorted(paths) if p.is_file()}


def main():
    stage = sys.argv[1]
    procs = subprocess.run(['powershell', '-NoProfile', '-Command', "Get-CimInstance Win32_Process -Filter \"Name='python.exe'\" | Select-Object ProcessId,CommandLine | ConvertTo-Json"],
                           capture_output=True, text=True).stdout
    body = {'stage': stage, 'taken': datetime.now().astimezone().isoformat(timespec='seconds'), 'head': git('rev-parse', 'HEAD'), 'branch': git('rev-parse', '--abbrev-ref', 'HEAD'),
            'git_status': git('status', '--short').splitlines(),
            'source_v3': group((ROOT / 'src/rladpath/env/goal_a_v3').glob('*.py')),
            'tests_v3': group([*(ROOT / 'tests').glob('test_goal_a_v3_*.py'), ROOT / 'tests/goal_a_v3_fixtures.py']),
            'spec': group([*V3.glob('*.md'), *V3.glob('*.yaml'), *V3.glob('*.json'), *V3.glob('*.csv'), *(V3 / 'evidence').glob('*')]),
            'dataset': group([ROOT / 'datasets/ad_r3.jsonl', ROOT / 'datasets/ad_r3_params.json']),
            'quarantine': group((V3 / 'quarantine').glob('*')),
            'python_processes': procs.strip()}
    (OUT / f'p3_reproduction_integrity_{stage}.json').write_text(json.dumps(body, indent=1), encoding='utf-8')
    print(stage, body['head'][:8], body['branch'], len(body['source_v3']), 'src', len(body['tests_v3']), 'tests', len(body['spec']), 'spec')


if __name__ == '__main__':
    main()
