"""AdminTo comes from the identity of the local Administrators group, never from its display name."""
from rladpath.graph.capability_graph import build_multigraph

DOM = 'S-1-5-21-1-2-3'
COMP, USER, OTHER, GROUP = f'{DOM}-1122', f'{DOM}-1200', f'{DOM}-1201', f'{DOM}-1300'


def graph(local_groups, comp_id=COMP):
    data = {'users': [{'ObjectIdentifier': USER, 'Properties': {'name': 'U@LAB'}},
                      {'ObjectIdentifier': OTHER, 'Properties': {'name': 'O@LAB'}}],
            'groups': [{'ObjectIdentifier': GROUP, 'Properties': {'name': 'G@LAB'}, 'Members': []}],
            'computers': [{'ObjectIdentifier': comp_id, 'Properties': {'name': 'C@LAB'}, 'LocalGroups': local_groups}]}
    return build_multigraph(data, 'a3-capabilities-v2')


def admin_edges(g):
    return {(u, v) for u, v, d in g.edges(data=True) if d.get('relation') == 'AdminTo'}


def lg(identifier, name, *members):
    return {'ObjectIdentifier': identifier, 'Name': name, 'Results': [{'ObjectIdentifier': m} for m in members]}


def test_the_real_local_administrators_group_grants_admin():
    assert admin_edges(graph([lg(f'{COMP}-544', 'ADMINISTRATORS@C', USER)])) == {(USER, COMP)}


def test_a_localised_or_renamed_real_group_still_grants_admin():
    assert admin_edges(graph([lg(f'{COMP}-544', 'ADMINISTRATEURS@C', USER)])) == {(USER, COMP)}
    assert admin_edges(graph([lg(f'{COMP}-544', 'renamed-local-group', USER)])) == {(USER, COMP)}


def test_a_different_group_whose_name_contains_administrators_grants_nothing():
    assert admin_edges(graph([lg(f'{COMP}-1002', 'ADMINISTRATORS (BUILT-IN)@C', OTHER)])) == set()
    assert admin_edges(graph([lg(f'{COMP}-555', 'Remote Administrators', OTHER)])) == set()


def test_an_identifier_that_only_ends_with_544_is_not_enough():
    assert admin_edges(graph([lg('S-1-5-21-9-9-9-9999-544', 'ADMINISTRATORS@X', OTHER)])) == set()
    assert admin_edges(graph([lg('not-a-sid-544', 'ADMINISTRATORS@X', OTHER)])) == set()
    assert admin_edges(graph([lg(f'{COMP}-1544', 'ADMINISTRATORS@C', OTHER)])) == set()


def test_the_builtin_administrators_identifier_form_is_still_recognised():
    assert admin_edges(graph([lg('LAB.LOCAL-S-1-5-32-544', 'IGNOREME', USER)])) == {(USER, COMP)}


def test_missing_metadata_is_not_an_admin_grant():
    assert admin_edges(graph([{'Results': [{'ObjectIdentifier': USER}]}])) == set()
    assert admin_edges(graph([{'ObjectIdentifier': None, 'Name': 'Administrators',
                               'Results': [{'ObjectIdentifier': USER}]}])) == set()


def test_duplicate_records_do_not_invent_extra_evidence():
    g = graph([lg(f'{COMP}-544', 'A', USER, USER), lg(f'{COMP}-544', 'A', USER)])
    assert admin_edges(g) == {(USER, COMP)}


def test_the_parser_version_changed_so_a_cache_built_by_the_old_rule_is_not_reused():
    from rladpath import graph_cache
    assert graph_cache.PARSER_VERSION != 'sharphound-loader-v1'
