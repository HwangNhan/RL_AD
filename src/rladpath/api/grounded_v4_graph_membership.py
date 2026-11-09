"""MemberOf supporting-relation provenance for the Grounded V4 demo graph (schema grounded-v4-graph-membership-v1).

Presentation only. MemberOf is a supporting AD relation that the model already used to compute effective rights and goal
membership; it is never an RL action. This module adds, for a stored trajectory (witness / Dijkstra path), the direct
MemberOf edges that prove:
  * before an action that uses a group's permission: the controlled account's membership in that group;
  * after Goal A is reached: the controlled account's membership in the target group (Domain Admins).

It reads only the snapshot pinned by the analysis' dataset SHA (the caller verifies the digest) and the model's own
replay. It never invents an edge, never adds a transitive shortcut, and never changes actions, the manifest, d*, the
Q-table, expected action counts or the choke/remediation candidates.
"""
from collections import deque
import hashlib

from rladpath.env.goal_a_v4.model import V4Base

GRAPH_SCHEMA_VERSION = 'grounded-v4-graph-membership-v1'
TRAJECTORIES = ('witness', 'dijkstra_path')


def _evidence_map(loaded):
    """(member_sid, group_sid) -> the SharpHound field it was collected from, for display provenance only."""
    out = {}
    for group in (loaded or {}).get('groups', ()) or ():
        gid = group.get('ObjectIdentifier') if isinstance(group, dict) else None
        if isinstance(gid, str):
            for member in group.get('Members', ()) or ():
                mid = member.get('ObjectIdentifier') if isinstance(member, dict) else None
                if isinstance(mid, str):
                    out.setdefault((mid, gid), 'Groups.Members')
    for kind in ('users', 'computers'):
        for obj in (loaded or {}).get(kind, ()) or ():
            if not isinstance(obj, dict):
                continue
            oid, pg = obj.get('ObjectIdentifier'), obj.get('PrimaryGroupSID')
            if isinstance(oid, str) and isinstance(pg, str):
                out.setdefault((oid, pg), 'PrimaryGroupSID')
    return out


def _edge_id(member, group):
    return f'membership:{member}>{group}'


def _edge_key(dataset_sha, member, group):
    return hashlib.sha256(f'{dataset_sha}|{member}|{group}|MEMBER_OF'.encode('utf-8')).hexdigest()[:16]


def _shortest_chain(base, anchors, goal_group, memberships):
    """Shortest list of (member, group) direct edges from any anchor account to goal_group over `memberships`
    (principal -> iterable of (group, origin, producer)). Fewest edges, then lexicographic by the SID-pair sequence.
    Returns a list of (member, group, origin, producer) or None."""
    best = None
    best_rank = None
    for anchor in sorted(anchors):
        queue = deque([(anchor, ())])
        seen = {anchor}
        while queue:
            node, path = queue.popleft()
            for group, origin, producer in sorted(memberships.get(node, ()), key=lambda t: t[0]):
                step = path + ((node, group, origin, producer),)
                if group == goal_group:
                    rank = (len(step), [(m, g) for m, g, _, _ in step])
                    if best_rank is None or rank < best_rank:
                        best, best_rank = step, rank
                elif group not in seen:
                    seen.add(group)
                    queue.append((group, step))
    return best


def _controlled_accounts(base, state):
    """Controlled User/Computer principals (membership anchors) in this state."""
    return {a for a in state.accounts if base.types.get(a) in ('User', 'Computer')}


def _replay_env(facts, entry, target, horizon):
    try:
        return V4Base(facts, entry, target, horizon)
    except (ValueError, KeyError, TypeError):
        return None


def membership_provenance(facts, loaded, result, entry, target, dataset_sha):
    """Return the membership-provenance block added to the graph payload. Fail-closed: on a missing snapshot or an action
    that cannot be replayed, the affected trajectory is marked incomplete and no edge is invented."""
    base = getattr(facts, 'base', None)
    horizon = result.get('horizon')
    block = {'graphSchemaVersion': GRAPH_SCHEMA_VERSION, 'contextEdges': [], 'contextNodeIds': [],
             'overlayContext': {}, 'provenanceStatus': 'complete', 'membershipComplete': True}
    if base is None or not isinstance(horizon, int):
        block.update(provenanceStatus='snapshot_unavailable', membershipComplete=False)
        return block
    actions = result.get('actions') or {}
    evidence = _evidence_map(loaded)
    edges = {}          # edge id -> edge dict (deduped across trajectories)
    any_trajectory = False

    def add_edge(member, group, origin, producer, aid, overlay, role):
        edge = edges.get(_edge_id(member, group))
        if edge is None:
            edge = edges[_edge_id(member, group)] = {
                'id': _edge_id(member, group), 'type': 'MEMBER_OF', 'source': member, 'target': group,
                'capability': 'MemberOf', 'edgeClass': 'supporting_relation', 'isAction': False,
                'datasetSha256': dataset_sha, 'edgeKey': _edge_key(dataset_sha, member, group),
                'origin': origin, 'producerActionId': producer,
                'evidenceSource': evidence.get((member, group), 'snapshot_member_of' if origin == 'snapshot' else 'simulation'),
                'supportedActionIds': [], 'overlays': [], 'roles': []}
        if aid and aid not in edge['supportedActionIds']:
            edge['supportedActionIds'].append(aid)
        if overlay not in edge['overlays']:
            edge['overlays'].append(overlay)
        if role not in edge['roles']:
            edge['roles'].append(role)
        return edge['id']

    for overlay in TRAJECTORIES:
        trajectory = [aid for aid in (result.get(overlay) or []) if aid in actions]
        if not trajectory:
            continue
        any_trajectory = True
        env = _replay_env(facts, entry, target, horizon)
        context = {'actionEdgeIds': list(trajectory), 'supportingRelationIds': [], 'goalMembershipEdgeIds': [],
                   'edgeIds': [], 'nodeIds': [], 'complete': True, 'provenanceStatus': 'complete'}
        block['overlayContext'][overlay] = context
        if env is None:
            context.update(complete=False, provenanceStatus='snapshot_unavailable')
            block.update(membershipComplete=False, provenanceStatus='incomplete')
            continue
        state = env.initial_state()
        produced = {}       # (member, group) created during this replay -> producer action id
        ok = True
        for aid in trajectory:
            env.get_available_actions(state)
            action = env.actions_dict.get(aid)
            if action is None:
                ok = False
                break
            source = action.get('source')
            if base.types.get(source) == 'Group':
                memberships = _memberships_view(base, state, produced)
                chain = _shortest_chain(base, _controlled_accounts(base, state), source, memberships)
                if chain:
                    for member, group, origin, producer in chain:
                        eid = add_edge(member, group, origin, producer, aid, overlay, 'permission')
                        if eid not in context['supportingRelationIds']:
                            context['supportingRelationIds'].append(eid)
                else:
                    ok = False
            if action.get('type') == 'ADD_MEMBER':
                produced[(action.get('member'), action.get('target'))] = aid
            state = env.successor(state, aid)
        # goal membership: from the controlled account that satisfies Goal A to the target group
        goal_accounts = env.goal_accounts(state) if ok else []
        if goal_accounts:
            memberships = _memberships_view(base, state, produced)
            chain = _shortest_chain(base, set(goal_accounts), target, memberships)
            if chain:
                for member, group, origin, producer in chain:
                    eid = add_edge(member, group, origin, producer, None, overlay, 'goal')
                    if eid not in context['goalMembershipEdgeIds']:
                        context['goalMembershipEdgeIds'].append(eid)
            else:
                ok = False
        elif ok and not goal_accounts:
            # a stored valid trajectory should reach Goal A; if it does not, do not fabricate a goal edge
            ok = False
        support = context['supportingRelationIds'] + context['goalMembershipEdgeIds']
        context['edgeIds'] = list(trajectory) + support
        node_ids = {entry, target}
        for aid in trajectory:
            action = actions.get(aid) or {}
            node_ids.update(x for x in (action.get('source'), action.get('target')) if isinstance(x, str))
        for eid in support:
            edge = edges[eid]
            node_ids.update((edge['source'], edge['target']))
        context['nodeIds'] = sorted(node_ids)
        context['complete'] = ok
        context['provenanceStatus'] = 'complete' if ok else 'incomplete'
        if not ok:
            block.update(membershipComplete=False, provenanceStatus='incomplete')

    if not any_trajectory:
        block.update(provenanceStatus='no_trajectory', membershipComplete=False)
    block['contextEdges'] = [edges[k] for k in sorted(edges)]
    context_nodes = set()
    for edge in block['contextEdges']:
        context_nodes.update((edge['source'], edge['target']))
    block['contextNodeIds'] = sorted(context_nodes)
    return block


def _memberships_view(base, state, produced):
    """principal -> list of (group, origin, producer): snapshot member_of plus memberships added so far in the replay."""
    view = {}
    for member, groups in base.member_of.items():
        view.setdefault(member, [])
        for group in groups:
            view[member].append((group, 'snapshot', None))
    for (member, group), producer in produced.items():
        view.setdefault(member, []).append((group, 'state_added', producer))
    return view
