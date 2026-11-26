"""Read the GPO/OU topology present in an ADSynth JSONL export.

This extracts topology only; it does not claim SharpHound parity or construct an
MDP, choose an action slice, or infer missing link or security-filter facts.
"""
from dataclasses import dataclass
import json


@dataclass(frozen=True)
class GpoTopology:
    contains: tuple
    links: tuple
    blocked_ous: frozenset


def topology_from_adsynth(path):
    nodes, relationships = {}, []
    with open(path, encoding='utf8') as stream:
        for number, line in enumerate(stream, 1):
            if not line.strip():
                continue
            obj = json.loads(line)
            if obj.get('type') == 'node':
                key = str(obj['id'])
                if key in nodes:
                    raise ValueError(f'duplicate node id at line {number}')
                nodes[key] = obj
            elif obj.get('type') == 'relationship' and obj.get('label') in ('Contains','GpLink'):
                relationships.append(obj)
    def identifier(key):
        obj = nodes.get(str(key))
        if obj is None:
            raise ValueError(f'topology references missing node: {key}')
        oid = (obj.get('properties') or {}).get('objectid')
        if not isinstance(oid, str) or not oid:
            raise ValueError(f'topology node has invalid objectid: {key}')
        return oid
    contains, links = set(), set()
    for rel in relationships:
        start, end = rel['start']['id'], rel['end']['id']
        a, b = identifier(start), identifier(end)
        if rel['label'] == 'Contains':
            contains.add((a, b))
        else:
            if 'GPO' not in nodes[str(start)].get('labels', ()) or not set(nodes[str(end)].get('labels', ())) & {'OU','Domain'}:
                raise ValueError('unsupported GpLink endpoint types')
            props = rel.get('properties') or {}
            enforced = props.get('enforced')
            if enforced is not None and not isinstance(enforced, bool):
                raise ValueError('enforced must be boolean or absent')
            if 'enabled' in props:
                if not isinstance(props['enabled'], bool):
                    raise ValueError('enabled must be boolean')
                links.add((a,b,enforced,props['enabled']))
            else:
                links.add((a,b,enforced))
    blocked = frozenset((obj.get('properties') or {}).get('objectid') for obj in nodes.values()
                        if 'OU' in obj.get('labels', ()) and (obj.get('properties') or {}).get('blocksInheritance') is True)
    return GpoTopology(tuple(sorted(contains)), tuple(sorted(links, key=repr)), blocked)


def topology_from_sharphound(loaded):
    """Extract Links/ChildObjects/ContainedBy from SharpHound-shaped objects."""
    def canonical(value):
        return value.strip('{}').upper() if isinstance(value,str) else ''
    objects={}
    for kind,rows in loaded.items():
        for row in rows:
            oid=row.get('ObjectIdentifier')
            if isinstance(oid,str) and oid:
                objects.setdefault(canonical(oid),(oid,kind))
    gpos={k:v[0] for k,v in objects.items() if v[1]=='gpos'}
    contains=set(); links=set(); blocked=set()
    for kind,rows in loaded.items():
        for row in rows:
            oid=row.get('ObjectIdentifier')
            if not isinstance(oid,str) or not oid:continue
            props=row.get('Properties') or {}
            if kind=='ous' and (props.get('blocksinheritance') is True or props.get('blocksInheritance') is True):blocked.add(oid)
            parent=row.get('ContainedBy') or {}
            if isinstance(parent,dict) and parent.get('ObjectIdentifier'):
                key=canonical(parent['ObjectIdentifier'])
                if key not in objects:raise ValueError('unknown ContainedBy object')
                contains.add((objects[key][0],oid))
            for child in row.get('ChildObjects') or ():
                key=canonical(child.get('ObjectIdentifier'))
                if key not in objects:raise ValueError('unknown child object')
                contains.add((oid,objects[key][0]))
            for link in row.get('Links') or ():
                key=canonical(link.get('GUID'))
                if key not in gpos:raise ValueError('unknown linked GPO')
                enforce=link.get('IsEnforced')
                if enforce is not None and not isinstance(enforce,bool):raise ValueError('invalid IsEnforced')
                links.add((gpos[key],oid,enforce))
    return GpoTopology(tuple(sorted(contains)),tuple(sorted(links,key=repr)),frozenset(blocked))
