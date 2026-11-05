"""The built graph must not lose the source's `highvalue` marking.

`choke_point_targets.target_eligibility` admits a `source_highvalue_object` only when the source marked the
object high value. When the graph builder drops that property every such target silently becomes ineligible,
so auto task selection can never choose one no matter what the snapshot says.
"""
import json

import pytest

from rladpath.graph.capability_graph import build_multigraph


def snapshot(highvalue):
    """One computer the source marks (or does not mark) as high value."""
    return {
        'computers': [{'ObjectIdentifier': 'S-1-5-21-9-9-9-1101',
                       'Properties': {'name': 'HV01.LAB.LOCAL', 'enabled': True, 'highvalue': highvalue,
                                      'domainsid': 'S-1-5-21-9-9-9'},
                       'Aces': [], 'Sessions': {'Results': []}}],
        'users': [], 'groups': [], 'domains': [], 'gpos': [], 'ous': [], 'containers': [],
    }


@pytest.mark.parametrize('highvalue', [True, False])
def test_the_graph_keeps_the_source_highvalue_marking(highvalue):
    graph = build_multigraph(snapshot(highvalue), action_model_version='a3-capabilities-v2')
    assert graph.nodes['S-1-5-21-9-9-9-1101']['highvalue'] is highvalue


def test_an_object_without_the_property_is_not_high_value():
    data = snapshot(True)
    del data['computers'][0]['Properties']['highvalue']
    graph = build_multigraph(data, action_model_version='a3-capabilities-v2')
    node = graph.nodes['S-1-5-21-9-9-9-1101']
    # GD6: a missing property is missing (None), not a confirmed False; either way it is not high value.
    assert node.get('highvalue') is None and node['highvalue_status'] == 'missing' and node.get('highvalue') is not True


def test_a_high_value_object_becomes_an_eligible_target():
    """The whole point: the locked target gate can only see what the graph carries."""
    from rladpath.evaluation.choke_point_targets import target_eligibility
    graph = build_multigraph(snapshot(True), action_model_version='a3-capabilities-v2')
    node = 'S-1-5-21-9-9-9-1101'
    data = graph.nodes[node]
    meta = target_eligibility(node, data, source_highvalue=bool(data.get('highvalue')))
    assert meta['eligible'] is True
    assert meta['target_security_class'] == 'source_highvalue_object'


def test_a_plain_object_is_still_rejected():
    from rladpath.evaluation.choke_point_targets import target_eligibility
    graph = build_multigraph(snapshot(False), action_model_version='a3-capabilities-v2')
    node = 'S-1-5-21-9-9-9-1101'
    data = graph.nodes[node]
    meta = target_eligibility(node, data, source_highvalue=bool(data.get('highvalue')))
    assert meta['eligible'] is False


def test_the_registered_adsynth_snapshot_carries_its_high_value_objects():
    """Regression against the real defect: the demo ZIP marks 194 objects high value."""
    from pathlib import Path
    from rladpath.experiment_v2 import unified_v22
    root = Path(__file__).resolve().parents[1]
    configs = sorted((root / 'configs/datasets').glob('UP_*.yaml'))
    if not configs:
        pytest.skip('no uploaded dataset is registered')
    source_marked = 0
    for config_path in configs:
        _, graph, _ = unified_v22.load_graph(config_path, root)
        marked = [n for n, d in graph.nodes(data=True) if d.get('highvalue')]
        if marked:
            source_marked = len(marked)
            break
    assert source_marked > 0, 'no registered snapshot carried a single high-value object into its graph'
