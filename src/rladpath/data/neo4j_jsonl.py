"""Converter for a Neo4j-style JSONL export of an ADSynth graph (one JSON object per line: `type: node` or `type: relationship`).

The project's graph and action model are defined for SharpHound collections (`graph.capability_graph.build_multigraph` -> `actions.action_model.build_action_candidates`).
This module does NOT add a second set of semantics: it rewrites the export into the SharpHound-shaped `loaded_data` those two functions already read, so that
every rule about what is a capability, what is an action and what is a membership stays in one place.

Mapping (every rule is stated here because every number downstream depends on it):
* node labels -> object type. Priority Domain > OU > GPO > Container > Computer > Group > User, so a node labelled both Group and User is a Group.
* `objectid` is the identity (`ObjectIdentifier`); the export's internal `id` is only used to resolve relationship endpoints.
* `domainsid` of an object is the objectid of the Domain node whose `properties.domain` equals the object's `properties.domain` (the export has no such field).
* MemberOf -> `Groups.Members`. AdminTo -> the target computer's own RID-544 local group (`<computer>-544`) with the source as a result.
* GenericAll/GenericWrite/WriteDacl/WriteOwner/Owns/AddMember/AddKeyCredentialLink/GetChanges/GetChangesAll/GetChangesInFilteredSet -> `Aces` of the target.
* HasSession (computer -> user) -> the computer's `Sessions.Results`.
* Every other relationship (Contains, GpLink, CanRDP, CanPSRemote, ExecuteDCOM, SQLAdmin, AllowedToDelegate, AllowedToAct, ReadLAPSPassword, AddSelf,
  ForceChangePassword, AllExtendedRights, ...) is NOT part of the current action model. It is counted in the report as `unsupported_relationships` and is never
  silently turned into an action.
* OU inheritance (only with `inherit_ou_aces=True`; a design assumption, reported as such): an ACE right or AdminTo whose object is an OU is also applied
  to every object the OU contains, transitively through `Contains` (OU -> OU -> object). An OU with `blocksInheritance` true receives nothing from above it.
  Every ACE on an OU is treated as inheritable to every object type, because the export carries no inheritance flags; this is an over-approximation.
  Rights on a Domain or Container object are not propagated. AdminTo is only propagated to computers. Counts are in `report['ou_inheritance']`.
* Property types are normalised to SharpHound's before anything reads them (`normalise_properties`; counts in `report['normalised_fields']`).
  ADSynth writes some fields with other types (measured on ad_r3): comma-joined SPN / SID-history strings; `enabled` as a one-element
  list (`[True]` on ADMINISTRATOR, `[False]` on GUEST/KRBTGT/DEFAULTACCOUNT); the string "null" for admincount/highvalue. Read raw, the
  protected builders disagree with each other on such values (`enabled is True` treats `[True]` as disabled, `if enabled` treats
  `[False]` as enabled), so a raw read silently drops the enabled Administrator's actions and roasts the disabled krbtgt.
Nothing here reads a learned quantity.
"""
from __future__ import annotations

import json
from collections import Counter, defaultdict
from pathlib import Path

LABEL_PRIORITY = (('Domain', 'domains'), ('OU', 'ous'), ('GPO', 'gpos'), ('Container', 'containers'), ('Computer', 'computers'), ('Group', 'groups'),
                  ('User', 'users'))
ACE_RIGHTS = frozenset({'GenericAll', 'GenericWrite', 'WriteDacl', 'WriteOwner', 'Owns', 'AddMember', 'AddKeyCredentialLink', 'GetChanges', 'GetChangesAll',
                        'GetChangesInFilteredSet'})
HANDLED = ACE_RIGHTS | {'MemberOf', 'AdminTo', 'HasSession'}
# ACE rights the protected graph builder does not read. They are kept as `extended_aces` (principal, object, right) for `actions.scaled_catalog`, which states
# exactly which (right, object type) pairs become actions; any other pair (e.g. a right on an OU, which would need ACL inheritance) stays counted, unused.
EXTENDED_RIGHTS = frozenset({'ReadLAPSPassword', 'AllExtendedRights', 'ForceChangePassword', 'AddSelf'})


LIST_FIELDS = ('serviceprincipalnames', 'sidhistory')


def normalise_properties(props):
    """Rewrite non-SharpHound value types in place; returns the names of the fields that changed."""
    changed = []
    for key in LIST_FIELDS:
        if isinstance(props.get(key), str):
            props[key] = [part for part in props[key].split(',') if part]
            changed.append(key)
    if isinstance(props.get('enabled'), list):
        props['enabled'] = len(props['enabled']) == 1 and props['enabled'][0] is True
        changed.append('enabled')
    for key in ('admincount', 'highvalue'):
        if props.get(key) == 'null':
            del props[key]
            changed.append(key)
    return changed


class JsonlError(ValueError):
    """The export is not usable (malformed line, unknown record type, dangling endpoint). The message names the line."""


def _kind(labels):
    for label, bucket in LABEL_PRIORITY:
        if label in labels:
            return bucket
    return None


def read(path):
    """Stream the file once. Returns (nodes by internal id, relationships list). Fails closed on a malformed or unexpected line."""
    nodes, relationships = {}, []
    with open(path, 'rb') as handle:
        for number, raw in enumerate(handle, 1):
            if not raw.strip():
                continue
            try:
                row = json.loads(raw)
            except ValueError as error:
                raise JsonlError(f'dòng {number}: không phải JSON hợp lệ') from error
            if row.get('type') == 'node':
                if row['id'] in nodes:
                    raise JsonlError(f'dòng {number}: node id trùng {row["id"]}')
                nodes[row['id']] = row
            elif row.get('type') == 'relationship':
                relationships.append(row)
            else:
                raise JsonlError(f'dòng {number}: loại bản ghi không hỗ trợ {row.get("type")!r}')
    return nodes, relationships


def _descendants(children, nodes, ou):
    """Objects an ACE on `ou` is inherited by: everything under it through Contains, not crossing an OU that blocks inheritance."""
    found, stack = [], list(children.get(ou, ()))
    while stack:
        child = stack.pop()
        if 'OU' in nodes[child].get('labels', ()):
            if (nodes[child].get('properties') or {}).get('blocksInheritance') is True:
                continue
            stack.extend(children.get(child, ()))
        found.append(child)
    return found


def _inherited(relationships, nodes, inherit_ou_aces):
    """Relationships produced by OU inheritance (same shape as the export's, `inherited_from` set) and their counts."""
    counts = Counter()
    if not inherit_ou_aces:
        return [], {'enabled': False}
    children = defaultdict(list)
    for rel in relationships:
        if rel.get('label') == 'Contains' and rel['start']['id'] in nodes and rel['end']['id'] in nodes:
            children[rel['start']['id']].append(rel['end']['id'])
    out = []
    for rel in relationships:
        label, ou = rel.get('label'), rel['end']['id']
        if label not in ACE_RIGHTS | EXTENDED_RIGHTS | {'AdminTo'} or ou not in nodes or 'OU' not in nodes[ou].get('labels', ()):
            continue
        counts['ou_aces'] += 1
        for child in _descendants(children, nodes, ou):
            if label == 'AdminTo' and 'Computer' not in nodes[child].get('labels', ()):
                continue
            out.append({'label': label, 'start': rel['start'], 'end': {'id': child}, 'inherited_from': ou})
            counts[label] += 1
    return out, {'enabled': True, 'ou_aces': counts.pop('ou_aces', 0), 'inherited_by_right': dict(counts), 'inherited_total': len(out)}


def convert(path, inherit_ou_aces=False):
    """(loaded_data in SharpHound shape, report). `report` is the evidence of what was kept, dropped and hinted."""
    nodes, relationships = read(path)
    extra, inheritance = _inherited(relationships, nodes, inherit_ou_aces)
    relationships = relationships + extra
    domain_sid = {}
    for node in nodes.values():
        if 'Domain' in node.get('labels', ()):
            domain_sid[node['properties'].get('domain')] = node['properties']['objectid']
    objects, bucket_of, by_id = defaultdict(list), {}, {}
    type_counts, hints, normalised = Counter(), [], Counter()
    for internal, node in nodes.items():
        props, labels = dict(node.get('properties') or {}), node.get('labels', [])
        normalised.update(normalise_properties(props))
        bucket = _kind(labels)
        if bucket is None:
            type_counts['unclassified'] += 1
            continue
        object_id = props.get('objectid')
        if not object_id:
            raise JsonlError(f'node {internal}: thiếu objectid')
        props['domainsid'] = domain_sid.get(props.get('domain'))
        entry = {'ObjectIdentifier': object_id, 'Properties': props, 'Aces': [], 'Members': [], 'LocalGroups': [], 'Sessions': {'Results': []}}
        objects[bucket].append(entry)
        bucket_of[internal], by_id[internal] = bucket, entry
        type_counts[bucket] += 1
        if 'Compromised' in labels or props.get('owned') is True:
            hints.append({'objectid': object_id, 'name': props.get('name'), 'type': bucket})
    seen, kept, unsupported, dangling, extended = set(), Counter(), Counter(), 0, []
    for rel in relationships:
        label = rel.get('label')
        start, end = by_id.get(rel['start']['id']), by_id.get(rel['end']['id'])
        if start is None or end is None:
            dangling += 1
            continue
        if label in EXTENDED_RIGHTS:
            extended.append({'principal': start['ObjectIdentifier'], 'object': end['ObjectIdentifier'], 'right': label,
                             'object_type': bucket_of[rel['end']['id']]})
            continue
        if label not in HANDLED:
            unsupported[label] += 1
            continue
        s_id, e_id = start['ObjectIdentifier'], end['ObjectIdentifier']
        if label == 'MemberOf':
            end['Members'].append({'ObjectIdentifier': s_id, 'ObjectType': bucket_of[rel['start']['id']]})
        elif label == 'AdminTo':
            end.setdefault('_admins', []).append({'ObjectIdentifier': s_id})
        elif label == 'HasSession':
            key = (s_id, e_id)
            if key in seen:
                continue
            seen.add(key)
            start['Sessions']['Results'].append({'UserSID': e_id, 'ComputerSID': s_id})
        else:
            end['Aces'].append({'PrincipalSID': s_id, 'RightName': label, 'IsInherited': 'inherited_from' in rel})
        kept[label] += 1
    for computer in objects.get('computers', []):
        admins = computer.pop('_admins', [])
        if admins:
            computer['LocalGroups'] = [{'ObjectIdentifier': f"{computer['ObjectIdentifier']}-544", 'Results': admins}]
    report = {'source': Path(path).name, 'nodes': len(nodes), 'relationships': len(relationships), 'objects_by_type': dict(type_counts),
              'relationships_kept': dict(kept), 'unsupported_relationships': dict(unsupported), 'dangling_relationships': dangling,
              'extended_aces': extended, 'ou_inheritance': inheritance, 'normalised_fields': dict(normalised),
              'entry_hints': hints, 'domains': {name: sid for name, sid in domain_sid.items()}}
    return dict(objects), report
