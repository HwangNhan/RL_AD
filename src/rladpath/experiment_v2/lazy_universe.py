"""The candidate universe without materialising it: entry x target, as counts, a fingerprint and an indexable, id-ordered stream of pairs.

`candidate_universe.build_universe` builds one dict per pair, which is fine for a lab graph and far too much for ~1 500 nodes (about a
million and a half pairs). This module keeps only the E eligible entries and the T selectable targets; pair number `i` is computed on
demand, in exactly the order the eager universe uses (entry id, then target id), so both describe the same pairs.

`structural_index` adds a shared, graph-level index (one lower-bound distance map per target, folded into a byte per pair) and an ordering
that puts the pairs with the shortest lower bound first, ties by position. It only orders work. Nothing here reads a name, a Q-table or
any learned quantity.
"""
from __future__ import annotations

from array import array
from bisect import bisect_right

import networkx as nx

from rladpath.evaluation.adsynth_discovery import stable_digest
from rladpath.experiment_v2 import candidate_universe as cu
from rladpath.experiment_v2 import task_scope
from rladpath.experiment_v2.auto_task_selection import goal_and_horizon

NO_DISTANCE = 255
SUMMARY_KEYS = ('version', 'counts', 'pair_exclusions', 'excluded_entries', 'excluded_targets', 'fingerprint')


class StructuralIndex:
    """Per pair: the lower-bound distance (a byte) and its place in the closest-first order."""

    def __init__(self, distances, order):
        self.distances, self.order = distances, order

    def distance(self, index):
        value = self.distances[index]
        return None if value == NO_DISTANCE else value


def _reverse_graph(graph, actions, goal_mode):
    """The over-approximation `adsynth_discovery.lower_bound_action_distances` uses (MemberOf costs 0, a capability costs 1), built once."""
    reverse = nx.DiGraph()
    reverse.add_nodes_from(graph.nodes)

    def add(source, target, weight):
        if source not in graph or target not in graph:
            return
        old = reverse.get_edge_data(target, source, {}).get('weight')
        if old is None or weight < old:
            reverse.add_edge(target, source, weight=weight)
    for source, target, data in graph.edges(data=True):
        if data.get('relation') == 'MemberOf':
            add(source, target, 0)
    for action in actions.values():
        if goal_mode == 'OBJECT_CONTROL' and action.get('type') == 'KERBEROAST':
            continue
        source = action.get('actor', action.get('source')) if action.get('type') == 'ADD_MEMBER' else action.get('source')
        add(source, action.get('target'), 1)
    return reverse


class LazyUniverse:
    def __init__(self, graph, actions, scope=None, entry_assess=None):
        """`scope` (optional, see `scoped_universe`): {'entries': [...] evidence-backed entry ids, 'target_classes': [...] security classes kept,
        'excluded_goal_modes': {goal: reason}, 'entry_rule': name}. `entry_assess(graph, actions, node)` replaces the default entry gate; the scope names the
        rule so it is part of the fingerprint. Without a scope the universe is every eligible entry x every selectable target, exactly as before."""
        self._graph, self._actions = graph, actions
        self.scope = scope
        assess = entry_assess or task_scope.entry_assessment
        self.entries, self.excluded_entries = [], {}
        entry_pool = (sorted(n for n, d in graph.nodes(data=True) if d.get('type') in task_scope.ENTRY_KINDS) if scope is None
                      else sorted(n for n in scope['entries'] if n in graph))
        for node in entry_pool:
            assessment = assess(graph, actions, node)
            if assessment['eligible']:
                self.entries.append((node, assessment['assurance']))
            else:
                self.excluded_entries[node] = list(assessment['rejections'])
        self.targets, self.excluded_targets = [], {}
        for node in sorted(graph.nodes, key=str):
            candidate = task_scope.target_candidate(graph, node)
            if not candidate['selectable']:
                self.excluded_targets[node] = ['target_not_selectable']
                continue
            if scope is not None and candidate['security_class'] not in scope['target_classes']:
                self.excluded_targets[node] = ['outside_target_scope']
                continue
            goal, horizon = goal_and_horizon(graph, actions, node, {'target_security_class': candidate['security_class']})
            if scope is not None and goal in scope.get('excluded_goal_modes', {}):
                self.excluded_targets[node] = [scope['excluded_goal_modes'][goal]]
            elif goal not in task_scope.USER_GOAL_MODES:
                self.excluded_targets[node] = ['goal_mode_unsupported']
            elif goal == 'REPLICATION_REACHED' and candidate['type'] != 'Domain':
                self.excluded_targets[node] = ['goal_mode_target_mismatch']
            else:
                self.targets.append((node, candidate['target_scope'], candidate['security_class'], goal, horizon))
        position = {target[0]: j for j, target in enumerate(self.targets)}
        self._skip = [position.get(entry, -1) for entry, _ in self.entries]
        self._offsets, running = [0], 0
        for skip in self._skip:
            running += len(self.targets) - (1 if skip >= 0 else 0)
            self._offsets.append(running)
        self.pair_exclusions = {'entry_equals_target': sum(1 for skip in self._skip if skip >= 0)}
        scopes = {}
        for _, scope, _, _, _ in self.targets:
            key = scope or 'unscoped'
            scopes[key] = scopes.get(key, 0) + 1
        reasons, target_reasons = {}, {}
        for codes in self.excluded_entries.values():
            for code in codes:
                reasons[code] = reasons.get(code, 0) + 1
        for codes in self.excluded_targets.values():
            for code in codes:
                target_reasons[code] = target_reasons.get(code, 0) + 1
        self.counts = {'entries_eligible': len(self.entries), 'entries_excluded': dict(sorted(reasons.items())),
                       'targets_selectable': len(self.targets), 'targets_excluded': dict(sorted(target_reasons.items())),
                       'target_scopes': dict(sorted(scopes.items())), 'pairs': running}
        self.version = cu.UNIVERSE_VERSION
        # Identity-only description of the product: the pair set follows from it, so no per-pair digest is needed.
        identity = {'version': self.version, 'form': 'entry_x_target', 'entries': [[e, a] for e, a in self.entries],
                    'targets': [[t, s, g, h] for t, s, _, g, h in self.targets], 'equal': self.pair_exclusions['entry_equals_target']}
        if self.scope is not None:          # (the name `scope` is reused by the target-scope loop above)
            identity['scope'] = {k: (sorted(v) if isinstance(v, (list, set, tuple)) else v) for k, v in self.scope.items()}
            self.counts['scope'] = {'entries_requested': len(self.scope['entries']), 'target_classes': sorted(self.scope['target_classes']),
                                    'excluded_goal_modes': dict(self.scope.get('excluded_goal_modes', {}))}
        self.fingerprint = stable_digest(identity)
        self._index = {}

    def __len__(self):
        return self._offsets[-1]

    def __getitem__(self, key):
        if key not in SUMMARY_KEYS:
            raise KeyError(key)
        return getattr(self, key)

    def summary(self):
        return {key: getattr(self, key) for key in SUMMARY_KEYS}

    def locate(self, index):
        if not 0 <= index < len(self):
            raise IndexError(index)
        i = bisect_right(self._offsets, index) - 1
        r = index - self._offsets[i]
        skip = self._skip[i]
        return i, (r if skip < 0 or r < skip else r + 1)

    def pair_at(self, index):
        i, j = self.locate(index)
        entry, assurance = self.entries[i]
        target, scope, security_class, goal, horizon = self.targets[j]
        graph = self._graph
        return {'digest': stable_digest({'entry': entry, 'target': target, 'goal_mode': goal, 'horizon': horizon}),
                'entry': entry, 'target': target, 'goal_mode': goal, 'horizon': horizon, 'target_scope': scope,
                'target_security_class': security_class, 'entry_assurance': assurance,
                'entry_name': graph.nodes[entry].get('name', entry), 'target_name': graph.nodes[target].get('name', target)}

    def iter_pairs(self, start=0, stop=None):
        for index in range(start, len(self) if stop is None else min(stop, len(self))):
            yield self.pair_at(index)

    def structural_index(self, cap):
        """Closest-first order of every pair, from one lower-bound distance map per target (never a traversal per pair)."""
        if cap in self._index:
            return self._index[cap]
        total, distances = len(self), bytearray([NO_DISTANCE]) * len(self)
        entry_at = {entry: i for i, (entry, _) in enumerate(self.entries)}
        reverse = {}
        for j, (target, _, _, goal, _) in enumerate(self.targets):
            if goal not in reverse:
                reverse[goal] = _reverse_graph(self._graph, self._actions, goal)
            if target not in reverse[goal]:
                continue
            for entry, distance in nx.single_source_dijkstra_path_length(reverse[goal], target, cutoff=cap, weight='weight').items():
                i = entry_at.get(entry)
                if i is None or self._skip[i] == j:
                    continue
                skip = self._skip[i]
                distances[self._offsets[i] + (j if skip < 0 or j < skip else j - 1)] = min(int(distance), NO_DISTANCE - 1)
        buckets = [array('I') for _ in range(NO_DISTANCE + 1)]
        for index in range(total):
            buckets[distances[index]].append(index)
        order = array('I')
        for bucket in buckets:
            order.extend(bucket)
        self._index[cap] = StructuralIndex(distances, order)
        return self._index[cap]


def build_lazy_universe(graph, actions, scope=None, entry_assess=None):
    return LazyUniverse(graph, actions, scope=scope, entry_assess=entry_assess)
