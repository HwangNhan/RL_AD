"""Writes GOAL_FIXTURE_RESULTS.json from the twelve hand-built fixtures of tests/test_goal_domain_admin_v1.py. Trains nothing.

    python scripts/r3_probes/proposal_goal_fixtures.py
"""
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / 'src'), str(ROOT / 'tests')]
import test_goal_domain_admin_v1 as t  # noqa: E402


def main():
    records = []
    for fixture in t.FIXTURES:
        rec = fixture()
        rec['observed'] = t.observed(rec)
        rec['pass'] = rec['observed'] == rec['expected']
        records.append(rec)
    out = {'goal_mode': t.ga.GOAL_MODE, 'semantics_version': t.ga.SEMANTICS_VERSION, 'expected_values': 'written by hand in each fixture, never computed by the predicate',
           'passed': sum(r['pass'] for r in records), 'total': len(records), 'fixtures': records}
    path = ROOT / 'outputs/review3/proposal_alignment_final_v1/GOAL_FIXTURE_RESULTS.json'
    path.write_text(json.dumps(out, indent=1, ensure_ascii=False, default=str), encoding='utf-8')
    print(out['passed'], '/', out['total'])


if __name__ == '__main__':
    main()
