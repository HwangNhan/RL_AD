"""SHA-256 snapshot for proposal_alignment_final_v1. Reads only, apart from writing its own JSON file.

    python scripts/r3_probes/proposal_alignment_integrity.py before|after
"""
from datetime import datetime, timezone
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import rl_final_integrity as base  # noqa: E402

ROOT = base.ROOT
OUT = ROOT / 'outputs/review3/proposal_alignment_final_v1'
# Goal B evidence of the previous stage is protected too: the rows, the official files and the plan.
FOLDERS = [*base.FOLDERS, 'outputs/review3/rl_final_completion_v1']
FILES = [*base.FILES, 'scripts/rl_final_completion_runner.py', 'scripts/rl_final_completion_report.py']


def snapshot():
    out = {}
    for rel in FILES:
        out[rel] = base.sha(ROOT / rel)
    for folder in FOLDERS:
        for path in sorted((ROOT / folder).rglob('*')):
            if path.is_file() and not path.is_symlink() and not path.name.startswith('~$'):
                out[path.relative_to(ROOT).as_posix()] = base.sha(path)
    return out


def main():
    stage = sys.argv[1]
    body = {'stage': stage, 'taken': datetime.now(timezone.utc).isoformat(timespec='seconds'), 'head': base.git('rev-parse', 'HEAD').strip(),
            'git_status': base.git('status', '--short').splitlines(), 'files': snapshot()}
    if stage == 'after':
        before = json.loads((OUT / 'integrity_before.json').read_text(encoding='utf-8'))
        changed = sorted(k for k, v in before['files'].items() if body['files'].get(k) != v)
        added = sorted(k for k in body['files'] if k not in before['files'])
        body['comparison'] = {'files_compared': len(before['files']), 'changed_or_missing': changed, 'added': added, 'head_unchanged': before['head'] == body['head']}
        print(json.dumps(body['comparison'], ensure_ascii=False)[:1500])
    (OUT / f'integrity_{stage}.json').write_text(json.dumps(body, indent=1, ensure_ascii=False), encoding='utf-8')
    print(stage, len(body['files']), 'files')


if __name__ == '__main__':
    main()
