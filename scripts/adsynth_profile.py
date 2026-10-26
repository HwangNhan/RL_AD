"""Bounded diagnostics, never used to select training actions or rank policies."""
from collections import Counter, deque
from time import perf_counter
import cProfile
import pstats

from rladpath.planning import plan


class ScanIndex:
    """Full-catalog reference for the existing source index; identical candidate order."""
    def __init__(self, actions):
        self.actions = actions

    def __contains__(self, source):
        return True

    def __getitem__(self, source):
        return [aid for aid, action in self.actions.items()
                if (action.get('actor', action.get('source')) if action.get('type') == 'ADD_MEMBER'
                    else action.get('source')) == source]


def profile_environment(env, *, max_states=24, max_transitions=192, planner_states=2000, planner_seconds=2.):
    reference = env.clone()
    reference._actions_by_source = ScanIndex(reference.actions_dict)
    queue = deque([(env.initial_state(), 0)])
    seen = {env.initial_state()}
    rows = []
    transitions = 0
    indexed_seconds = scan_seconds = transition_seconds = hash_seconds = 0.
    while queue and len(rows) < max_states:
        state, depth = queue.popleft()
        t = perf_counter()
        legal = env.get_available_actions(state)
        indexed_seconds += perf_counter()-t
        t = perf_counter()
        scanned = reference.get_available_actions(state)
        scan_seconds += perf_counter()-t
        if scanned != legal:
            raise AssertionError('Source index changed legal actions')
        t = perf_counter()
        for _ in range(100):
            hash(state)
        hash_seconds += perf_counter()-t
        rows.append({'depth':depth, 'state':state.to_canonical() if hasattr(state,'to_canonical') else sorted(state),
                     'legal_count':len(legal), 'by_type':dict(Counter(env.actions_dict[a]['type'] for a in legal))})
        if depth >= env.max_steps or env.is_goal(state):
            continue
        # Diagnostic stratified sample; not a search-completeness claim.
        groups = {}
        for aid in legal:
            groups.setdefault(env.actions_dict[aid]['type'], []).append(aid)
        sampled = [a for group in groups.values() for a in group[:2]]
        for aid in sampled:
            if transitions >= max_transitions:
                break
            t = perf_counter()
            result = env.transition(state, aid, depth)
            transition_seconds += perf_counter()-t
            if reference.transition(state, aid, depth) != result:
                raise AssertionError('Source index changed transition semantics')
            transitions += 1
            nxt, _, terminated, truncated, _ = result
            if not terminated and not truncated and nxt not in seen:
                seen.add(nxt)
                queue.append((nxt,depth+1))
    profiler = cProfile.Profile()
    profiler.enable()
    oracle = plan(env, max_states=planner_states, max_seconds=planner_seconds)
    profiler.disable()
    stats = pstats.Stats(profiler)
    calls = [{'file':key[0].replace('\\','/').split('/')[-1], 'line':key[1], 'function':key[2],
              'calls':values[1], 'self_seconds':values[2], 'cumulative_seconds':values[3]}
             for key,values in stats.stats.items()
             if key[2] in ('plan','transition','get_available_actions','__hash__','get_effective_privileges')]
    return {'scope':'bounded stratified state survey; not exhaustive branching or reachability',
            'catalog_count':len(env.actions_dict), 'catalog_types':dict(Counter(a['type'] for a in env.actions_dict.values())),
            'limits':{'states':max_states,'transitions':max_transitions,'actions_per_type_per_state':2},
            'states':rows,'transitions_checked':transitions,'indexed_filter_seconds':indexed_seconds,
            'reference_full_scan_filter_seconds':scan_seconds,'transition_seconds':transition_seconds,
            'hash_seconds':hash_seconds,'hash_repetitions_per_state':100,'reference_equivalence':True,
            'optimization_status':'source index already present; no new optimization applied',
            'planner_profile':{'status':oracle['status'],'limits':{'max_states':planner_states,'max_seconds':planner_seconds},
                               'instrumentation_overhead':True,'functions':calls}}
