"""One traversal per entry instead of one per (entry, target) -- for the goal mode where that is exactly equivalent.

Why it is allowed. For `OBJECT_CONTROL` the available actions and the transition of the action model depend on the entry and on the state only; the target
decides nothing but when a search may STOP (the goal predicate is "the target is controlled"). The per-pair search additionally restricts the catalogue to the
dependency slice of its target and drops KERBEROAST for this goal; both only remove actions that cannot matter for reaching that target. A single
layer-by-layer traversal from the entry over the same catalogue (KERBEROAST dropped, nothing else removed), recording the FIRST depth at which each watched
principal becomes controlled, therefore answers every pair of the entry: `reachable` when the first depth is within the pair's horizon, `unreachable` when the
traversal has expanded every state shallower than the horizon (or the frontier is empty) without seeing the target. Layer-by-layer order makes the first depth the
minimum. The tests compare this, pair by pair, with the independent exact search on cyclic, branching and seeded random graphs.

Not shared, ever: any other goal mode (`PRIVILEGE_REACHED`, `REPLICATION_REACHED`, `TGS_ACQUIRED`, ... have predicates or catalogue handling that depend on
the target) -- those pairs keep their own record with the reason `goal_mode_not_shareable`. A shared verdict is an exact environment verdict (not a structural
heuristic) and carries a reason code; a pair the traversal has not settled yet is `None`, never unreachable. The traversal is a `ResumableSearch`, so it
checkpoints and resumes like any other. No name and no learned quantity is read.
"""
from __future__ import annotations

import hashlib
from pathlib import Path

from rladpath.env.attack_path_env import AttackPathEnv
from rladpath.evaluation import choke_point_ground_truth as gt
from rladpath.experiment_v2 import resumable_search as rs

SHAREABLE_GOAL_MODES = ('OBJECT_CONTROL',)
DUMMY_TARGET = '__shared_traversal_has_no_target__'
ACTION_MODEL_VERSION = 'a3-capabilities-v2'
R_FOUND = 'shared_entry_traversal_found_within_horizon'
R_EXHAUSTED = 'shared_entry_traversal_exhausted_within_horizon'
R_PENDING = 'shared_traversal_not_finished'
R_NOT_SHAREABLE = 'goal_mode_not_shareable'
R_SAME = 'entry_equals_target'


def group_pairs(pairs):
    """({entry: [pairs sorted by digest]}, [(pair, reason)]). Grouping and order use ids and digests only."""
    groups, excluded = {}, []
    for pair in sorted(pairs, key=lambda p: p['digest']):
        if pair['goal_mode'] not in SHAREABLE_GOAL_MODES:
            excluded.append((pair, R_NOT_SHAREABLE))
        else:
            groups.setdefault(pair['entry'], []).append(pair)
    return dict(sorted(groups.items())), excluded


class SharedEntrySearch:
    def __init__(self, graph, actions, entry, pairs, directory, *, task, slice_cache=None, **engine_options):
        self.entry, self.pairs = entry, sorted(pairs, key=lambda p: p['digest'])
        if any(p['goal_mode'] not in SHAREABLE_GOAL_MODES or p['entry'] != entry for p in self.pairs):
            raise ValueError('a shared traversal serves only OBJECT_CONTROL pairs of one entry')
        horizon = max(int(p['horizon']) for p in self.pairs)
        # The catalogue is the UNION of the dependency slices of the watched targets (each slice already drops KERBEROAST for this goal). Reachability of a
        # target is monotone in the action set and its own slice suffices, so any superset of that slice answers it exactly; the union is far smaller than the
        # whole catalogue. `slice_cache` shares one slice per target across the entries of a run.
        cache = {} if slice_cache is None else slice_cache
        catalogue = {}
        for target in sorted({p['target'] for p in self.pairs}):
            if target not in cache:
                cache[target] = gt.dependency_slice(graph, actions, target, goal_mode='OBJECT_CONTROL')
            catalogue.update(cache[target])
        env = AttackPathEnv(graph, catalogue, entry, DUMMY_TARGET, horizon, 'OBJECT_CONTROL', action_model_version=ACTION_MODEL_VERSION)
        watched = {p['target']: int(p['horizon']) for p in self.pairs}
        self.engine = rs.ResumableSearch(env, directory, task=task, watch=watched, use_slice=False, **engine_options)

    def run_slice(self, max_states, max_seconds):
        return self.engine.run_slice(max_states, max_seconds)

    def finished(self):
        """True once the engine is exhausted, or as soon as every pair of the group is settled (found, or its horizon fully covered)."""
        if self.engine.head['terminal']:
            return True
        return all(v['verdict'] is not None or v['reason'] == R_SAME for v in self.verdicts().values())

    def verdicts(self):
        engine, out = self.engine, {}
        shallowest = engine.frontier_min_depth()
        traversal = engine.static['task_fingerprint'][:16]
        for pair in self.pairs:
            horizon, found = int(pair['horizon']), engine.found.get(pair['target'])
            if pair['target'] == self.entry:
                verdict, reason, depth = None, R_SAME, None
            elif found is not None and found <= horizon:
                verdict, reason, depth = 'reachable', R_FOUND, found
            elif engine.head['terminal'] or shallowest is None or shallowest >= horizon:
                verdict, reason, depth = 'unreachable', R_EXHAUSTED, None
            else:
                verdict, reason, depth = None, R_PENDING, None
            out[pair['digest']] = {'verdict': verdict, 'reason': reason, 'depth': depth, 'shared': True, 'traversal': traversal,
                                   'traversal_states': engine.head['cumulative_states'], 'traversals_avoided': len(self.pairs) - 1}
        return out


def analyse_pairs(graph, actions, pairs, directory, *, task, max_states, max_seconds, **engine_options):
    """Settle every pair by shared traversals (one per entry) where that is exact, and say so for the rest. Returns {digest: verdict record}."""
    groups, excluded = group_pairs(pairs)
    slice_cache = {}
    out = {pair['digest']: {'verdict': None, 'reason': reason, 'depth': None, 'shared': False, 'traversal': None, 'traversal_states': 0,
                            'traversals_avoided': 0} for pair, reason in excluded}
    for entry, members in groups.items():
        search = SharedEntrySearch(graph, actions, entry, members, Path(directory) / hashlib.sha256(entry.encode('utf-8')).hexdigest()[:16], task=task,
                                   slice_cache=slice_cache, **engine_options)
        while not search.finished():
            slice_result = search.run_slice(max_states, max_seconds)
            if slice_result['status'] == 'resource_error':
                break
        out.update(search.verdicts())
    return out
