"""Verified full-task graph for one stored Grounded V4 analysis.

The graph is a presentation artifact.  Its modeled edges come only from a
registry rebuilt from the snapshot pinned by the stored analysis.  Direct
MemberOf facts are added as supporting relations; they never become actions,
choke candidates, or contributors to d*.
"""
from collections import defaultdict, deque
import hashlib
import json
import re

from rladpath.env.goal_a_v3.adapter import v3_edge_key
from rladpath.env.goal_a_v3.model import STOP_ACTION_ID
from rladpath.env.goal_a_v4.analysis import model_source_digest
from rladpath.env.goal_a_v4.mdp import build_research_task, build_task
from rladpath.env.goal_a_v4.model import MODEL_VERSION
from rladpath.env.goal_a_v4.task_profiles import FULL_PROFILE, PROFILE_VERSION, TaskIdentity, profile_digest
from .grounded_v4_demo_analysis import FIXED_H8_CONTRACTS


GRAPH_CONTRACT = 'grounded-v4-task-graph-v1'
UNAVAILABLE = 'GRAPH_PROVENANCE_UNAVAILABLE'
_SHA256 = re.compile(r'^[0-9a-f]{64}$')


def graph_cache_key(*, dataset_sha256, task_identity, horizon, model_digest, contract=GRAPH_CONTRACT):
    """Content identity for a task graph; no run outcome or display label is part of it."""
    body = {'contract': contract, 'dataset_sha256': dataset_sha256, 'task_identity': task_identity,
            'horizon': horizon, 'model_digest': model_digest}
    encoded = json.dumps(body, sort_keys=True, separators=(',', ':'), ensure_ascii=True).encode('utf-8')
    return hashlib.sha256(encoded).hexdigest()


def _unavailable(reason, *, dataset_sha256=None, horizon=None):
    return {'graphContract': GRAPH_CONTRACT, 'provenanceStatus': UNAVAILABLE, 'reason': reason,
            'datasetSha256': dataset_sha256, 'horizon': horizon, 'cacheKey': None,
            'taskIdentity': None, 'nodes': [], 'edges': [], 'supportingEdges': [],
            'counts': {'modeledActions': 0, 'supportingRelations': 0, 'verifiedChokes': 0}}


def _canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=True, default=str)


def _stored_dataset_digest(result):
    return result.get('dataset_sha256') or result.get('datasetSha256')


def _rebuild(facts, result, entry, target, dataset_sha256):
    seed = result.get('manifest_seed')
    if not isinstance(seed, int) or isinstance(seed, bool):
        return None, None, 'manifest_seed_unavailable'
    current = result.get('demo_contract_version') in FIXED_H8_CONTRACTS
    try:
        if current:
            if result.get('horizon') != 8:
                return None, None, 'task_identity_differs_from_registry'
            identity = TaskIdentity(dataset_sha256, MODEL_VERSION, PROFILE_VERSION, FULL_PROFILE,
                                    entry, target, 8, seed)
            task = build_research_task(facts, entry, target, dataset_sha256=dataset_sha256,
                                       profile=FULL_PROFILE, manifest_seed=seed)
            task_identity = {'datasetSha256': dataset_sha256, 'modelVersion': MODEL_VERSION,
                             'profileVersion': PROFILE_VERSION, 'profile': FULL_PROFILE,
                             'profileSha256': profile_digest(identity), 'entry': entry, 'target': target,
                             'horizon': 8, 'manifestSeed': seed, 'builder': 'build_research_task'}
        else:
            task = build_task(facts, entry, target, seed, cap=8)
            task_identity = {'datasetSha256': dataset_sha256, 'modelVersion': MODEL_VERSION,
                             'profile': None, 'entry': entry, 'target': target,
                             'horizon': task.get('horizon'), 'manifestSeed': seed, 'builder': 'build_task'}
    except (ValueError, KeyError, TypeError):
        return None, None, 'registry_rebuild_failed'
    if task.get('status') != 'valid':
        return None, None, 'registry_rebuild_not_valid'
    return task, task_identity, None


def _verify(task, task_identity, result, dataset_sha256):
    stored_digest = _stored_dataset_digest(result)
    if stored_digest is not None and stored_digest != dataset_sha256:
        return 'dataset_digest_differs_from_analysis'
    if result.get('model_version') not in (None, MODEL_VERSION):
        return 'model_identity_differs_from_registry'
    if result.get('horizon') != task.get('horizon'):
        return 'task_identity_differs_from_registry'
    if result.get('profile') not in (None, task_identity.get('profile')):
        return 'task_identity_differs_from_registry'
    if result.get('profile_sha256') not in (None, task_identity.get('profileSha256')):
        return 'task_identity_differs_from_registry'
    if result.get('manifest_sha256') != (task.get('manifest') or {}).get('sha256'):
        return 'manifest_differs_from_registry'
    if 'witness' in result and list(result.get('witness') or ()) != list(task.get('witness') or ()):
        return 'witness_differs_from_registry'
    if 'd_star' in result and result.get('d_star') != task.get('d_star'):
        return 'task_identity_differs_from_registry'
    stored_actions = result.get('actions')
    if not isinstance(stored_actions, dict) or _canonical(stored_actions) != _canonical(task.get('actions') or {}):
        return 'stored_actions_differ_from_registry'
    return None


def _relation_enabled(action):
    for key in ('enabled', 'relation_enabled', 'relationEnabled', 'link_enabled', 'linkEnabled'):
        if key in action and action[key] is False:
            return False
    return True


def _action_rows(base, registry):
    rows, kept, semantic = [], {}, set()
    for action_id in sorted(registry):
        action = registry[action_id]
        if not isinstance(action, dict):
            continue
        kind = action.get('type')
        source, target = action.get('source'), action.get('target')
        if action_id == STOP_ACTION_ID or kind in (None, 'STOP', 'VOLUNTARY_STOP'):
            continue
        if not all(isinstance(x, str) and x for x in (action_id, source, target)) or not _relation_enabled(action):
            continue
        signature = _canonical({k: v for k, v in action.items() if k != 'id'})
        if signature in semantic:
            continue
        semantic.add(signature)
        kept[action_id] = action
        rows.append({'id': action_id, 'actionId': action_id, 'edgeKey': v3_edge_key(action_id, action),
                     'sourceSid': source, 'sourceName': base.names.get(source) or source,
                     'sourceType': base.types.get(source, 'Virtual' if source.startswith('ATTACKER_') else 'Unknown'),
                     'targetSid': target, 'targetName': base.names.get(target) or target,
                     'targetType': base.types.get(target, 'Unknown'), 'actionType': kind,
                     'relation': action.get('capability'), 'edgeClass': 'modeled_action', 'isAction': True,
                     'scopePath': [x for x in action.get('scope_path', ()) if isinstance(x, str)]})
    return rows, kept


def _evidence_map(loaded):
    evidence = {}
    for group in (loaded or {}).get('groups', ()) or ():
        if not isinstance(group, dict):
            continue
        gid = group.get('ObjectIdentifier')
        if not isinstance(gid, str):
            continue
        for member in group.get('Members', ()) or ():
            mid = member.get('ObjectIdentifier') if isinstance(member, dict) else None
            if isinstance(mid, str):
                evidence.setdefault((mid, gid), 'Groups.Members')
    for kind in ('users', 'computers'):
        for obj in (loaded or {}).get(kind, ()) or ():
            if not isinstance(obj, dict):
                continue
            oid, group = obj.get('ObjectIdentifier'), obj.get('PrimaryGroupSID')
            if isinstance(oid, str) and isinstance(group, str):
                evidence.setdefault((oid, group), 'PrimaryGroupSID')
    return evidence


def _relevant_memberships(base, loaded, actions, entry, target, dataset_sha256):
    """Every direct membership on a path from a modeled principal to a modeled group/Goal A.

    The forward/backward intersection retains parallel and nested chains without
    manufacturing their transitive closure.  ADD_MEMBER effects are direct
    state-added relations and retain all actions that can produce them.
    """
    relations = {}
    for member, groups in base.member_of.items():
        for group in groups:
            if (isinstance(member, str) and isinstance(group, str)
                    and base.types.get(group) == 'Group'):
                relations.setdefault((member, group), {'snapshot': True, 'producers': set()})['snapshot'] = True
    for action_id, action in actions.items():
        if action.get('type') != 'ADD_MEMBER':
            continue
        member, group = action.get('member') or action.get('source'), action.get('target')
        if isinstance(member, str) and isinstance(group, str) and base.types.get(group) == 'Group':
            record = relations.setdefault((member, group), {'snapshot': False, 'producers': set()})
            record['producers'].add(action_id)

    forward_graph, reverse_graph = defaultdict(set), defaultdict(set)
    for member, group in relations:
        forward_graph[member].add(group)
        reverse_graph[group].add(member)

    anchors = {entry}
    terminals = {target}
    for action in actions.values():
        for value in (action.get('source'), action.get('target'), action.get('actor'), action.get('member')):
            if base.types.get(value) in ('User', 'Computer'):
                anchors.add(value)
        for value in (action.get('source'), action.get('target'), action.get('permission_holder')):
            if base.types.get(value) == 'Group':
                terminals.add(value)

    def closure(starts, graph):
        seen, queue = set(starts), deque(sorted(starts))
        while queue:
            node = queue.popleft()
            for nxt in sorted(graph.get(node, ())):
                if nxt not in seen:
                    seen.add(nxt)
                    queue.append(nxt)
        return seen

    forward = closure(anchors, forward_graph)
    backward = closure(terminals, reverse_graph)
    evidence = _evidence_map(loaded)
    rows = []
    for (member, group), record in sorted(relations.items()):
        if member not in forward or group not in backward:
            continue
        producers = sorted(record['producers'])
        origin = 'snapshot' if record['snapshot'] else 'state_added'
        edge_id = f'membership:{member}>{group}'
        edge_key = hashlib.sha256(f'{dataset_sha256}|{member}|{group}|MEMBER_OF'.encode('utf-8')).hexdigest()[:16]
        rows.append({'id': edge_id, 'edgeKey': edge_key,
                     'sourceSid': member, 'sourceName': base.names.get(member) or member,
                     'sourceType': base.types.get(member, 'Unknown'),
                     'targetSid': group, 'targetName': base.names.get(group) or group,
                     'targetType': base.types.get(group, 'Unknown'),
                     'relation': 'MemberOf', 'edgeClass': 'supporting_relation', 'isAction': False,
                     'origin': origin, 'producerActionIds': producers,
                     'producerActionId': producers[0] if producers else None,
                     'evidenceSource': evidence.get((member, group),
                                                    'snapshot_member_of' if origin == 'snapshot' else 'simulation')})
    return rows


def build_task_graph(facts, loaded, result, entry, target, dataset_sha256):
    """Build a provenance-checked full graph, or an empty fail-closed payload."""
    horizon = result.get('horizon') if isinstance(result, dict) else None
    if facts is None or getattr(facts, 'base', None) is None:
        return _unavailable('snapshot_unavailable', dataset_sha256=dataset_sha256, horizon=horizon)
    if not isinstance(result, dict) or result.get('status') != 'complete':
        return _unavailable('analysis_not_complete', dataset_sha256=dataset_sha256, horizon=horizon)
    if not isinstance(dataset_sha256, str) or not _SHA256.fullmatch(dataset_sha256):
        return _unavailable('dataset_digest_invalid', dataset_sha256=dataset_sha256, horizon=horizon)
    task, identity, reason = _rebuild(facts, result, entry, target, dataset_sha256)
    if reason:
        return _unavailable(reason, dataset_sha256=dataset_sha256, horizon=horizon)
    reason = _verify(task, identity, result, dataset_sha256)
    if reason:
        return _unavailable(reason, dataset_sha256=dataset_sha256, horizon=horizon)

    base = facts.base
    edges, actions = _action_rows(base, task['actions'])
    supporting = _relevant_memberships(base, loaded, actions, entry, target, dataset_sha256)
    all_ids = [row['id'] for row in edges] + [row['id'] for row in supporting]
    if len(all_ids) != len(set(all_ids)):
        return _unavailable('duplicate_graph_edge_id', dataset_sha256=dataset_sha256, horizon=horizon)
    node_ids = {entry, target}
    for row in edges + supporting:
        node_ids.update((row['sourceSid'], row['targetSid']))
    nodes = [{'id': node, 'name': base.names.get(node) or node, 'type': base.types.get(node, 'Unknown')}
             for node in sorted(n for n in node_ids if isinstance(n, str) and n)]
    model_digest = result.get('model_sha256') or model_source_digest()
    cache_key = graph_cache_key(dataset_sha256=dataset_sha256, task_identity=identity,
                                horizon=task['horizon'], model_digest=model_digest)
    verified = ((result.get('choke_verification') or {}).get('verifiedStructuralChokes') or [])
    return {'graphContract': GRAPH_CONTRACT, 'provenanceStatus': 'complete', 'reason': None,
            'datasetSha256': dataset_sha256, 'horizon': task['horizon'], 'modelDigest': model_digest,
            'taskIdentity': identity, 'cacheKey': cache_key, 'nodes': nodes,
            'edges': edges, 'supportingEdges': supporting,
            'counts': {'modeledActions': len(edges), 'supportingRelations': len(supporting),
                       'verifiedChokes': len(verified)}}
