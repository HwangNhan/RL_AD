"""Deterministic SYNTHETIC graphs for scale checks (500 / 1 000 / 1 500 nodes). Built in memory from a local, seeded RNG; nothing is written
to `datasets/` and nothing here is a real environment. Used by the GD9 tests and `scripts/gd9_benchmark.py`."""
from __future__ import annotations

import random

from rladpath.experiment_v2.fixtures_v22 import build_graph

DOMAIN = 'S-1-5-21-1500-1500-1500'
RIGHTS = ('GenericAll', 'GenericWrite', 'WriteOwner', 'WriteDacl')


def synthetic_graph(node_count, seed=20260428, acl_per_node=2.0, member_of=1.5):
    """(graph, actions) with ~`node_count` nodes: 1 domain, 6% groups (one is Domain Admins by SID), 25% computers, the rest users."""
    rng = random.Random(seed)
    groups = max(3, node_count * 6 // 100)
    computers = node_count * 25 // 100
    users = node_count - groups - computers - 1
    nodes = {DOMAIN: 'Domain', f'{DOMAIN}-512': 'Group'}
    group_ids = [f'{DOMAIN}-512'] + [f'{DOMAIN}-{2000 + i}' for i in range(groups - 1)]
    user_ids = [f'{DOMAIN}-{10000 + i}' for i in range(users)]
    computer_ids = [f'{DOMAIN}-{30000 + i}' for i in range(computers)]
    nodes.update({g: 'Group' for g in group_ids}); nodes.update({u: 'User' for u in user_ids}); nodes.update({c: 'Computer' for c in computer_ids})
    everything = user_ids + computer_ids + group_ids
    edges = []
    for node in user_ids:
        for _ in range(max(0, int(member_of) + (1 if rng.random() < member_of - int(member_of) else 0))):
            edges.append((node, rng.choice(group_ids), 'MemberOf'))
    for node in user_ids + group_ids:
        count = int(acl_per_node) + (1 if rng.random() < acl_per_node - int(acl_per_node) else 0)
        for _ in range(count):
            target = rng.choice(everything)
            if target != node:
                edges.append((node, target, 'ACLCapability', rng.choice(RIGHTS)))
    for node in rng.sample(group_ids[1:], min(len(group_ids) - 1, max(1, groups // 4))):
        edges.append((node, group_ids[0], 'ACLCapability', 'GenericAll'))      # some groups can control Domain Admins
    return build_graph(nodes, edges)
