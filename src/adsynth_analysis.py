"""Shared ADSynth target identification and directed reachability helpers."""

import warnings
from collections.abc import Iterable

import networkx as nx


def find_domain_admin_nodes(graph: nx.MultiDiGraph) -> list[str]:
    """Identify Domain Admin groups by the exact objectid suffix, not name or ID."""
    targets = []
    for node_id, attrs in graph.nodes(data=True):
        objectid = attrs.get("objectid")
        if (attrs.get("node_type") == "Group"
                and isinstance(objectid, str) and objectid.endswith("-512")):
            targets.append(node_id)
            name = attrs.get("name")
            if not isinstance(name, str) or not name.startswith("DOMAIN ADMINS@"):
                warnings.warn(
                    f"Domain Admin target {node_id!r} has unexpected name {name!r}; "
                    "expected a name starting with 'DOMAIN ADMINS@'. "
                    "Target retained based on Group type and objectid suffix '-512'.",
                    UserWarning,
                    stacklevel=2,
                )
    if not targets:
        raise ValueError(
            "No Domain Admin targets found: expected node_type='Group' "
            "with a string objectid ending exactly in '-512'."
        )
    return targets


def find_nodes_reaching_targets(
    graph: nx.MultiDiGraph,
    target_ids: Iterable[str],
    include_targets: bool = False,
) -> set[str]:
    """Union directed ancestors, excluding all target nodes unless requested."""
    targets = set(target_ids)
    for target in targets:
        if target not in graph:
            raise ValueError(f"Target {target!r} does not exist in graph")
    reachable = set()
    for target in targets:
        reachable.update(nx.ancestors(graph, target))
    return reachable | targets if include_targets else reachable - targets


