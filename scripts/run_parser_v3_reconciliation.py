"""Generate the parser-v3 reconciliation artifact from the hashed plan. Exactly once; refuses if the output already exists.

Usage: python scripts/run_parser_v3_reconciliation.py           (generate)
       python scripts/run_parser_v3_reconciliation.py --dry-run  (validate the plan and build both graphs; writes nothing)
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))

from rladpath.experiment_v2 import controlled_v22 as controlled  # noqa: E402
from rladpath.experiment_v2 import reconciliation_v3 as rec  # noqa: E402


def main(argv):
    if '--dry-run' in argv:
        plan = rec.validate_plan()
        runner = rec.RealRunner(ROOT, plan)
        registry = controlled.load_registry()
        for group in sorted(plan['groups']):
            runner.prepare(group)
            _, graph, actions = runner.state[group]
            for task in next(g for g in registry['datasets'] if g['group'] == group)['tasks']:
                controlled.check_graph(graph, task)
            print(group, 'nodes', graph.number_of_nodes(), 'edges', graph.number_of_edges(), 'actions', len(actions), runner.inputs[group])
        print('dry run ok; nothing written')
        return 0
    path = rec.generate()
    print(path)
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
