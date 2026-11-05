"""Action catalogue for graphs too large for the A3 user x account KERBEROAST product (R3).

`action_model.build_action_candidates` (protected, unchanged) gives every authenticated user a KERBEROAST action towards every account that has an SPN. On a
50 000-node graph that is ~16 600 x ~1 500 = ~25 million actions, 99% of the catalogue, built in minutes and held in RAM.

For a task whose goal mode is OBJECT_CONTROL those actions can never matter: `choke_point_ground_truth.dependency_slice` drops every KERBEROAST action in that mode
before any search, route, gate or counterfactual runs, and a ticket is not control of an object. So for that goal mode the catalogue without the user x account
KERBEROAST pairs is EXACTLY the catalogue every search uses. This module builds that catalogue by calling the protected builder with the pair product switched off
(its `authenticated_user` predicate answers "no" for the duration of the call), so no other rule is re-stated or can drift.

Any other goal mode needs the pairs (a ticket can be the goal): `build` refuses it rather than return a catalogue that is silently incomplete.

`prune_add_member=True` removes a second product of the same kind. For an AddMember right held by a GROUP, the protected builder lists one ADD_MEMBER per
enabled user of the domain (actor = member = that user); the simulator only lets one run when the permission holder is in the actor's membership closure
(`AttackPathEnv.get_available_actions`). That closure grows only through ADD_MEMBER, and an ADD_MEMBER only adds its own actor. So the groups a user can EVER
belong to are the nodes reachable from it in H = static MemberOf edges + (AddMember holder -> target group) edges. An action whose holder is not reachable
from its actor in H is never available in any state of any task, so leaving it out changes no search, route, gate or counterfactual. The kept actions are
built with the builder's own id and fields; the unreachable ones are never created (cost: one reverse search per holder, not users x groups).
"""
from __future__ import annotations

from collections import defaultdict, deque

from rladpath import security
from rladpath.actions import action_model

OBJECT_CONTROL = 'OBJECT_CONTROL'
AUTHENTICATED_SOURCE = 'AUTHENTICATED_ATTACKER_SID'
EXTENDED_SOURCE = 'ACL-extended'
# Extended ACE rights that become actions, and only on these object types (BloodHound edge semantics):
#   ReadLAPSPassword on a Computer -> the managed local-administrator password of that computer -> control of the computer;
#   AllExtendedRights on a User    -> includes User-Force-Change-Password -> control of the user;
#   ForceChangePassword on a User  -> reset the password without knowing it -> control of the user.
# Both are CONTROL_OBJECT actions (the target joins the controlled principals) whose dependency is that ACE, so a counterfactual can revoke it.
# A right on any other object type (an OU, which needs ACL inheritance; a Domain, which needs the replication rights) does not become an action.
EXTENDED_ACTIONS = {('ReadLAPSPassword', 'Computer'), ('AllExtendedRights', 'User'), ('ForceChangePassword', 'User')}


class ScaledCatalogError(ValueError):
    """The requested goal mode needs the full user x account KERBEROAST product."""


def add_extended_edges(graph, extended_aces):
    """Put the extended ACEs on the graph as ACLCapability edges (one per principal/object, rights joined). The protected builder ignores rights it does not
    know, so nothing changes for it; `build(..., extended=True)` reads them; `security.remediate` can revoke them like any ACL right. Returns counts."""
    rights, counts = {}, {'added': 0, 'unknown_endpoint': 0}
    for ace in extended_aces:
        if ace['principal'] not in graph or ace['object'] not in graph:
            counts['unknown_endpoint'] += 1
            continue
        rights.setdefault((ace['principal'], ace['object']), set()).add(ace['right'])
    for (principal, obj), names in sorted(rights.items()):
        graph.add_edge(principal, obj, relation='ACLCapability', source=EXTENDED_SOURCE, rights=','.join(sorted(names)), categories='EXTENDED_RIGHT')
        counts['added'] += 1
    return counts


def _extended(graph):
    actions = {}
    for source, target, data in graph.edges(data=True):
        if data.get('relation') != 'ACLCapability' or source == target:
            continue
        kind = graph.nodes[target].get('type')
        for right in filter(None, data.get('rights', '').split(',')):
            if (right, kind) in EXTENDED_ACTIONS:
                aid = action_model.get_stable_action_id(source, target, 'CONTROL_OBJECT', right)
                actions[aid] = {'id': aid, 'type': 'CONTROL_OBJECT', 'source': source, 'target': target, 'capability': right}
    return actions


def _group_add_member_edges(graph):
    """(holder, target group, edge key) of every AddMember right the protected builder expands to all users (a3 model, Group -> Group)."""
    if graph.graph.get('action_model_version', 'a1-capabilities-v2') not in ('a3-capabilities-v2', 'a3-domain-auth-v1'):
        return []
    return [(u, v, k) for u, v, k, d in graph.edges(keys=True, data=True)
            if u != v and d.get('relation') == 'ACLCapability' and 'AddMember' in d.get('rights', '').split(',')
            and graph.nodes[v].get('type') == 'Group' and graph.nodes.get(u, {}).get('type') == 'Group']


def _can_reach(graph, holders):
    """For each holder: the nodes from which it is reachable in H (static MemberOf + every AddMember holder -> target group edge)."""
    reverse = defaultdict(set)
    for u, v, d in graph.edges(data=True):
        if d.get('relation') == 'MemberOf':
            reverse[v].add(u)
        elif d.get('relation') == 'ACLCapability' and 'AddMember' in d.get('rights', '').split(',') and graph.nodes[v].get('type') == 'Group':
            reverse[v].add(u)
    out = {}
    for holder in holders:
        seen, queue = {holder}, deque([holder])
        while queue:
            for parent in reverse[queue.popleft()]:
                if parent not in seen:
                    seen.add(parent)
                    queue.append(parent)
        out[holder] = seen
    return out


def _reachable_add_member(graph, edges):
    """The builder's via-group ADD_MEMBER actions whose holder the actor can ever belong to (same ids and fields as the builder's)."""
    reach = _can_reach(graph, {u for u, _, _ in edges})
    users = sorted(n for n, d in graph.nodes(data=True) if d.get('type') == 'User' and d.get('enabled', False) is True)
    actions = {}
    for holder, target in sorted({(u, v) for u, v, _ in edges}):
        domain = graph.nodes.get(target, {}).get('domain_sid')
        for user in users:
            if user not in reach[holder]:
                continue
            user_domain = graph.nodes[user].get('domain_sid')
            if domain is not None and user_domain is not None and user_domain != domain:
                continue
            aid = action_model.get_stable_action_id(user, target, 'ADD_MEMBER', 'AddMember', extra=f'via:{holder}')
            actions[aid] = {'id': aid, 'type': 'ADD_MEMBER', 'source': user, 'target': target, 'capability': 'AddMember', 'actor': user, 'member': user,
                            'permission_holder': holder, 'permission_mode': 'via_group_membership'}
    return actions


def build(graph, goal_mode=OBJECT_CONTROL, extended=False, prune_add_member=False):
    if goal_mode != OBJECT_CONTROL:
        raise ScaledCatalogError(f'goal mode {goal_mode!r} needs the full KERBEROAST product; use action_model.build_action_candidates')
    edges = _group_add_member_edges(graph) if prune_add_member else []
    saved = {(u, v, k): graph.edges[u, v, k]['rights'] for u, v, k in edges}
    original = action_model.authenticated_user
    action_model.authenticated_user = lambda graph_, node: False
    try:
        # The builder does not see these AddMember rights (so it does not build users x groups); they are put back before anything else reads the graph.
        for (u, v, k), rights in saved.items():
            graph.edges[u, v, k]['rights'] = ','.join(r for r in rights.split(',') if r != 'AddMember')
        actions = action_model.build_action_candidates(graph)
    finally:
        action_model.authenticated_user = original
        for (u, v, k), rights in saved.items():
            graph.edges[u, v, k]['rights'] = rights
    if edges:
        actions.update(_reachable_add_member(graph, edges))
    if extended:
        for aid, action in _extended(graph).items():
            actions.setdefault(aid, action)
    return actions


def counterfactual(env, change, extended=False, prune_add_member=False):
    """`choke_point_ground_truth.counterfactual_env` with this catalogue: the same revocation on a clone (`security.remediate`), then the catalogue rebuilt by
    `build` instead of the full product, so a removal costs what the analysis costs and keeps the extended actions consistent."""
    original = security.build_action_candidates
    security.build_action_candidates = lambda graph_: build(graph_, extended=extended, prune_add_member=prune_add_member)
    try:
        clone, actions = security.remediate(env.G, change)
    finally:
        security.build_action_candidates = original
    return env.clone(graph=clone, actions_dict=actions)


def is_pair_kerberoast(action):
    """The actions this module leaves out: KERBEROAST from a real user (the node-based one from the virtual authenticated attacker is kept)."""
    return action.get('type') == 'KERBEROAST' and action.get('source') != AUTHENTICATED_SOURCE
