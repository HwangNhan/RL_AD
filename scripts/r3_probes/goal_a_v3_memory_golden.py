"""Record deterministic before/after fixture outcomes without saving Q tables."""
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / 'src'), str(ROOT / 'scripts'), str(ROOT / 'tests')]
from rladpath.env.goal_a_v3 import baselines, choke, exact, training  # noqa: E402
from rladpath.env.goal_a_v3.model import remove_edges  # noqa: E402
from rladpath.env.goal_a_v3.reachability import bounded_shortest_distance, structural_closure  # noqa: E402
from rladpath.training.grounded_telemetry_v2 import q_sha256  # noqa: E402
from rl_goal_a_v3_runner import policy_for_q  # noqa: E402
from test_goal_a_v3_stop_slicing import environments  # noqa: E402
from test_goal_a_v3_integration import HP  # noqa: E402


def main(label):
    if label not in ('before', 'after', 'after_closure'):
        raise ValueError('expected before, after or after_closure')
    env, sliced = environments()
    if label.startswith('after'):
        from rl_goal_a_v3_memory import structural_closure_bounded_cache
        structural = structural_closure_bounded_cache(env.base_env)
    else:
        structural = structural_closure(env.base_env)
    distance = bounded_shortest_distance(env.base_env, env.max_steps)[0]
    dp = exact.solve(env)
    dijkstra = baselines.shortest_path(env)
    greedy = baselines.Greedy(env)
    q, _ = training.train(env, 7, HP, 100)
    choice = policy_for_q(env, q)
    evaluated = exact.evaluate(env, choice)
    occupancy = choke.exact_policy_occupancy(env, choice)
    ranking, padding = choke.rank_edges(env, occupancy['edge_attempt_occupancy'], 3)
    after = exact.solve(remove_edges(env, ranking))
    scalar = lambda result: {k: v for k, v in result.items() if k not in ('stats', 'choose')}  # noqa: E731
    record = {'actions': sorted(env.actions_dict), 'manifest_sha256': env.manifest_sha256,
              'structural_reachable': structural.reachable, 'witness_actions': structural.witness_actions,
              'distance': distance, 'horizon': env.max_steps, 'dp': scalar(dp),
              'slice_dp': scalar(exact.solve(sliced)), 'dijkstra': dijkstra,
              'greedy_initial': greedy(env.initial_state()), 'q_sha256': q_sha256(q),
              'q_evaluation': scalar(evaluated), 'occupancy': occupancy,
              'ranking': ranking, 'padding': padding, 'remediation_dp': scalar(after)}
    path = ROOT / f'outputs/review3/rl_goal_a_v3_memory/GOLDEN_{label.upper()}.json'
    with path.open('x', encoding='utf-8') as stream:
        json.dump(record, stream, sort_keys=True, indent=2)
        stream.write('\n')
    print('GOLDEN_WRITTEN', path)


if __name__ == '__main__':
    main(sys.argv[1])
