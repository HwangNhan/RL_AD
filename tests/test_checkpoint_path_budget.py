"""GD10 invariant found by the live acceptance run (stated in general terms, reproduced on synthetic data):

    Every checkpoint file of a run must fit the operating system's path limit wherever the run directory is, for any candidate digest.

The first live run stopped with `checkpoint_write_failed` because a candidate directory was named by its full 64-hex digest and the path of one temporary
checkpoint file reached 260 characters (the Windows limit) under a perfectly ordinary run directory. The system reported it honestly as a resource error (no
verdict was written), but a general-purpose pipeline must not depend on how deep the run directory happens to be. These tests use 64-hex digests, a padded run
directory, three different survey shapes and a renamed variant; none of them names a dataset.
"""
import hashlib
from pathlib import Path

import pytest

from rladpath.experiment_v2 import fixtures_v22 as fx
from test_auto_exhaustive_continuous import PROFILE, TASK, pair, universe_of
from test_resumable_gate import CFG, P_MAX, TABLE
from test_resumable_routes import merge_graph
from test_survey_full_analysis import SMALL, survey
from test_windowed_survey import case as windowed_case, survey as windowed_survey

LIMIT = 259          # characters usable on Windows (MAX_PATH = 260 including the terminator)


def sha_pairs(pairs):
    return [{**p, 'digest': hashlib.sha256(f'candidate-{p["digest"]}'.encode()).hexdigest()} for p in pairs]


def padded(tmp_path, total):
    """A run directory whose own absolute path is exactly `total` characters long."""
    base = str(tmp_path)
    parts = []
    while len(base) + sum(len(x) + 1 for x in parts) < total - 1:
        parts.append('p' * min(40, total - 1 - len(base) - sum(len(x) + 1 for x in parts) - 1) or 'p')
    directory = Path(base).joinpath(*parts)
    directory.mkdir(parents=True, exist_ok=True)
    return directory


def longest(directory):
    return max((len(str(p)) for p in Path(directory).rglob('*') if p.is_file()), default=0)


def run_clean(result):
    assert result['status'] == 'complete', (result['status'], result.get('stop_reason'), result.get('resource_error'))
    assert result['resource_error'] is None


@pytest.mark.parametrize('total', [150, 160, 170])
def test_a_full_analysis_survey_stays_inside_the_path_limit_for_64_hex_digests(tmp_path, total):
    graph, actions, _, _ = merge_graph()
    pairs = sha_pairs([pair(0, 'A', 'T'), pair(1, 'E', 'B1'), pair(2, 'A', 'C')])
    directory = padded(tmp_path, total)
    run_clean(survey(directory, graph, actions, pairs).run())
    assert longest(directory) <= LIMIT, longest(directory)


def test_the_gate_and_choke_subtasks_stay_inside_the_path_limit(tmp_path):
    f = fx.alert_switch()
    pairs = sha_pairs([{**pair(0, f['entry'], f['target'], f['horizon'])}])
    directory = padded(tmp_path, 160)
    result = survey(directory, f['graph'], f['actions'], pairs, gate_context={'cfg': CFG, 'table': TABLE, 'p_max': P_MAX, 'dataset_id': 'x'}).run()
    run_clean(result)
    assert longest(directory) <= LIMIT, longest(directory)
    assert result['coverage']['subtasks']['adaptive_gate'] == 1 and result['coverage']['subtasks']['choke_points'] == 1


def test_a_windowed_survey_with_its_extra_directory_levels_stays_inside_the_path_limit(tmp_path):
    graph, actions, lazy = windowed_case()
    directory = padded(tmp_path, 145)
    result = windowed_survey(directory, graph, actions, lazy, []).run()
    run_clean(result)
    assert longest(directory) <= LIMIT, longest(directory)


def test_renaming_every_node_changes_neither_the_layout_nor_the_outcome(tmp_path):
    graph, actions, _, _ = merge_graph()
    pairs = sha_pairs([pair(0, 'A', 'T'), pair(1, 'E', 'B1'), pair(2, 'A', 'C')])
    first = padded(tmp_path / 'one', 160)
    second = padded(tmp_path / 'two', 160)
    a = survey(first, graph, actions, pairs).run()
    for node in graph.nodes:
        graph.nodes[node]['name'] = 'DOMAIN ADMINS@RENAMED' if node == 'T' else f'user-{hash(node) % 97}'
    b = survey(second, graph, actions, pairs).run()
    layout = lambda d: sorted(str(p.relative_to(d)) for p in Path(d).rglob('*') if p.is_file())  # noqa: E731
    assert layout(first) == layout(second)
    assert a['coverage']['subtasks'] == b['coverage']['subtasks'] and a['coverage']['complete_reachable'] == b['coverage']['complete_reachable']


def test_two_candidates_whose_short_ids_collide_are_refused_instead_of_sharing_a_directory(tmp_path):
    from rladpath.experiment_v2 import auto_exhaustive as ex
    graph, actions, _, _ = merge_graph()
    a, b = pair(0, 'A', 'T'), pair(1, 'A', 'C')
    a['digest'], b['digest'] = 'a' * 24 + '1' * 40, 'a' * 24 + '2' * 40
    factory = ex.default_search_factory(graph, actions, TASK, analysis=True)
    runner = ex.ExhaustiveSurvey(graph, actions, SMALL, universe=universe_of([a, b]), gate=None, budgets={'max_states_per_pair': 1}, search_factory=factory,
                                 prescreen_fn=lambda c: {'prescreen_status': 'found', 'bounded_path_count': 1, 'shared_branching_actions': 0,
                                                         'dependency_slice_size': 1, 'topology_score': 1.0, 'lower_bound_distance': 1}, workdir=tmp_path, persist=True)
    with pytest.raises(ValueError, match='short id'):
        runner.run()
