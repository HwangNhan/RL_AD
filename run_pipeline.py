"""A1 functional pipeline. Importing this module does not execute commands."""
import argparse
from pathlib import Path
import sys
import yaml

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / 'src'))
from rladpath.pipeline import run
from rladpath.paths import data_root


def main(argv=None):
    parser = argparse.ArgumentParser(description='RL-ADPath A1 preliminary functional validation')
    parser.add_argument('command', choices=['validate', 'build', 'check-scenarios',
                                            'baseline', 'train', 'collect-paths', 'all', 'analyze'])
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument('--dataset-config')
    source.add_argument('--dataset-dir', help='Compatibility mode; requires an existing manifest')
    parser.add_argument('--scenario-file')
    parser.add_argument('--output-dir', help='Override artifact destination, never dataset input')
    parser.add_argument('--exact-output-dir', action='store_true',
                        help='Write one API-owned run directly to --output-dir')
    parser.add_argument('--reward-profile', choices=['R1','RISK_UTILITY_V1','R3_SECURITY_AWARE_V1'], default='R1',
                        help='R3_SECURITY_AWARE_V1 requires analyze and the A3 action model')
    parser.add_argument('--risk-profile-id',
                        choices=['balanced','low_risk_preference','strict_risk_budget'])
    parser.add_argument('--risk-config',help='Reviewed dataset-scoped risk YAML; never default probabilities')
    parser.add_argument('--checkpoint-every',type=int,default=100)
    parser.add_argument('--neo4j-bundle',help='Optional verified bundle.json: read graph from Neo4j HTTP instead of direct JSON')
    parser.add_argument('--neo4j-url',default='http://127.0.0.1:7474')
    parser.add_argument('--neo4j-user',default='neo4j')
    parser.add_argument('--neo4j-database',default='neo4j')
    parser.add_argument('--seed', type=int, default=42)
    parser.add_argument('--episodes', type=int, default=500)
    parser.add_argument('--max-steps', type=int, default=100)
    parser.add_argument('--alpha', type=float, default=0.1)
    parser.add_argument('--gamma', type=float, default=0.9)
    parser.add_argument('--epsilon-start', type=float, default=1.0)
    parser.add_argument('--epsilon-min', type=float, default=0.05)
    parser.add_argument('--epsilon-decay', type=float, default=0.995)
    parser.add_argument('--model-file', help='Saved q_table.json; required for collect-paths')
    parser.add_argument('--seeds', nargs='+', type=int, default=[42,43,44,45,46], help='Analysis seed list')
    parser.add_argument('--cost-config', help='Versioned nonnegative modeled action cost YAML')
    parser.add_argument('--max-states', type=int, default=2000)
    parser.add_argument('--planner-seconds', type=float, default=2)
    parser.add_argument('--training-seconds', type=float, default=20)
    parser.add_argument('--max-paths', type=int, default=25)
    parser.add_argument('--remediation-limit',type=int,default=3)
    parser.add_argument('--path-methods',nargs='+',choices=['survey','bfs','dijkstra','untrained','random','trained'],
                        default=['survey','bfs','dijkstra','untrained','random','trained'])
    parser.add_argument('--exploration-strategy', choices=['type_balanced', 'epsilon_greedy', 'count_based'], default='type_balanced')
    parser.add_argument('--reverse-episode-replay', action=argparse.BooleanOptionalAction, default=True)
    args = parser.parse_args(argv)
    try:
        run(args, data_root())
    except (ValueError, OSError, yaml.YAMLError) as exc:
        print(f'ERROR: {exc}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
