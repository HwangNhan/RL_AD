"""Input facts of action model a3-capabilities-v3-goal-a, read the SAME way for the research dataset and a SharpHound upload.

Both pipelines end in SharpHound-shaped `loaded_data` and then go through `facts_from_loaded_data`, so one fixture gives one set of
facts whichever way it came in (catalog alignment by construction, tested in tests/test_goal_a_v3_*).

* Nodes, MemberOf (Groups.Members + PrimaryGroupSID), AdminTo (computer RID-544 local group) and HasSession are taken from the
  protected v2 reader `graph.capability_graph.build_multigraph` (unchanged), so v3 reads them exactly as v2 does.
* ACL rights are read straight from every object's `Aces` for the rights of RIGHTS (the v2 reader keeps only some of them).
* `haslaps` must be a JSON boolean True; anything else is False.

Research only (`research_loaded_data`): the ADSynth export is converted by the protected `neo4j_jsonl.convert` WITHOUT its OU
inheritance; the extended rights it sets aside are put back into `Aces`; then OU inheritance is applied the v3 way
(SPEC_AMENDMENT_1): an ACL edge on an OU (isacl True) is copied to every descendant reached through Contains (stopping at an OU
with blocksInheritance) iff its `inheritanceType` is "All" (an absent field is UNKNOWN and is not inherited); a non-ACL assignment
on an OU (isacl False: AdminTo, ReadLAPSPassword) is applied to the descendant computers.
SharpHound already writes inherited ACEs on the child objects, so the upload path needs no such step.

Nothing here reads a probability, a reward, a Q value or a DP value.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field

RIGHTS = frozenset({'AddMember', 'AddSelf', 'GenericAll', 'GenericWrite', 'WriteDacl', 'WriteOwner', 'Owns', 'ForceChangePassword', 'AllExtendedRights',
                    'AddKeyCredentialLink', 'ReadLAPSPassword'})


@dataclass(frozen=True)
class Facts:
    types: dict
    enabled: dict
    domain_sid: dict
    haslaps: dict
    names: dict
    member_of: dict            # principal -> tuple of groups (static)
    rights: tuple              # sorted unique (holder, right, target)
    admin_to: tuple            # sorted unique (holder, computer)
    sessions: tuple            # sorted unique (computer, user)
    notes: dict = field(default_factory=dict)


def facts_from_loaded_data(loaded_data):
    from rladpath.graph.capability_graph import build_multigraph
    graph = build_multigraph(loaded_data, action_model_version='a3-capabilities-v2')
    nodes = {n: d for n, d in graph.nodes(data=True) if d.get('type') != 'Virtual'}
    member_of, admin_to, sessions = defaultdict(set), set(), set()
    for u, v, d in graph.edges(data=True):
        if u not in nodes or v not in nodes:
            continue
        rel = d.get('relation')
        if rel == 'MemberOf':
            member_of[u].add(v)
        elif rel == 'AdminTo':
            admin_to.add((u, v))
        elif rel == 'HasSession':
            sessions.add((u, v))
    haslaps, rights, skipped = {}, set(), Counter()
    for objects in loaded_data.values():
        for obj in objects:
            oid = obj.get('ObjectIdentifier')
            if oid not in nodes:
                continue
            if (obj.get('Properties') or {}).get('haslaps') is True:
                haslaps[oid] = True
            for ace in obj.get('Aces') or []:
                right, holder = ace.get('RightName'), ace.get('PrincipalSID')
                if right not in RIGHTS:
                    skipped[f'right_not_modelled:{right}'] += 1
                    continue
                if holder not in nodes or holder == oid:
                    skipped['holder_unknown_or_self'] += 1
                    continue
                rights.add((holder, right, oid))
    return Facts(types={n: d.get('type') for n, d in nodes.items()}, enabled={n: d.get('enabled') is True for n, d in nodes.items()},
                 domain_sid={n: d.get('domain_sid') for n, d in nodes.items()}, haslaps={n: haslaps.get(n, False) for n in nodes},
                 names={n: d.get('name') for n, d in nodes.items()}, member_of={k: tuple(sorted(v)) for k, v in member_of.items()},
                 rights=tuple(sorted(rights)), admin_to=tuple(sorted(admin_to)), sessions=tuple(sorted(sessions)), notes={'aces_skipped': dict(skipped)})


def research_loaded_data(path):
    """(loaded_data, report) of an ADSynth Neo4j-JSONL export with v3 OU inheritance (see module docstring)."""
    from rladpath.data import neo4j_jsonl
    loaded, report = neo4j_jsonl.convert(path, inherit_ou_aces=False)
    by_oid = {obj['ObjectIdentifier']: obj for objects in loaded.values() for obj in objects}
    put_back = Counter()
    for ace in report['extended_aces']:
        target = by_oid.get(ace['object'])
        if target is not None:
            target['Aces'].append({'PrincipalSID': ace['principal'], 'RightName': ace['right'], 'IsInherited': False})
            put_back[ace['right']] += 1
    nodes, relationships = neo4j_jsonl.read(path)
    children = defaultdict(list)
    for rel in relationships:
        if rel.get('label') == 'Contains' and rel['start']['id'] in nodes and rel['end']['id'] in nodes:
            children[rel['start']['id']].append(rel['end']['id'])
    oid = lambda internal: (nodes[internal].get('properties') or {}).get('objectid')  # noqa: E731
    inherited, not_inherited = Counter(), Counter()
    for rel in relationships:
        label, ou = rel.get('label'), rel['end']['id']
        if label not in RIGHTS | {'AdminTo'} or ou not in nodes or 'OU' not in nodes[ou].get('labels', ()):
            continue
        props = rel.get('properties') or {}
        kind = props.get('inheritanceType', '<absent>')
        # SPEC_AMENDMENT_1: inheritance flags govern ACL edges only (isacl True): inherit iff inheritanceType == "All"; an absent field is
        # UNKNOWN and is not inherited. A non-ACL assignment on an OU (isacl False: AdminTo, ReadLAPSPassword in ad_r3) is applied to the
        # descendant computers, as v2 did, still stopping at blocksInheritance.
        if props.get('isacl') is True and kind != 'All':
            not_inherited[f'{label}:{kind}'] += 1
            continue
        holder = oid(rel['start']['id'])
        for child in neo4j_jsonl._descendants(children, nodes, ou):
            target = by_oid.get(oid(child))
            if target is None or holder is None:
                continue
            if label in ('AdminTo', 'ReadLAPSPassword') and 'Computer' not in nodes[child].get('labels', ()):
                continue
            if label == 'AdminTo':
                group_id = f"{target['ObjectIdentifier']}-544"
                groups = target.setdefault('LocalGroups', [])
                group = next((g for g in groups if g.get('ObjectIdentifier') == group_id), None)
                if group is None:
                    group = {'ObjectIdentifier': group_id, 'Results': []}
                    groups.append(group)
                if not any(r.get('ObjectIdentifier') == holder for r in group['Results']):
                    group['Results'].append({'ObjectIdentifier': holder})
            else:
                target['Aces'].append({'PrincipalSID': holder, 'RightName': label, 'IsInherited': True})
            inherited[label] += 1
    report = {**{k: v for k, v in report.items() if k != 'extended_aces'}, 'extended_aces_put_back': dict(put_back),
              'v3_ou_inheritance': {'rule': 'SPEC_AMENDMENT_1: ACL edges (isacl True) inherit iff inheritanceType == All (absent = not inherited); '
                                            'non-ACL OU assignments (AdminTo, ReadLAPSPassword) apply to descendant computers; through Contains, stop at blocksInheritance',
                                    'inherited_by_right': dict(inherited), 'inherited_total': sum(inherited.values()), 'ou_aces_not_inherited': dict(not_inherited)}}
    return loaded, report
