"""GD10.1 D: checkpoint compaction. Every slice used to add a sealed segment and the segments only ever accumulated (the layer-by-layer frontier is a full snapshot
per slice, so the total grows with the square of the slice count). Compaction folds the committed segments into ONE snapshot segment: the new snapshot is
written first, the head is replaced atomically to point at it, and only then are the folded segments deleted. A crash at any point leaves a head that is valid.
"""
import json

import pytest

from rladpath.experiment_v2 import resumable_routes as rr
from rladpath.experiment_v2 import resumable_search as rs
from test_representative_routes import side_steps
from test_resumable_routes import TASK as ROUTE_TASK
from test_resumable_search import ACTION_MODEL, Crash, env_for, layered

TASK = {'dataset_id': 'DS', 'parser_version': 'p1', 'action_model_version': ACTION_MODEL}


def search(tmp_path, name, **kw):
    graph, actions, entry, target = layered(4, 3, connect_target=False)
    return rs.ResumableSearch(env_for(graph, actions, entry, target, graph.graph['short_horizon']), tmp_path / name, task=TASK, **kw)


def finish(engine, states=3):
    out = engine.run_slice(states, 60)
    while out['status'] == 'paused_for_next_slice':
        out = engine.run_slice(states, 60)
    return out


def size(directory):
    return sum(p.stat().st_size for p in directory.iterdir() if p.is_file() and not p.name.endswith('.tmp'))


def files(directory, prefix):
    return sorted(p.name for p in directory.glob(prefix + '*.json'))


def head_of(directory):
    return rs.read_sealed(directory / 'head.json')[0]


def test_compaction_never_changes_the_outcome(tmp_path):
    plain = finish(search(tmp_path, 'plain', compact_after=10 ** 9))
    compacted = finish(search(tmp_path, 'compacted', compact_after=3))
    for key in ('status', 'cumulative_states', 'cumulative_transitions', 'visited_count', 'route'):
        assert plain[key] == compacted[key], key


def test_the_disk_growth_is_much_smaller_with_compaction(tmp_path):
    plain, compacted = search(tmp_path, 'plain', compact_after=10 ** 9), search(tmp_path, 'compacted', compact_after=4)
    for engine in (plain, compacted):
        for _ in range(40):
            if engine.run_slice(2, 60)['terminal']:
                break
    before, after = size(plain.directory), size(compacted.directory)
    assert plain.head['slice'] == compacted.head['slice'] >= 20
    assert after < before * 0.6, (before, after)
    assert len(files(compacted.directory, 'slice_')) + len(files(compacted.directory, 'snap_')) <= 5


def test_a_reopened_compacted_checkpoint_continues_exactly_where_it_stopped(tmp_path):
    first = search(tmp_path, 'c', compact_after=3)
    for _ in range(8):
        first.run_slice(2, 60)
    assert files(first.directory, 'snap_')
    reopened = search(tmp_path, 'c', compact_after=3)
    assert reopened.resumed and reopened.head['slice'] == first.head['slice']
    # the initial state's identity is not in any segment (a reload never needs it: states only grow), so it is the one key a reload may lack
    assert reopened.visited <= first.visited and len(first.visited - reopened.visited) <= 1
    assert [p for p, _ in reopened.frontier] == [p for p, _ in first.frontier]
    plain = finish(search(tmp_path, 'ref', compact_after=10 ** 9), states=2)
    assert finish(reopened, states=2)['cumulative_states'] == plain['cumulative_states']


def test_a_compacted_segment_is_never_read_again(tmp_path, monkeypatch):
    first = search(tmp_path, 'c', compact_after=3)
    for _ in range(7):
        first.run_slice(2, 60)
    folded = head_of(first.directory)['segments'][0]['covers'][1]
    assert folded >= 3
    reads = []
    original = rs.read_sealed
    monkeypatch.setattr(rs, 'read_sealed', lambda path: (reads.append(path.name), original(path))[1])
    search(tmp_path, 'c', compact_after=3)
    assert not [name for name in reads if name.startswith('slice_') and int(name[6:12]) <= folded], reads


def test_a_crash_before_the_head_points_at_the_snapshot_keeps_the_old_checkpoint(tmp_path):
    def die():
        raise Crash()
    engine = search(tmp_path, 'c', compact_after=3, hooks={'before_compact_replace': die})
    with pytest.raises(Crash):
        for _ in range(10):
            engine.run_slice(2, 60)
    reopened = search(tmp_path, 'c', compact_after=3)
    assert reopened.resumed and reopened.head['slice'] >= 3
    assert all(r['file'].startswith('slice_') for r in reopened.head['segments']), 'the head must still point at the uncompacted segments'
    assert not files(reopened.directory, 'snap_'), 'an unreferenced snapshot is cleaned up'
    reference = finish(search(tmp_path, 'ref', compact_after=10 ** 9), states=2)
    assert finish(reopened, states=2)['cumulative_states'] == reference['cumulative_states']


def test_a_crash_after_the_head_points_at_the_snapshot_keeps_the_new_checkpoint(tmp_path):
    def die():
        raise Crash()
    engine = search(tmp_path, 'c', compact_after=3, hooks={'after_compact_replace': die})
    with pytest.raises(Crash):
        for _ in range(10):
            engine.run_slice(2, 60)
    reopened = search(tmp_path, 'c', compact_after=3)
    assert reopened.head['segments'][0]['file'].startswith('snap_')
    assert not [n for n in files(reopened.directory, 'slice_') if int(n[6:12]) <= reopened.head['segments'][0]['covers'][1]], 'folded segments are cleaned up'
    reference = finish(search(tmp_path, 'ref', compact_after=10 ** 9), states=2)
    assert finish(reopened, states=2)['cumulative_states'] == reference['cumulative_states']


def test_nothing_is_deleted_before_the_head_has_been_replaced(tmp_path):
    seen = {}

    def check():
        directory = tmp_path / 'c'
        seen['slices'] = files(directory, 'slice_')
        seen['head_slice'] = head_of(directory)['slice']
        seen['segments'] = [r['file'] for r in head_of(directory)['segments']]
    engine = search(tmp_path, 'c', compact_after=3, hooks={'before_compact_replace': check})
    for _ in range(4):
        engine.run_slice(2, 60)
    assert seen and set(seen['segments']) <= set(seen['slices']) and len(seen['segments']) >= 3


def test_a_corrupt_snapshot_is_refused_not_guessed(tmp_path):
    engine = search(tmp_path, 'c', compact_after=3)
    for _ in range(6):
        engine.run_slice(2, 60)
    snapshot = engine.directory / head_of(engine.directory)['segments'][0]['file']
    snapshot.write_bytes(snapshot.read_bytes()[:40])
    with pytest.raises(rs.SearchError) as raised:
        search(tmp_path, 'c', compact_after=3)
    assert raised.value.code == 'checkpoint_corrupt'


def test_the_routes_engine_compacts_too_and_gives_the_same_routes(tmp_path):
    graph, actions, entry, target = side_steps(4)

    def routes(name, **kw):
        return rr.ResumableRoutes(env_for(graph, actions, entry, target, 8), tmp_path / name, task=ROUTE_TASK, **kw)
    plain = finish(routes('plain', compact_after=10 ** 9), states=3)
    engine = routes('c', compact_after=3)
    out = engine.run_slice(3, 60)
    while out['status'] == 'paused_for_next_slice':
        out = engine.run_slice(3, 60)
    assert out['routes'] == plain['routes'] and files(engine.directory, 'snap_')
    reopened = routes('c', compact_after=3)
    assert reopened.head['terminal'] and reopened._summary(reopened.head['status'])['routes'] == plain['routes']


def test_a_checkpoint_written_before_compaction_existed_still_loads(tmp_path):
    engine = search(tmp_path, 'old', compact_after=10 ** 9)
    for _ in range(5):
        engine.run_slice(2, 60)
    assert all('covers' not in r for r in engine.head['segments'])
    reopened = search(tmp_path, 'old', compact_after=3)
    assert reopened.resumed and reopened.head['slice'] == engine.head['slice']
