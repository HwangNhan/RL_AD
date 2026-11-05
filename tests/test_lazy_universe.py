"""GD9: the candidate universe at ~1 500 nodes is lazy -- counts, fingerprint and an id-ordered, indexable stream of pairs -- instead of an
E x T list of dicts, and a shared structural index orders it without a traversal per pair. Eager and lazy universes describe the same pairs."""
import random
import tracemalloc

import networkx as nx
import pytest

from rladpath.actions.action_model import build_action_candidates
from rladpath.experiment_v2 import candidate_universe as cu
from rladpath.experiment_v2 import lazy_universe as lu
from rladpath.experiment_v2.scale_fixture import synthetic_graph
from test_candidate_universe import many_users_graph
from test_task_scope import DA, DOMAIN, ENTRY, HOP, OPS, WIN, lab_graph


def test_the_lazy_universe_describes_exactly_the_pairs_of_the_eager_one_in_the_same_order():
    for graph, actions in (lab_graph(), many_users_graph(25)):
        eager, lazy = cu.build_universe(graph, actions), lu.build_lazy_universe(graph, actions)
        assert [p['digest'] for p in lazy.iter_pairs()] == [p['digest'] for p in eager['pairs']]
        assert len(lazy) == len(eager['pairs']) and lazy.counts == eager['counts'] and lazy.pair_exclusions == eager['pair_exclusions']
        assert lazy.excluded_entries == eager['excluded_entries'] and lazy.excluded_targets == eager['excluded_targets']
        assert all(lazy.pair_at(i) == p for i, p in enumerate(eager['pairs']))


def test_no_pair_is_dropped_and_the_count_is_the_product_minus_the_equal_pairs():
    graph, actions = many_users_graph(40)
    lazy = lu.build_lazy_universe(graph, actions)
    assert len(lazy) == lazy.counts['entries_eligible'] * lazy.counts['targets_selectable'] - lazy.pair_exclusions['entry_equals_target']
    assert sum(1 for _ in lazy.iter_pairs()) == len(lazy)
    with pytest.raises(IndexError):
        lazy.pair_at(len(lazy))


def test_the_lazy_object_keeps_no_per_pair_collection():
    graph, actions = many_users_graph(60)
    lazy = lu.build_lazy_universe(graph, actions)
    sizes = [len(v) for v in vars(lazy).values() if hasattr(v, '__len__') and not isinstance(v, str)]
    assert max(sizes) < len(lazy), 'a collection with one item per pair was materialised'


def test_the_fingerprint_is_deterministic_name_free_and_changes_with_the_pair_set():
    graph, actions = lab_graph()
    first = lu.build_lazy_universe(graph, actions).fingerprint
    assert first == lu.build_lazy_universe(graph, actions).fingerprint
    renamed, _ = lab_graph(**{ENTRY: {'name': 'DOMAIN ADMINS@TIER0'}, WIN: {'name': 'administrator'}, OPS: {'name': 'Tier0 Admins'}})
    assert lu.build_lazy_universe(renamed, build_action_candidates(renamed)).fingerprint == first
    shuffled = nx.MultiDiGraph(**graph.graph)
    nodes = list(graph.nodes(data=True))
    random.Random(4).shuffle(nodes)
    shuffled.add_nodes_from(nodes)
    shuffled.add_edges_from((u, v, d) for u, v, d in graph.edges(data=True))
    assert lu.build_lazy_universe(shuffled, build_action_candidates(shuffled)).fingerprint == first
    graph.add_edge(WIN, DA, relation='ACLCapability', rights='GenericAll')
    assert lu.build_lazy_universe(graph, build_action_candidates(graph)).fingerprint != first


def test_the_structural_order_is_a_deterministic_permutation_with_the_closest_pairs_first():
    graph, actions = many_users_graph(30)
    lazy = lu.build_lazy_universe(graph, actions)
    index = lazy.structural_index(10)
    order = list(index.order)
    assert sorted(order) == list(range(len(lazy))) and order == list(lu.build_lazy_universe(graph, actions).structural_index(10).order)
    distances = [index.distance(i) for i in order]
    finite = [d for d in distances if d is not None]
    assert finite == sorted(finite) and distances[:len(finite)] == finite, 'pairs with no lower bound must come after every pair that has one'


def test_the_structural_order_ignores_display_names():
    graph, actions = lab_graph()
    base = list(lu.build_lazy_universe(graph, actions).structural_index(10).order)
    renamed, _ = lab_graph(**{ENTRY: {'name': 'zzz'}, DA: {'name': 'aaa'}, OPS: {'name': 'ADMIN'}})
    assert list(lu.build_lazy_universe(renamed, build_action_candidates(renamed)).structural_index(10).order) == base


def test_a_1500_node_graph_builds_lazily_within_bounded_memory():
    graph, actions = synthetic_graph(1500)
    assert 1400 <= graph.number_of_nodes() <= 1600
    tracemalloc.start()
    lazy = lu.build_lazy_universe(graph, actions)
    index = lazy.structural_index(10)
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    assert len(lazy) > 100_000 and len(index.order) == len(lazy)
    assert peak < 400 * 1024 * 1024, f'peak {peak / 2 ** 20:.0f} MiB while indexing {len(lazy)} pairs'
    assert lazy.pair_at(0)['digest'] and lazy.pair_at(len(lazy) - 1)['digest']


def test_the_module_never_reads_a_learned_quantity_or_a_name():
    from pathlib import Path
    source = Path(lu.__file__).read_text(encoding='utf-8').lower()
    for word in ('q_table', 'qtable', 'reward', 'trainer', "get('name')", 'startswith(', '.lower() in'):
        assert word not in source, word
