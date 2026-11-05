"""Faster MemberOf traversal for `AttackPathEnv` on graphs with many non-membership edges (R3).

`AttackPathEnv` (protected, unchanged) follows group membership by reading EVERY out-edge of a node and keeping the MemberOf ones
(`get_effective_privileges`, `get_actor_effective_privileges`, `is_member(mode='effective')`). With OU ACL inheritance one group can hold thousands of
ACLCapability edges, so each call scans them all; measured on an 8.6k-node ADSynth graph this was 88% of route-enumeration time (48 million edge views in 45 s).

`fast_membership()` swaps those three methods, for the duration of a `with` block, for copies that read a per-graph MemberOf adjacency instead. The bodies are
the protected ones line for line except for that one loop, so the results are the same sets/booleans (tested against the originals on random states).
The adjacency is cached per graph object. A graph must not be changed after an environment has used it inside the block (the analysis never does:
`transition` is pure and `security.remediate` returns a new graph); code that does change one calls `invalidate(graph)`. Checking the edge count instead
was tried and rejected: `MultiDiGraph.number_of_edges()` is O(E) and cost as much as the scan it replaces.
"""
from __future__ import annotations

import weakref
from collections import defaultdict, deque
from contextlib import contextmanager

from rladpath.domain.state import ADState
from rladpath.env.attack_path_env import AttackPathEnv

_INDEX = weakref.WeakKeyDictionary()


def memberof(graph):
    index = _INDEX.get(graph)
    if index is None:
        index = defaultdict(list)
        for u, v, data in graph.edges(data=True):
            if data.get('relation') == 'MemberOf':
                index[u].append(v)
        index = _INDEX[graph] = dict(index)
    return index


def invalidate(graph):
    _INDEX.pop(graph, None)


def is_member(self, member_sid, group_sid, state=None, mode='direct'):
    if mode not in ('direct', 'effective'):
        raise ValueError(f'Unsupported membership_mode: {mode}')
    state = self.get_tabular_state() if state is None else state
    self._validate_state_type(state)
    has_direct_graph = self.G.has_edge(member_sid, group_sid) and (
        self.G.get_edge_data(member_sid, group_sid, {}).get('relation') == 'MemberOf'
        if not self.G.is_multigraph()
        else any(d.get('relation') == 'MemberOf' for d in self.G.get_edge_data(member_sid, group_sid).values())
    )
    added = state.added_memberships if isinstance(state, ADState) else set()
    has_direct_added = (member_sid, group_sid) in added
    if has_direct_graph or has_direct_added:
        return True
    if mode == 'direct':
        return False
    index = memberof(self.G)
    visited = {member_sid}
    queue = deque([member_sid])
    while queue:
        curr = queue.popleft()
        for neighbor in index.get(curr, ()):
            if neighbor not in visited:
                if neighbor == group_sid:
                    return True
                visited.add(neighbor)
                queue.append(neighbor)
        for u, g in added:
            if u == curr and g not in visited:
                if g == group_sid:
                    return True
                visited.add(g)
                queue.append(g)
    return False


def get_effective_privileges(self, state=None):
    state = self.get_tabular_state() if state is None else state
    self._validate_state_type(state)
    cached = self._effective_privs_cache.get(state)
    if cached is not None:
        return set(cached)
    if isinstance(state, ADState):
        effective = set(state.controlled_principals)
        added_memberships = state.added_memberships
    else:
        effective = set(self.controlled_nodes if state is None else state)
        added_memberships = set()
    index = memberof(self.G)
    queue = deque(sorted(effective))
    while queue:
        node = queue.popleft()
        for neighbor in index.get(node, ()):
            if neighbor not in effective:
                effective.add(neighbor)
                queue.append(neighbor)
        for p, g in added_memberships:
            if p == node and g not in effective:
                effective.add(g)
                queue.append(g)
    if len(self._effective_privs_cache) < 10000:
        self._effective_privs_cache[state] = frozenset(effective)
    return set(effective)


def get_actor_effective_privileges(self, actor, state=None):
    state = self.get_tabular_state() if state is None else state
    self._validate_state_type(state)
    added_memberships = state.added_memberships if isinstance(state, ADState) else set()
    index = memberof(self.G)
    effective = {actor}
    queue = deque([actor])
    while queue:
        curr = queue.popleft()
        for neighbor in index.get(curr, ()):
            if neighbor not in effective:
                effective.add(neighbor)
                queue.append(neighbor)
        for p, g in added_memberships:
            if p == curr and g not in effective:
                effective.add(g)
                queue.append(g)
    return effective


FAST = {'is_member': is_member, 'get_effective_privileges': get_effective_privileges, 'get_actor_effective_privileges': get_actor_effective_privileges}


@contextmanager
def fast_membership():
    original = {name: AttackPathEnv.__dict__[name] for name in FAST}
    for name, method in FAST.items():
        setattr(AttackPathEnv, name, method)
    try:
        yield
    finally:
        for name, method in original.items():
            setattr(AttackPathEnv, name, method)
