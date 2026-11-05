"""The candidate universe for a large graph (R3): an assumed-breach question instead of every entry x every target.

On a 50 000-node ADSynth graph the full universe is ~15 000 entries x ~48 000 targets = ~716 million pairs (measured), far beyond what can be analysed. The question
asked here is the defender's one: *if one of these accounts is compromised, which routes reach a privileged object, and where can they be cut?*

* Entries: only accounts the data itself marks as compromised/owned (the export's `Compromised` label or `owned: true`), or ids the user names explicitly.
  They still go through the normal entry gate (`task_scope.entry_assessment`); a rejected one is reported with its reason.
* Targets: objects whose security class comes from their IDENTITY (well-known tier-0 / high-privilege SIDs, the domain object). The source's own `highvalue`
  flag is not used to choose targets here: ADSynth sets it on ~24% of all nodes (11 559 of 48 286 in the hard graph), so it does not single out anything.
* With the scaled action catalogue (`actions.scaled_catalog`, OBJECT_CONTROL only) a target whose goal mode needs tickets is excluded with a reason code instead of
  being searched over a catalogue that lacks the actions it needs.
* Entry gate (`membership_aware_entry_v1`, used only by this universe; the default Auto gate is unchanged):
  - an entry has an outgoing action if it, OR a group it belongs to through MemberOf, is the source of an action -- the same effective-privilege rule the
    simulator applies (`AttackPathEnv.get_effective_privileges`), so the gate no longer rejects an account whose rights come from its groups;
  - it is "already privileged" only by IDENTITY: membership (MemberOf closure) of a tier-0 / high-privilege group recognised by SID. The source `highvalue`
    flag is kept as a warning (`source_highvalue_flag`) and never rejects.
  - v2: an ADD_MEMBER action granted through a group (`permission_mode: via_group_membership`) is listed by the protected builder once per enabled user,
    with "actor belongs to the permission holder" checked only when it runs. Its source for this gate is therefore the permission holder, not every user
    (with v1 every enabled user counted as an action source once any group held AddMember, measured on ad_medium with OU inheritance: 1 776 / 1 776).
Nothing is chosen by a name, a dataset id or a hash; the same rule applies to any graph.
"""
from __future__ import annotations

import networkx as nx

from rladpath.experiment_v2 import lazy_universe, task_scope

IDENTITY_TARGET_CLASSES = ('tier0_group', 'high_privilege_group', 'domain_object')
SCALED_CATALOG_EXCLUSIONS = {'TGS_ACQUIRED': 'goal_needs_full_kerberoast_catalog', 'TICKET_OBTAINED': 'goal_needs_full_kerberoast_catalog'}
ENTRY_RULE = 'membership_aware_entry_v2'


def action_origin(action):
    """The principal whose rights an action uses: the permission holder for a group-granted ADD_MEMBER, else `task_scope`'s source rule."""
    if action.get('type') == 'ADD_MEMBER' and action.get('permission_mode') == 'via_group_membership':
        return action.get('permission_holder')
    return action.get('actor', action.get('source')) if action.get('type') == 'ADD_MEMBER' else action.get('source')


def action_sources(actions):
    return {action_origin(a) for a in actions.values()}


def _membership_closure(graph, node):
    view = nx.subgraph_view(graph, filter_edge=lambda u, v, k: graph.edges[u, v, k].get('relation') == 'MemberOf')
    return nx.descendants(view, node) if node in view else set()


def membership_aware_entry(graph, actions, node, sources=None):
    """Entry gate for the assumed-breach universe. Same output shape as `task_scope.entry_assessment`."""
    data = graph.nodes.get(node)
    if data is None:
        return {'id': node, 'type': None, 'assurance': 'unknown', 'eligible': False, 'rejections': ['not_found'], 'warnings': [], 'evidence': {}}
    sources = action_sources(actions) if sources is None else sources
    groups = _membership_closure(graph, node)
    rejections, warnings = [], []
    if data.get('type') not in task_scope.ENTRY_KINDS:
        rejections.append('unsupported_entry_type')
    if data.get('type') == 'User' and data.get('enabled') is False:
        rejections.append('disabled_account')
    via = sorted(g for g in groups if g in sources)
    if node not in sources and not via:
        rejections.append('no_outgoing_action')
    privileged = task_scope._privileged_groups(graph, node)
    if privileged:
        rejections.append('known_privileged')
    if data.get('highvalue') is True:
        warnings.append('source_highvalue_flag')
    return {'id': node, 'name': data.get('name', node), 'type': data.get('type'),
            'assurance': 'rejected_known_privileged' if privileged else 'no_known_privileged_signal', 'eligible': not rejections,
            'rejections': rejections, 'warnings': warnings,
            'evidence': {'privileged_groups': privileged, 'direct_action_source': node in sources, 'action_source_groups': via[:20],
                         'action_source_group_count': len(via)}}


def evidence_entries(report):
    """Entry ids the export marks as compromised (from `neo4j_jsonl.convert`'s report), in a stable order."""
    return sorted({hint['objectid'] for hint in report.get('entry_hints', [])})


def build(graph, actions, entries, *, target_classes=IDENTITY_TARGET_CLASSES, scaled_catalog=True):
    if not entries:
        raise ValueError('an assumed-breach universe needs at least one entry; none was marked in the data or named by the user')
    scope = {'entries': list(entries), 'target_classes': list(target_classes), 'entry_rule': ENTRY_RULE,
             'excluded_goal_modes': dict(SCALED_CATALOG_EXCLUSIONS) if scaled_catalog else {}}
    sources = action_sources(actions)
    return lazy_universe.build_lazy_universe(graph, actions, scope=scope,
                                             entry_assess=lambda g, a, n: membership_aware_entry(g, a, n, sources=sources))
