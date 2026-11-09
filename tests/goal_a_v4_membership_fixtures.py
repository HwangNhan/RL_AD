"""Small synthetic ACL+session tasks (no real data) shaped like the MemberOf demos, for graph-provenance tests.

demo1_like(): entry --GenericAll--> svc ; svc --MemberOf--> G ; G --AdminTo--> WIN ; WIN --HasSession--> da ; da --MemberOf--> DA
  d* = 3 modeled actions (CONTROL_OBJECT, ADMIN_ACCESS, SESSION_CREDENTIAL_ACCESS); 2 supporting memberships.
"""
from rladpath.env.goal_a_v3.facts import Facts
from rladpath.env.goal_a_v4.model import GpoFacts

D = 'S-1-5-21-9-9-9'
ENTRY, SVC, DA, T = D + '-1000', D + '-1001', D + '-1002', D + '-512'
G, WIN = D + '-1100', D + '-1200'            # G = admin group of WIN ; WIN = computer
G2 = D + '-1101'                             # a second group, for nested-membership tests
ALT = D + '-1003'                            # a second account that also reaches G, for tie-break tests


def _facts(types, enabled, member_of, rights=(), admin_to=(), sessions=()):
    names = {ENTRY: 'rld.entry', SVC: 'rld.svc', DA: 'rld.da', T: 'DOMAIN ADMINS', G: 'GG_W02_ADM', G2: 'GG_MID',
             WIN: 'RLAD-WIN02', ALT: 'rld.alt'}
    base = Facts(types=types, enabled=enabled, domain_sid={T: D}, haslaps={}, names=names,
                 member_of=member_of, rights=tuple(rights), admin_to=tuple(admin_to), sessions=tuple(sessions))
    return GpoFacts(base, (), (), frozenset())


def demo1_like():
    types = {ENTRY: 'User', SVC: 'User', DA: 'User', T: 'Group', G: 'Group', WIN: 'Computer'}
    enabled = {ENTRY: True, SVC: True, DA: True, WIN: True}
    member_of = {SVC: (G,), DA: (T,)}
    return _facts(types, enabled, member_of,
                  rights=[(ENTRY, 'GenericAll', SVC)], admin_to=[(G, WIN)], sessions=[(WIN, DA)])


def nested():
    """svc is in G2, G2 is in G, and G holds AdminTo: the chain svc -> G2 -> G must emit two direct edges."""
    types = {ENTRY: 'User', SVC: 'User', DA: 'User', T: 'Group', G: 'Group', G2: 'Group', WIN: 'Computer'}
    enabled = {ENTRY: True, SVC: True, DA: True, WIN: True}
    member_of = {SVC: (G2,), G2: (G,), DA: (T,)}
    return _facts(types, enabled, member_of,
                  rights=[(ENTRY, 'GenericAll', SVC)], admin_to=[(G, WIN)], sessions=[(WIN, DA)])


def two_accounts():
    """entry controls both svc and alt in one step is impossible, but both are members of G; after controlling svc the
    anchor is svc (1 edge). This checks the shortest/tie-break selection stays deterministic."""
    types = {ENTRY: 'User', SVC: 'User', ALT: 'User', DA: 'User', T: 'Group', G: 'Group', WIN: 'Computer'}
    enabled = {ENTRY: True, SVC: True, ALT: True, DA: True, WIN: True}
    member_of = {SVC: (G,), ALT: (G,), DA: (T,)}
    return _facts(types, enabled, member_of,
                  rights=[(ENTRY, 'GenericAll', SVC), (ENTRY, 'GenericAll', ALT)],
                  admin_to=[(G, WIN)], sessions=[(WIN, DA)])
