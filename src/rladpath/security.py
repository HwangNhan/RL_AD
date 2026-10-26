"""Replay-validated path witnesses and scoped, graph-clone remediation."""
from copy import deepcopy
from collections import defaultdict
from rladpath.planning import replay
from rladpath.actions.evidence import action_evidence, action_dependency, membership_witness
from rladpath.actions.action_model import build_action_candidates


def analysis_scope(env):
    return {'source_id': env.entry_node, 'target_id': env.target_node,
            'goal_mode': env.goal_mode, 'goal_spec': deepcopy(env.goal_spec),
            'max_steps': env.max_steps, 'action_model_version': env.action_model_version}


def rank_choke_points(env, paths):
    unique = sorted(set(tuple(path) for path in paths))
    stats = defaultdict(set); details = {}
    def include(key, index, detail):
        stats[key].add(index); details[key] = detail
    def witness_rows(edges, index, producers):
        for edge in edges:
            dynamic = edge.get('origin') == 'state_added'
            key = 'membership:' + edge['source'] + '>' + edge['target'] + (':state_added' if dynamic else '')
            detail = {'kind': 'membership', 'edge': edge, 'remediable': not dynamic}
            if dynamic:
                creators = set(details.get(key, {}).get('producer_action_ids', []))
                producer = producers.get((edge['source'], edge['target']))
                if producer is not None:creators.add(producer)
                detail['producer_action_ids'] = sorted(creators)
                detail['producer_action_id'] = next(iter(creators)) if len(creators) == 1 else None
                detail['remediation_note'] = 'State-added membership; remediate its producing source permission instead.'
            include(key, index, detail)
    for index, path in enumerate(unique):
        if not replay(env, path)['success']:
            raise ValueError('Choke point input must be a valid successful path')
        state = env.initial_state(); producers = {}
        for depth, aid in enumerate(path):
            action = env.actions_dict[aid]
            include('action:' + aid, index, {'kind': 'action', 'action': action, 'remediable': True})
            for node in {action['source'], action['target']} - {env.entry_node, env.target_node}:
                include('node:' + node, index, {'kind': 'node', 'node': node, 'remediable': False,
                         'remediation_note': 'Diagnostic node coverage; node deletion is not implied.'})
            evidence = action_evidence(env.G, action, state)
            dependency = evidence['permission_dependency']
            if dependency:
                key = 'permission:' + dependency['source'] + '>' + dependency['target'] + ':' + dependency['relation'] + ':' + dependency['capability']
                include(key, index, {'kind': 'permission', 'permission': dependency, 'remediable': True})
            witness_rows(evidence['membership_witness'], index, producers)
            state, *_ = env.transition(state, aid, depth)
            if action['type'] == 'ADD_MEMBER':
                producers[(action.get('actor', action['source']), action['target'])] = aid
        if env.goal_mode == 'MEMBERSHIP_REACHED':
            goal = env.goal_spec
            witness_rows(membership_witness(env.G, goal['member_sid'], goal['group_sid'], state), index, producers)
        elif env.goal_mode == 'PRIVILEGE_REACHED':
            for principal in sorted(getattr(state, 'controlled_principals', state)):
                if principal == env.target_node:
                    break
                edges = membership_witness(env.G, principal, env.target_node, state)
                if edges:
                    witness_rows(edges, index, producers)
                    break
    ranked = [{'id': key, **details[key], 'paths_affected': len(ids), 'unique_path_denominator': len(unique),
               'path_coverage': len(ids) / len(unique), 'path_indices': sorted(ids)} for key, ids in stats.items()]
    return {'scope': analysis_scope(env), 'unique_paths': len(unique),
            'validated_paths': [list(path) for path in unique],
            'duplicate_paths_removed': len(paths) - len(unique),
            'endpoint_nodes_excluded': [env.entry_node, env.target_node],
            'ranking': sorted(ranked, key=lambda row: (-row['paths_affected'], row['id'])),
            'global_choke_point_claim': False,
            'coverage_basis': 'Presence in replayed paths or one deterministic prerequisite witness; not causal necessity.',
            'interpretation': 'Coverage of surveyed validated paths for one entry/target/goal/horizon; alternatives require replanning.'}


def _remove_permission(graph, dependency):
    source, target = dependency['source'], dependency['target']
    relation, capability = dependency['relation'], dependency['capability']
    changed = False
    for key, attrs in list((graph.get_edge_data(source, target) or {}).items()):
        actual = attrs.get('relation')
        if actual == relation and relation in ('AdminTo', 'HasSession', 'DCSyncCapability'):
            graph.remove_edge(source, target, key); changed = True
        elif actual == 'ACLCapability' and relation in ('ACLCapability', 'DCSyncCapability'):
            remove = {'GetChangesAll'} if relation == 'DCSyncCapability' else {capability}
            old = set(attrs.get('rights', '').split(',')) - {''}
            rights = old - remove
            if rights != old:
                changed = True
                if rights: attrs['rights'] = ','.join(sorted(rights))
                else: graph.remove_edge(source, target, key)
    return changed


def remediate(graph, change):
    """Revoke a semantic source right/relation on a clone; never mutate a live directory."""
    clone = deepcopy(graph); changed = False
    kind = change['kind']
    if kind == 'membership':
        edge = change['edge']
        if edge.get('origin', 'graph') != 'graph':
            raise ValueError('Cannot revoke dynamic state-added membership as a graph relation')
        source, target = edge['source'], edge['target']
        for key, attrs in list((clone.get_edge_data(source, target) or {}).items()):
            if attrs.get('relation') == 'MemberOf':
                clone.remove_edge(source, target, key); changed = True
    elif kind == 'permission':
        changed = _remove_permission(clone, change['permission'])
    elif kind == 'action':
        action = change['action']; target = action['target']; action_type = action['type']
        if action_type == 'ASREP_ROAST':
            changed = bool(clone.nodes[target].get('dontreqpreauth'))
            clone.nodes[target]['dontreqpreauth'] = False
        elif action_type == 'KERBEROAST':
            changed = bool(clone.nodes[target].get('hasspn') or clone.nodes[target].get('serviceprincipalnames'))
            clone.nodes[target]['hasspn'] = False; clone.nodes[target]['serviceprincipalnames'] = []
        else:
            dependency = action_dependency(action)
            if dependency is None:
                raise ValueError('Unsupported action remediation')
            changed = _remove_permission(clone, dependency)
    else:
        raise ValueError('Only permission, action or graph membership remediation is supported; node deletion is not implied')
    if not changed:
        raise ValueError('Remediation did not change a source permission/relation; refusing a silent no-op')
    return clone, build_action_candidates(clone)
