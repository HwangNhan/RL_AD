"""Three small fixtures that prove the V2.2 risk model can create the three kinds of policy switch.

Graphs use only relations the production action model supports (HasSession, AdminTo, ACLCapability). Parameters come from
configs/v2_2_action_risk.yaml, not from per-fixture numbers, so a fixture failure is a statement about the risk table.
Fixtures never run Q-learning.
"""
from __future__ import annotations

import networkx as nx

from rladpath.actions.action_model import build_action_candidates

USER, COMPUTER, GROUP = 'User', 'Computer', 'Group'


def build_graph(nodes, edges):
    """nodes: name -> type; edges: (source, target, relation[, rights])."""
    graph = nx.MultiDiGraph(action_model_version='a3-capabilities-v2')
    for name, kind in nodes.items():
        graph.add_node(name, name=name, type=kind, enabled=True, domain_sid='D')
    for source, target, relation, *rest in edges:
        data = {'relation': relation}
        if rest:
            data['rights'] = rest[0]
        graph.add_edge(source, target, **data)
    return graph, build_action_candidates(graph)


def _fixture(name, nodes, edges, horizon=8):
    graph, actions = build_graph(nodes, edges)
    return {'name': name, 'expected_type': name, 'entry': 'C0', 'target': 'T', 'horizon': horizon, 'graph': graph,
            'actions': actions}


MERGE = [('M', 'M2', 'ACLCapability', 'GenericAll'), ('M2', 'T', 'ACLCapability', 'Owns')]


def alert_switch():
    """Common prefix, then a short route through a remote-admin hop (cheap at alert 0, sharply detectable once the alert
    rises) and a longer all-ACL route (noisier at alert 0, almost insensitive to the alert). Both merge before the terminal."""
    nodes = {'C0': COMPUTER, 'U1': USER, 'C1': COMPUTER, 'M': USER, 'U3': USER, 'G1': GROUP, 'M2': GROUP, 'T': GROUP}
    edges = [('C0', 'U1', 'HasSession'),
             ('U1', 'C1', 'AdminTo'), ('C1', 'M', 'HasSession'),
             ('U1', 'U3', 'ACLCapability', 'GenericAll'), ('U3', 'G1', 'ACLCapability', 'WriteOwner'),
             ('G1', 'M', 'ACLCapability', 'GenericAll')] + MERGE
    return _fixture('alert_switch', nodes, edges)


def failure_recovery_switch():
    """Short route whose first move (WriteDacl) cannot be retried after a failure, plus a longer ACL alternative: after the
    failure the optimal policy has to move to the other route, which a fixed plan cannot do."""
    nodes = {'C0': COMPUTER, 'U1': USER, 'M': USER, 'U3': USER, 'G1': GROUP, 'M2': GROUP, 'T': GROUP}
    edges = [('C0', 'U1', 'HasSession'),
             ('U1', 'M', 'ACLCapability', 'WriteDacl'),
             ('U1', 'U3', 'ACLCapability', 'GenericAll'), ('U3', 'G1', 'ACLCapability', 'WriteOwner'),
             ('G1', 'M', 'ACLCapability', 'GenericAll')] + MERGE
    return _fixture('failure_recovery_switch', nodes, edges)


def failure_value_switch():
    """Hub user with four ways to reach the merge node. Two of them are non-retryable (AdminTo, WriteDacl): the optimal
    policy tries the quiet remote-admin route while the alert is low and the direct WriteDacl once it is high. After either
    failure both remaining actions stay legal but a different retryable fallback becomes the best one."""
    nodes = {'C0': COMPUTER, 'U1': USER, 'U2': USER, 'X': COMPUTER, 'Z': COMPUTER, 'W': GROUP, 'M': USER, 'M2': GROUP,
             'T': GROUP}
    edges = [('C0', 'U1', 'HasSession'), ('U1', 'U2', 'ACLCapability', 'GenericAll'),
             ('U2', 'X', 'AdminTo'), ('X', 'M', 'HasSession'),
             ('U2', 'M', 'ACLCapability', 'WriteDacl'),
             ('U2', 'Z', 'ACLCapability', 'GenericAll'), ('Z', 'M', 'HasSession'),
             ('U2', 'W', 'ACLCapability', 'WriteOwner'), ('W', 'M', 'ACLCapability', 'GenericAll')] + MERGE
    return _fixture('failure_value_switch', nodes, edges)


FIXTURES = {'alert_switch': alert_switch, 'failure_value_switch': failure_value_switch,
            'failure_recovery_switch': failure_recovery_switch}
