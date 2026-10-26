"""Observed prerequisites and explicitly conditional modeled effects."""
from collections import deque


def action_dependency(action):
    """The source permission/relation consumed by this modeled action, not its actor ID."""
    relations = {'ADMIN_ACCESS': 'AdminTo', 'SESSION_CREDENTIAL_ACCESS': 'HasSession',
                 'DIRECTORY_REPLICATION_ACCESS': 'DCSyncCapability',
                 'CONTROL_OBJECT': 'ACLCapability', 'KEY_CREDENTIAL_ACCESS': 'ACLCapability',
                 'ADD_MEMBER': 'ACLCapability'}
    relation = relations.get(action['type'])
    if relation is None:
        return None
    return {'source': action.get('permission_holder', action['source']),
            'target': action['target'], 'relation': relation, 'capability': action['capability']}


def membership_witness(graph, source, target, state=()):
    """One deterministic witness; alternatives require replanning after remediation."""
    neighbors = {node: {} for node in graph}
    for u, v, attrs in graph.edges(data=True):
        if attrs.get('relation') == 'MemberOf':
            neighbors[u][v] = 'graph'
    for u, v in getattr(state, 'added_memberships', ()):
        neighbors.setdefault(u, {}).setdefault(v, 'state_added')
    queue = deque([(source, [])]); seen = {source}
    while queue:
        node, path = queue.popleft()
        if node == target:
            return path
        for neighbor, origin in sorted(neighbors.get(node, {}).items()):
            if neighbor not in seen:
                seen.add(neighbor)
                queue.append((neighbor, path + [{'source': node, 'target': neighbor,
                                                 'relation': 'MemberOf', 'origin': origin}]))
    return []


def action_evidence(graph, action, state=()):
    source, target = action['source'], action['target']
    kind = action['type']
    observed = []
    membership = []
    dependency = action_dependency(action)
    edge_src = action.get('permission_holder', source)
    for key, attrs in (graph.get_edge_data(edge_src, target) or {}).items():
        relation = attrs.get('relation')
        consumed = dependency and relation == dependency['relation']
        if consumed and relation == 'ACLCapability':
            consumed = action['capability'] in attrs.get('rights', '').split(',')
        if kind == 'DIRECTORY_REPLICATION_ACCESS' and relation == 'ACLCapability':
            consumed = bool({'GetChanges', 'GetChangesAll'} & set(attrs.get('rights', '').split(',')))
        if consumed:
            observed.append({'source': edge_src, 'target': target, 'key': key, **attrs})
    if kind in ('ASREP_ROAST', 'KERBEROAST'):
        props = graph.nodes[target]
        observed.append({'node': target, 'enabled': props.get('enabled'),
                         'dontreqpreauth': props.get('dontreqpreauth'), 'hasspn': props.get('hasspn'),
                         'serviceprincipalnames': props.get('serviceprincipalnames', [])})
    is_a3 = graph.graph.get('action_model_version') in ('a3-capabilities-v2', 'a3-domain-auth-v1')
    authenticated_user = (kind == 'KERBEROAST' and is_a3
                          and graph.nodes.get(source, {}).get('type') == 'User')
    if authenticated_user:
        observed.append({'node': source, 'enabled': graph.nodes[source].get('enabled'),
                         'domain_sid': graph.nodes[source].get('domain_sid')})
    controlled = getattr(state, 'controlled_principals', state)
    if kind == 'ADD_MEMBER':
        membership = membership_witness(graph, action.get('actor', source), edge_src, state)
    elif source not in controlled:
        for principal in sorted(controlled):
            membership = membership_witness(graph, principal, source, state)
            if membership:
                break
    assumption = {
        'ASREP_ROAST': 'Credential recovery succeeds; roastable does not prove password recovery.',
        'KERBEROAST': 'Credential recovery succeeds; SPN does not prove password recovery.',
        'ADMIN_ACCESS': 'Observed local administrator relation enables modeled computer control; no host exploit executed.',
        'CONTROL_OBJECT': 'Permission use/change succeeds under the modeled prerequisites; not verified exploitation.',
        'KEY_CREDENTIAL_ACCESS': 'Key credential prerequisites and authentication succeed; not measured.',
        'DIRECTORY_REPLICATION_ACCESS': 'Replication capability only; not Domain Admin membership or full domain compromise.',
        'SESSION_CREDENTIAL_ACCESS': 'Observed session is not credential recovery; usable credentials and conditional modeled control are assumed, not verified.',
        'ADD_MEMBER': 'Adding member to target group succeeds under modeled ACL permissions; not verified exploitation.',
    }[kind]
    ticket_effect = kind == 'KERBEROAST' and is_a3
    if ticket_effect:
        assumption = 'Usable domain credentials are assumed; modeled TGS acquisition does not control the service account or prove password recovery.'
    return {'action_id': action['id'], 'source': source, 'target': target, 'action_type': kind,
            'capability': action['capability'], 'prerequisites': [
                'Enabled same-domain user directly controlled with usable domain credentials assumed' if authenticated_user
                else 'Actor directly controlled and permission holder in MemberOf closure' if (kind == 'ADD_MEMBER' and action.get('permission_mode') in ('via_group_membership', 'inherited'))
                else 'Source directly controlled or in MemberOf closure',
                'Target not already direct member' if kind == 'ADD_MEMBER' else 'Target ticket not already obtained' if ticket_effect else 'Target not already direct controlled'],
            'observed_evidence': observed, 'membership_witness': membership,
            'permission_dependency': dependency,
            'effect': 'conditional_modeled_ticket' if ticket_effect else 'replication_capability' if kind == 'DIRECTORY_REPLICATION_ACCESS' else 'conditional_modeled_membership' if kind == 'ADD_MEMBER' else 'conditional_modeled_object_control',
            'assumption': assumption, 'exploit_verified': False, 'detection_risk': None}
