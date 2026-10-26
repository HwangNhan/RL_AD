"""Shared A3 actor and ticket predicates used by catalog, transitions and loader."""


def supports_self_add(graph, node):
    return graph.nodes.get(node, {}).get('type') in ('User', 'Computer')


def authenticated_user(graph, node):
    account = graph.nodes.get(node, {})
    domain = account.get('domain_sid')
    return (account.get('type') == 'User' and account.get('enabled') is True
            and isinstance(domain, str) and isinstance(node, str)
            and graph.nodes.get(domain, {}).get('type') == 'Domain'
            and node.startswith(domain + '-'))


def ticket_target(graph, node):
    account = graph.nodes.get(node, {})
    return authenticated_user(graph, node) and bool(account.get('hasspn') or account.get('serviceprincipalnames'))
