"""Neo4j provenance must be explicit opt-in: credentials alone never cause an outbound request."""
import networkx as nx
import pytest

from rladpath.experiment_v2 import capstone_evidence
from rladpath import neo4j_bridge


def tiny_graph():
    """Two parallel edges between the same pair, so the round-trip cannot silently merge them."""
    graph = nx.MultiDiGraph(action_model_version='a3-capabilities-v2')
    graph.add_node('S-1-5-21-1-2-3-1104', name='LOW@LAB', type='User', enabled=True)
    graph.add_node('S-1-5-21-1-2-3-512', name='DA@LAB', type='Group')
    graph.add_edge('S-1-5-21-1-2-3-1104', 'S-1-5-21-1-2-3-512', relation='ACLCapability', rights='GenericAll')
    graph.add_edge('S-1-5-21-1-2-3-1104', 'S-1-5-21-1-2-3-512', relation='ACLCapability', rights='WriteOwner')
    return graph


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    for name in ('RLADPATH_NEO4J_SYNC_ENABLED', 'RLADPATH_NEO4J_URL', 'RLADPATH_NEO4J_USER',
                 'RLADPATH_NEO4J_PASSWORD', 'RLADPATH_NEO4J_DATABASE'):
        monkeypatch.delenv(name, raising=False)


@pytest.fixture
def no_network(monkeypatch):
    """Any outbound HTTP attempt fails the test loudly."""
    def forbidden(*args, **kwargs):
        raise AssertionError('graph_provenance made an HTTP call without an explicit opt-in')
    monkeypatch.setattr(neo4j_bridge, 'urlopen', forbidden)
    return forbidden


def test_without_opt_in_only_the_local_bridge_runs(tmp_path, no_network):
    evidence = capstone_evidence.graph_provenance(tiny_graph(), tmp_path / 'bridge', 'DS')
    assert evidence['neo4j_execution'] == 'bundle_ready_not_connected'
    assert evidence['bridge_roundtrip_verified'] is True
    assert evidence['database_verified'] is False


def test_credentials_without_the_opt_in_flag_still_make_no_request(tmp_path, monkeypatch, no_network):
    monkeypatch.setenv('RLADPATH_NEO4J_URL', 'http://127.0.0.1:7474')
    monkeypatch.setenv('RLADPATH_NEO4J_PASSWORD', 'secret-password')
    evidence = capstone_evidence.graph_provenance(tiny_graph(), tmp_path / 'bridge', 'DS')
    assert evidence['neo4j_execution'] == 'bundle_ready_not_connected'
    assert evidence['database_verified'] is False


def test_a_non_true_opt_in_value_is_not_an_opt_in(tmp_path, monkeypatch, no_network):
    monkeypatch.setenv('RLADPATH_NEO4J_SYNC_ENABLED', 'yes')
    monkeypatch.setenv('RLADPATH_NEO4J_URL', 'http://127.0.0.1:7474')
    monkeypatch.setenv('RLADPATH_NEO4J_PASSWORD', 'secret-password')
    evidence = capstone_evidence.graph_provenance(tiny_graph(), tmp_path / 'bridge', 'DS')
    assert evidence['neo4j_execution'] == 'bundle_ready_not_connected'


def test_opt_in_calls_the_bridge_and_verifies_the_remote_hash(tmp_path, monkeypatch):
    monkeypatch.setenv('RLADPATH_NEO4J_SYNC_ENABLED', 'true')
    monkeypatch.setenv('RLADPATH_NEO4J_URL', 'http://127.0.0.1:7474')
    monkeypatch.setenv('RLADPATH_NEO4J_PASSWORD', 'secret-password')
    graph = tiny_graph()
    calls = {}

    def fake_write(url, g, snapshot_id, user, password, database):
        calls['write'] = {'url': url, 'snapshot_id': snapshot_id, 'database': database}
        return {'nodes_merged': g.number_of_nodes(), 'relationships_merged': g.number_of_edges()}

    def fake_read(url, snapshot_id, user, password, database):
        calls['read'] = {'url': url, 'snapshot_id': snapshot_id}
        return neo4j_bridge.read_bundle(tmp_path / 'bridge')  # same graph the bridge just exported
    monkeypatch.setattr(neo4j_bridge, 'write_http', fake_write)
    monkeypatch.setattr(neo4j_bridge, 'read_http', fake_read)

    evidence = capstone_evidence.graph_provenance(graph, tmp_path / 'bridge', 'DS')
    assert evidence['neo4j_execution'] == 'snapshot_merged_and_read_verified'
    assert evidence['database_verified'] is True
    assert calls['write']['url'] == 'http://127.0.0.1:7474' and calls['read']
    assert 'secret-password' not in str(evidence), 'the password must never reach the evidence record'


def test_opt_in_refuses_a_non_http_url(tmp_path, monkeypatch, no_network):
    monkeypatch.setenv('RLADPATH_NEO4J_SYNC_ENABLED', 'true')
    monkeypatch.setenv('RLADPATH_NEO4J_URL', 'bolt://127.0.0.1:7687')
    monkeypatch.setenv('RLADPATH_NEO4J_PASSWORD', 'secret-password')
    with pytest.raises(ValueError, match='(?i)url'):
        capstone_evidence.graph_provenance(tiny_graph(), tmp_path / 'bridge', 'DS')


def test_opt_in_refuses_credentials_embedded_in_the_url(tmp_path, monkeypatch, no_network):
    monkeypatch.setenv('RLADPATH_NEO4J_SYNC_ENABLED', 'true')
    monkeypatch.setenv('RLADPATH_NEO4J_URL', 'http://neo4j:secret@127.0.0.1:7474')
    monkeypatch.setenv('RLADPATH_NEO4J_PASSWORD', 'secret-password')
    with pytest.raises(ValueError, match='credential'):
        capstone_evidence.graph_provenance(tiny_graph(), tmp_path / 'bridge', 'DS')


def test_a_remote_hash_mismatch_fails_closed(tmp_path, monkeypatch):
    monkeypatch.setenv('RLADPATH_NEO4J_SYNC_ENABLED', 'true')
    monkeypatch.setenv('RLADPATH_NEO4J_URL', 'http://127.0.0.1:7474')
    monkeypatch.setenv('RLADPATH_NEO4J_PASSWORD', 'secret-password')
    monkeypatch.setattr(neo4j_bridge, 'write_http', lambda *a, **k: {'nodes_merged': 0})
    monkeypatch.setattr(neo4j_bridge, 'read_http', lambda *a, **k: nx.MultiDiGraph())  # a different graph
    with pytest.raises(ValueError):
        capstone_evidence.graph_provenance(tiny_graph(), tmp_path / 'bridge', 'DS')


def test_parallel_edges_survive_the_local_round_trip(tmp_path, no_network):
    """A MultiDiGraph with two edges between the same pair must not collapse to one."""
    graph = tiny_graph()
    evidence = capstone_evidence.graph_provenance(graph, tmp_path / 'bridge', 'DS')
    restored = neo4j_bridge.read_bundle(tmp_path / 'bridge')
    assert restored.number_of_edges() == graph.number_of_edges() == 2
    rights = sorted(data.get('rights') for _, _, data in restored.edges(data=True))
    assert rights == ['GenericAll', 'WriteOwner']
    assert evidence['bridge_roundtrip_verified'] is True
