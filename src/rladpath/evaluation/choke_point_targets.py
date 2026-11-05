"""Locked target/entry semantics for the choke-point benchmark (identifiers, not display names)."""
from __future__ import annotations

import re

# Tier-0 / high-privilege objectives, keyed by the RID of a domain group or the RID of a BUILTIN group.
TIER0_DOMAIN_RIDS = {512: 'Domain Admins', 518: 'Schema Admins', 519: 'Enterprise Admins',
                     526: 'Key Admins', 527: 'Enterprise Key Admins', 516: 'Domain Controllers'}
TIER0_BUILTIN_RIDS = {544: 'Administrators'}
# High-privilege but not Tier-0.
HIGH_PRIVILEGE_BUILTIN_RIDS = {548: 'Account Operators', 549: 'Server Operators', 551: 'Backup Operators'}
# Never an objective, even when a generator marks the object high value.
EXCLUDED_BUILTIN_RIDS = {545: 'Users', 546: 'Guests', 555: 'Remote Desktop Users', 558: 'Performance Monitor Users',
                         559: 'Performance Log Users', 560: 'Windows Authorization Access Group',
                         573: 'Event Log Readers', 574: 'Certificate Service DCOM Access', 575: 'RDS Remote Access Servers',
                         576: 'RDS Endpoint Servers', 577: 'RDS Management Servers', 578: 'Hyper-V Administrators',
                         579: 'Access Control Assistance Operators', 580: 'Remote Management Users',
                         552: 'Replicator', 554: 'Pre-Windows 2000 Compatible Access'}
EXCLUDED_DOMAIN_RIDS = {513: 'Domain Users', 514: 'Domain Guests', 515: 'Domain Computers', 553: 'RAS and IAS Servers',
                        571: 'Allowed RODC Password Replication Group', 572: 'Denied RODC Password Replication Group'}
EXCLUDED_WELL_KNOWN = {'S-1-1-0': 'Everyone', 'S-1-5-11': 'Authenticated Users', 'S-1-5-4': 'Interactive',
                       'S-1-5-17': 'This Organization', 'S-1-5-9': 'Enterprise Domain Controllers'}
SID_TAIL = re.compile(r'(S-1-\d+(?:-\d+)*)$')
TARGET_CLASSES = ('tier0_group', 'high_privilege_group', 'domain_object', 'source_highvalue_object')
ENTRY_CLASSES = ('low_privilege_user', 'low_privilege_machine')


def parse_sid(identifier):
    """Return (sid, rid, scope) from an object identifier such as 'LAB-S-1-5-32-544' or 'S-1-5-21-a-b-c-512'."""
    match = SID_TAIL.search(identifier or '')
    if not match:
        return None, None, None
    sid = match.group(1)
    parts = sid.split('-')
    if sid.startswith('S-1-5-32-') and len(parts) == 5:
        return sid, int(parts[-1]), 'builtin'
    if sid.startswith('S-1-5-21-') and len(parts) == 8:
        return sid, int(parts[-1]), 'domain'
    if sid.startswith('S-1-5-21-') and len(parts) == 7:
        return sid, None, 'domain_object'
    return sid, None, 'well_known'


def target_eligibility(node, data, source_highvalue=False):
    """Locked target gate. Returns a metadata dict with eligible=True/False and the reason."""
    sid, rid, scope = parse_sid(node)
    # Only a real boolean True is source evidence; "false", 1 or any other value is not (and is not a confirmed False).
    source_highvalue = source_highvalue is True
    base = {'target_sid': sid or node, 'source_highvalue_property': source_highvalue,
            'eligible': False, 'target_security_class': None, 'target_eligibility_reason': None}
    kind = (data or {}).get('type')
    if kind == 'Domain' or scope == 'domain_object':
        return {**base, 'eligible': True, 'target_security_class': 'domain_object',
                'target_eligibility_reason': 'domain object: replication-capable objective'}
    if scope == 'well_known' and sid in EXCLUDED_WELL_KNOWN:
        return {**base, 'target_eligibility_reason': 'excluded well-known principal: ' + EXCLUDED_WELL_KNOWN[sid]}
    if scope == 'builtin' and rid in TIER0_BUILTIN_RIDS:
        return {**base, 'eligible': True, 'target_security_class': 'tier0_group',
                'target_eligibility_reason': f'Tier-0 SID mapping: BUILTIN {TIER0_BUILTIN_RIDS[rid]}'}
    if scope == 'builtin' and rid in HIGH_PRIVILEGE_BUILTIN_RIDS:
        return {**base, 'eligible': True, 'target_security_class': 'high_privilege_group',
                'target_eligibility_reason': f'High-privilege SID mapping (not Tier-0): BUILTIN '
                                             f'{HIGH_PRIVILEGE_BUILTIN_RIDS[rid]}'}
    if scope == 'domain' and rid in TIER0_DOMAIN_RIDS:
        return {**base, 'eligible': True, 'target_security_class': 'tier0_group',
                'target_eligibility_reason': f'Tier-0 SID mapping: {TIER0_DOMAIN_RIDS[rid]}'}
    if scope == 'builtin' and rid in EXCLUDED_BUILTIN_RIDS:
        return {**base, 'target_eligibility_reason': 'excluded built-in group: ' + EXCLUDED_BUILTIN_RIDS[rid]}
    if scope == 'domain' and rid in EXCLUDED_DOMAIN_RIDS:
        return {**base, 'target_eligibility_reason': 'excluded domain group: ' + EXCLUDED_DOMAIN_RIDS[rid]}
    if source_highvalue and kind in ('User', 'Computer', 'Group'):
        return {**base, 'eligible': True, 'target_security_class': 'source_highvalue_object',
                'target_eligibility_reason': 'source marks the object highvalue=true'}
    return {**base, 'target_eligibility_reason': 'not Tier-0 and not marked high value by the source'}


def privileged_closure(graph, node):
    """Groups reachable through MemberOf edges (graph relations only)."""
    seen, stack = set(), [node]
    while stack:
        current = stack.pop()
        for _, group, edge in graph.out_edges(current, data=True):
            if edge.get('relation') == 'MemberOf' and group not in seen:
                seen.add(group)
                stack.append(group)
    return seen


def entry_eligibility(graph, node, source_highvalue, target):
    """Entry must be a low-privilege principal: not high value, not Tier-0, not the target."""
    data = graph.nodes[node]
    source_highvalue = source_highvalue is True  # never truthiness: the text "false" is not evidence either way
    out = {'entry_sid': parse_sid(node)[0] or node, 'entry_source_highvalue_property': source_highvalue,
           'eligible': False, 'entry_security_class': None}
    kind = data.get('type')
    if node == target or kind not in ('User', 'Computer'):
        return {**out, 'entry_reason': 'entry must be a different User or Computer'}
    if kind == 'User' and data.get('enabled') is False:
        return {**out, 'entry_reason': 'disabled account'}
    if source_highvalue:
        return {**out, 'entry_reason': 'entry is marked highvalue=true by the source'}
    for group in privileged_closure(graph, node):
        sid, rid, scope = parse_sid(group)
        if (scope == 'builtin' and (rid in TIER0_BUILTIN_RIDS or rid in HIGH_PRIVILEGE_BUILTIN_RIDS)) or (
                scope == 'domain' and rid in TIER0_DOMAIN_RIDS):
            return {**out, 'entry_reason': 'entry already belongs to a Tier-0 or high-privilege group'}
    return {**out, 'eligible': True,
            'entry_security_class': 'low_privilege_user' if kind == 'User' else 'low_privilege_machine',
            'entry_reason': 'low-privilege principal outside Tier-0'}


REQUIRED_TASK_FIELDS = ('target_security_class', 'target_eligibility_reason', 'target_sid',
                        'source_highvalue_property', 'entry_security_class')


def validate_task_semantics(task):
    """Raise unless a task carries complete, allowed target/entry semantic metadata."""
    missing = [f for f in REQUIRED_TASK_FIELDS if task.get(f) in (None, '')
               and not (f == 'source_highvalue_property' and task.get(f) is False)]
    if missing:
        raise ValueError(f"Task {task.get('task_id')} lacks target semantic metadata: {missing}")
    if task['target_security_class'] not in TARGET_CLASSES:
        raise ValueError(f"Task {task.get('task_id')} has a disallowed target class")
    if task['entry_security_class'] not in ENTRY_CLASSES:
        raise ValueError(f"Task {task.get('task_id')} has a disallowed entry class")
    return True
