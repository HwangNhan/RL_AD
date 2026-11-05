"""Run existing CLI independently for each seed and summarize real artifacts."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import statistics
import subprocess
import sys
import uuid

ROOT = Path(__file__).resolve().parents[1]


def summarize(rows):
    successful = [row for row in rows if row.get('success') is True]
    lengths = [row['path_length'] for row in successful]
    rewards = [row['total_reward'] for row in rows if row.get('total_reward') is not None]
    stats = lambda values: {'mean': statistics.mean(values) if values else None,
                            'sample_standard_deviation': statistics.stdev(values) if len(values) > 1 else None}
    return {'seeds_attempted': len(rows), 'successful_greedy_evaluations': len(successful),
            'greedy_success_rate': len(successful)/len(rows) if rows else None,
            'successful_path_length': stats(lengths), 'evaluated_reward': stats(rewards),
            'episodes_to_convergence': None,
            'convergence_note': 'Convergence stopping criterion is not measured by the current trainer.',
            'interpretation': 'Training-seed reproducibility on one fixed functional scenario; not superiority or generalization evidence.'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dataset-config', required=True, type=Path)
    parser.add_argument('--scenario-file', required=True, type=Path)
    parser.add_argument('--seeds', nargs='+', type=int, default=[42, 43, 44, 45, 46])
    parser.add_argument('--episodes', type=int, default=500)
    args = parser.parse_args()
    if len(set(args.seeds)) != len(args.seeds) or args.episodes < 1:
        parser.error('Seeds must be distinct and episodes must be positive')
    rows = []
    for seed in args.seeds:
        command = [sys.executable, str(ROOT/'run_pipeline.py'), 'all', '--dataset-config', str(args.dataset_config),
                   '--scenario-file', str(args.scenario_file), '--seed', str(seed), '--episodes', str(args.episodes)]
        result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, encoding='utf-8', errors='replace')
        row = {'seed': seed, 'episodes': args.episodes, 'command': command, 'exit_code': result.returncode,
               'stdout': result.stdout, 'stderr': result.stderr, 'success': None}
        directories = [line.removeprefix('Artifacts: ').strip() for line in result.stdout.splitlines() if line.startswith('Artifacts: ')]
        if directories:
            directory = Path(directories[-1])
            row['artifact_dir'] = str(directory.relative_to(ROOT))
            learned = directory / 'learned_path.json'
            history = directory / 'training_history.json'
            if learned.exists():
                path = json.loads(learned.read_text(encoding='utf-8'))
                row.update({key: path[key] for key in ['success', 'path_length', 'total_reward', 'expected_action_seen', 'optimal_against_shortest_path']})
                row['learned_actions'] = path['actions']
            if history.exists():
                episodes = json.loads(history.read_text(encoding='utf-8'))['items']
                row['training_episode_success_rate'] = sum(e['success'] for e in episodes)/len(episodes)
                row['mean_training_reward'] = statistics.mean(e['episode_return'] for e in episodes)
            row['run_metadata'] = json.loads((directory/'run_metadata.json').read_text(encoding='utf-8'))
        rows.append(row)
        print(f'Seed {seed}: exit_code={result.returncode}, greedy_success={row["success"]}')
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ') + '_' + uuid.uuid4().hex[:8]
    destination = ROOT / 'outputs/A1/multiseed' / stamp / 'results.json'
    destination.parent.mkdir(parents=True, exist_ok=False)
    destination.write_text(json.dumps({'schema_version': 2, 'dataset_config': str(args.dataset_config),
                                       'scenario_file': str(args.scenario_file), 'runs': rows,
                                       'summary': summarize(rows)}, indent=2), encoding='utf-8')
    print(f'Summary: {destination}')
    return 0 if all(row['exit_code'] == 0 for row in rows) else 1


if __name__ == '__main__':
    raise SystemExit(main())
