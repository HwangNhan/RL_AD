"""Upload-side tolerance for one known incomplete-topology pattern in real SharpHound archives.

SharpHound can export a container whose ContainedBy points at a system parent that the collector did not export
(seen in CN=Configuration: OPTIONAL FEATURES / QUERY-POLICIES under CN=DIRECTORY SERVICE, parent ObjectType "Base").
The locked V4 parser (env/goal_a_v4/topology_ingest.py, part of the hashed model source) is closed-world and rejects the
whole dataset for it. This module does not touch that parser: it hands the parser a view of the upload in which exactly
those dangling references are dropped, and reports each one as a structured warning.

Scope (deliberately narrow): only rows of the `containers` collection whose ContainedBy has ObjectType "Base" and whose
parent is absent from every collection. Everything else still goes to the parser unchanged and fails closed as before:
a missing OU/Domain/other parent, unknown ChildObjects, unknown linked GPOs, bad IsEnforced, malformed IDs.
No node or edge is invented; the stored upload, its SHA-256 and the ZIP are never modified.
"""
from __future__ import annotations

from rladpath.env.goal_a_v4.facts import facts_from_sharphound

POLICY_VERSION = 'sharphound-dangling-base-containedby-v1'


def _canonical(value):
    return value.strip('{}').upper() if isinstance(value, str) else ''


def tolerate_dangling_base_containment(loaded):
    """Return (view, warnings). `view` shares every untouched row with `loaded`; affected rows are shallow copies whose
    ContainedBy is removed. `loaded` itself is never mutated. Warnings are sorted, so the result is deterministic."""
    present = {_canonical(row.get('ObjectIdentifier')) for rows in loaded.values() for row in rows
               if isinstance(row, dict) and isinstance(row.get('ObjectIdentifier'), str) and row.get('ObjectIdentifier')}
    warnings = []
    view = dict(loaded)
    rows = loaded.get('containers')
    if isinstance(rows, list):
        patched = []
        for row in rows:
            parent = row.get('ContainedBy') if isinstance(row, dict) else None
            if (isinstance(parent, dict) and parent.get('ObjectType') == 'Base' and isinstance(parent.get('ObjectIdentifier'), str)
                    and parent['ObjectIdentifier'] and _canonical(parent['ObjectIdentifier']) not in present
                    and isinstance(row.get('ObjectIdentifier'), str) and row['ObjectIdentifier']):
                copy = dict(row)
                copy.pop('ContainedBy')
                patched.append(copy)
                warnings.append({'code': 'dangling_contained_by', 'collection': 'containers',
                                 'objectIdentifier': row['ObjectIdentifier'], 'parentIdentifier': parent['ObjectIdentifier'],
                                 'parentType': parent['ObjectType'],
                                 'objectName': (row.get('Properties') or {}).get('name')})
            else:
                patched.append(row)
        view['containers'] = patched
    warnings.sort(key=lambda w: (w['objectIdentifier'], w['parentIdentifier']))
    return view, warnings


def facts_with_warnings(loaded):
    """Parse an upload with the policy applied. Any other topology problem still raises ValueError from the parser."""
    view, warnings = tolerate_dangling_base_containment(loaded)
    return facts_from_sharphound(view), warnings
