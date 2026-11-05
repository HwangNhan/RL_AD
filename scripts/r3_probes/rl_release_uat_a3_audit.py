"""rl_release_uat_v1 section 2: READ-ONLY keyword index of A3 references, one category per file. Writes release_uat_v1/a3_audit_index.json.

Rules run top-down; the first match wins. Nothing is moved or deleted here.
"""
from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'outputs/review3/rl_final_integration_v1/release_uat_v1'
KEYWORDS = re.compile(r'\bA3\b|a3_|A3_|a3-(?!capabilities|domain)|A3_CHOKEPOINT|A3_REAL|a1_results|ACL Abuse|acl_abuse|Kerberoast demo')
ACTION_MODEL = re.compile(r'a3-(capabilities|domain)')
SCAN = ['src', 'frontend/src', 'frontend/integration', 'frontend/public', 'tests', 'scripts', 'configs', 'schemas', 'docs']
SKIP_PARTS = {'__pycache__', 'node_modules', 'dist'}
SUFFIXES = {'.py', '.ts', '.tsx', '.json', '.yaml', '.yml', '.md', '.ps1', '.csv', '.txt'}

ACTIVE_A3_ONLY = {'scripts/rl_final_demo_audit.py', 'scripts/rl_final_demo_run.py', 'frontend/src/test/fixtures/grounded_v2_acl.json'}
GENERIC = ('src/rladpath/actions/', 'src/rladpath/domain/', 'src/rladpath/graph/', 'src/rladpath/data/', 'src/rladpath/env/', 'src/rladpath/risk',
           'src/rladpath/experiment_v2/grounded_', 'src/rladpath/api/grounded_', 'src/rladpath/api/intake.py', 'src/rladpath/model_context.py')
LEGACY_SRC = ('src/rladpath/', 'frontend/src/components/', 'frontend/src/pages/', 'frontend/src/adapters/', 'frontend/src/utils/', 'frontend/public/')
HISTORICAL = ('configs/archive/', 'configs/amendments/', 'docs/')


def classify(rel):
    if rel in ACTIVE_A3_ONLY:
        return 'ACTIVE_A3_ONLY'
    if rel.startswith(HISTORICAL):
        return 'HISTORICAL_EVIDENCE'
    if rel.startswith(GENERIC):
        return 'GENERIC_SHARED'
    if rel.startswith(('tests/', 'frontend/src/test/', 'frontend/integration/', 'configs/scenarios/')):
        return 'LEGACY_V22_DEPENDENCY'
    if rel.startswith(LEGACY_SRC):
        return 'LEGACY_V22_DEPENDENCY'
    if rel.startswith('scripts/'):
        return 'LEGACY_V22_DEPENDENCY' if re.search(r'a3|review2|fix90|manual_stabil|archive_workspace|release', rel) else 'UNCERTAIN'
    return 'UNCERTAIN'


def main():
    rows = []
    for base in SCAN:
        for p in (ROOT / base).rglob('*'):
            if not p.is_file() or p.suffix not in SUFFIXES or SKIP_PARTS & set(p.parts):
                continue
            rel = p.relative_to(ROOT).as_posix()
            try:
                text = p.read_text(encoding='utf-8', errors='replace')
            except OSError:
                continue
            hits = len(KEYWORDS.findall(text))
            if hits or re.search(r'a3_|A3_', p.name):
                rows.append({'path': rel, 'hits': hits, 'action_model_mentions': len(ACTION_MODEL.findall(text)), 'category': classify(rel)})
    rows.sort(key=lambda r: (r['category'], r['path']))
    (OUT / 'a3_audit_index.json').write_text(json.dumps(rows, indent=1), encoding='utf-8')
    print(Counter(r['category'] for r in rows))
    print([r['path'] for r in rows if r['category'] == 'UNCERTAIN'])


if __name__ == '__main__':
    main()
