"""Write the frozen predictor configuration used by the one official test run.

The draft artifact is read, never modified. The result is a new file with status frozen_before_test.
"""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
sys.path.insert(0, str(ROOT))

from rladpath.evaluation import choke_point_sealed as sealed  # noqa: E402
from scripts import run_choke_point_predictor as runner  # noqa: E402

DEFAULT_OUT = ROOT / 'configs/evaluation/choke_point_predictor_frozen_v1.json'
SEALED_FILES = ('src/rladpath/evaluation/choke_point_sealed.py', 'scripts/run_sealed_choke_test.py',
                'scripts/freeze_choke_point_predictor_config.py')
FREEZE_REASON = ('Five development-only weight configurations produced identical metrics; the predeclared default '
                 'weights were retained.')
COMPARISON = {'metric': 'precision_at_1', 'tie_tolerance': 0.10, 'level': 'per_task',
              'note': 'Q-learning is averaged over training seeds inside each task first; tolerance locked before the run.'}


def build(draft_run, relative):
    draft = json.loads((draft_run / 'frozen_config.json').read_text(encoding='utf-8'))
    protocol = json.loads((runner.PROTOCOL_RUN / 'protocol.json').read_text(encoding='utf-8-sig'))
    rel = lambda p: Path(p).resolve().relative_to(ROOT).as_posix()  # noqa: E731
    config = {key: draft[key] for key in ('top_k', 'weights', 'q_learning', 'planners', 'action_context',
                                          'dependency_slice_sha256', 'no_evidence_padding')}
    config.update({
        'status': sealed.FROZEN_STATUS, 'created_at': datetime.now(timezone.utc).isoformat(),
        'freeze_reason': FREEZE_REASON, 'derived_from_draft': rel(draft_run / 'frozen_config.json'),
        'draft_run_manifest_sha256': sealed.sha_file(draft_run / 'run_manifest.json'),
        'horizon': sorted({t['horizon'] for s in ('train', 'development', 'test') for t in protocol[s + '_tasks']}),
        'candidate_schema_version': json.loads(
            (draft_run / 'run_manifest.json').read_text(encoding='utf-8'))['versions']['prediction_schema'],
        'candidate_normalizer': 'rladpath.evaluation.choke_point_ground_truth._step_dependencies / canonical identity',
        'primary_methods': list(sealed.MAIN_METHODS),
        'diagnostic_only': ['q_learning_exploratory', 'bfs_k3', 'dijkstra_k3'],
        'dijkstra_cost_status': 'modeled_assumption',
        'dijkstra_sensitivity': 'four cost profiles on train/development gave identical development metrics',
        'comparison': COMPARISON,
        'locked_test_task_ids': [t['task_id'] for t in protocol['test_tasks']],
        'hashes': {rel(runner.PROTOCOL_RUN / 'protocol.json'): sealed.sha_file(runner.PROTOCOL_RUN / 'protocol.json'),
                   rel(runner.REQUALIFICATION / 'summary.json'): sealed.sha_file(runner.REQUALIFICATION / 'summary.json'),
                   rel(runner.AMENDMENT): sealed.sha_file(runner.AMENDMENT),
                   rel(runner.CONTRACT): sealed.sha_file(runner.CONTRACT)},
        'source_fingerprints': {f: sealed.sha_file(ROOT / f) for f in (*runner.SOURCE_FILES, *SEALED_FILES)}})
    config['config_sha256'] = sealed.canonical_hash(config)
    return config


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument('--draft-run', type=Path, required=True)
    parser.add_argument('--out', type=Path, default=DEFAULT_OUT)
    args = parser.parse_args(argv)
    args.draft_run = args.draft_run.resolve()
    if args.out.exists():
        raise SystemExit(f'{args.out} already exists; a frozen config is never overwritten')
    config = build(args.draft_run, args.out)
    args.out.write_text(json.dumps(config, indent=2), encoding='utf-8')
    print(args.out, sealed.sha_file(args.out), config['config_sha256'])


if __name__ == '__main__':
    main()
