"""Normalize the project's SharpHound-style sample without inventing attacks.

Produces NetworkX node-link JSON plus a handoff audit. This is not a parser for
every SharpHound export version and not an executable RL dataset. Conversion
to ADAction requires reviewed effects/initial-access assumptions from Member 2.
"""
import argparse
import hashlib
import json
from pathlib import Path
import networkx as nx


def normalize(data: dict) -> tuple[nx.MultiDiGraph, dict]:
    graph = nx.MultiDiGraph()
    aliases = {}
    for collection in ['users', 'computers', 'groups', 'gpos']:
        for record in data[collection]:
            identifier = record['ObjectIdentifier']
            if identifier in graph:
                raise ValueError(f'Duplicate object ID: {identifier}')
            graph.add_node(identifier, object_type=collection, **record)
            names = [identifier]
            if 'Name' in record:
                names.append(record['Name'])
            if 'SamAccountName' in record:
                names.extend([record['SamAccountName'], record['SamAccountName']+'@'+data['domain']])
            for name in names:
                key = name.casefold()
                if key in aliases and aliases[key] != identifier:
                    raise ValueError(f'Ambiguous name: {name}')
                aliases[key] = identifier
    unresolved, assumptions = [], []
    enabled_users = [u['ObjectIdentifier'] for u in data['users'] if u.get('Enabled', False)]
    for i, edge in enumerate(data['edges_aces']):
        target = aliases.get(edge['Target'].casefold())
        if edge['Source'] == 'ANY_DOMAIN_USER':
            sources = enabled_users
            assumptions.append({'edge_index': i, 'rule': 'ANY_DOMAIN_USER expands to Enabled users only', 'count': len(sources)})
        else:
            sources = [aliases.get(edge['Source'].casefold())]
        for source in sources:
            if source is None or target is None:
                unresolved.append(edge)
                continue
            graph.add_edge(source, target, relation=edge['EdgeType'], provenance=f'edges_aces[{i}]', **edge)
    for group in data['groups']:
        for member in group['Members']:
            source = aliases.get(member.casefold())
            if source is None:
                unresolved.append({'member': member, 'group': group['Name']})
            else:
                graph.add_edge(source, group['ObjectIdentifier'], relation='MemberOf', provenance='groups.Members')
    # Raw relationships are only an optimistic reachability check; not proof
    # that a route's techniques satisfy ADAction prerequisites.
    targets = [c['ObjectIdentifier'] for c in data['computers'] if c.get('IsDC')]
    entry_name = 'j.nguyen@'+data['domain']
    entry = aliases.get(entry_name.casefold())
    reaches = {t: nx.has_path(graph, entry, t) if entry else None for t in targets}
    audit = {'source_objects': len(graph), 'normalized_relations': graph.number_of_edges(),
             'isolated_objects': len(list(nx.isolates(graph))),
             'relation_counts': {r: sum(e['relation']==r for _,_,e in graph.edges(data=True))
                                 for r in sorted({e['relation'] for _,_,e in graph.edges(data=True)})},
             'unresolved': unresolved, 'assumptions': assumptions,
             'diagnostic_entry_not_selected_for_training': entry_name,
             'raw_reachability_to_dcs': reaches,
             'rl_export_ready': False,
             'required_from_member_2': [
                 'Select entry identity, initial privileges and credentials, target and goal semantics.',
                 'Define prerequisites/effects per relation; HasSPN alone is not account compromise.',
                 'Provide replication-right evidence; AdminTo is not automatically DCSync.',
                 'Provide GPO target scope and missing ACL/session/local-admin links for alternative routes.',
                 'Decide identity-specific credentials; current global credential flags may overgrant on a large graph.']}
    return graph, audit


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', type=Path, default=Path('datasets/sharphound_sample_large.json'))
    parser.add_argument('--output-dir', type=Path, default=Path('artifacts/graph_pipeline'))
    args = parser.parse_args()
    graph, audit = normalize(json.loads(args.input.read_text(encoding='utf-8-sig')))
    audit['source_sha256'] = hashlib.sha256(args.input.read_bytes()).hexdigest()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    (args.output_dir/'ad_graph_normalized.json').write_text(json.dumps(nx.node_link_data(graph, edges='edges'), indent=2))
    (args.output_dir/'handoff_audit.json').write_text(json.dumps(audit, indent=2))
    print(json.dumps(audit, indent=2))


if __name__ == '__main__':
    main()
