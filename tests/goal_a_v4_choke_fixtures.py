"""Synthetic topologies (no real data, no demo names or SIDs) for the verified-choke contract tests.

Notation: E = entry user, T = Domain Admins (goal group). GenericAll on a user -> CONTROL_OBJECT; a group G with AdminTo W
-> ADMIN_ACCESS (holder G); a session of user D on W -> SESSION_CREDENTIAL_ACCESS; D MemberOf T satisfies Goal A.
"""
from rladpath.env.goal_a_v3.facts import Facts
from rladpath.env.goal_a_v4.model import GpoFacts

D = 'S-1-5-21-5-5-5'
E, T = D + '-1000', D + '-512'
A1, A2, X1, X2 = D + '-1001', D + '-1002', D + '-1003', D + '-1004'
G, G1, G2 = D + '-1100', D + '-1101', D + '-1102'
W, W1, W2 = D + '-1200', D + '-1201', D + '-1202'
DA, DA1, DA2 = D + '-1300', D + '-1301', D + '-1302'
OTHER_DOMAIN_USER = 'S-1-5-21-6-6-6-1001'

NAMES = {E: 'fx.entry', T: 'DOMAIN ADMINS', A1: 'fx.a1', A2: 'fx.a2', X1: 'fx.x1', X2: 'fx.x2', G: 'FX_ADM', G1: 'FX_ADM1',
         G2: 'FX_ADM2', W: 'FX-HOST', W1: 'FX-HOST1', W2: 'FX-HOST2', DA: 'fx.da', DA1: 'fx.da1', DA2: 'fx.da2'}


def _facts(types, member_of=None, rights=(), admin_to=(), sessions=(), enabled=None):
    en = {k: True for k, t in types.items() if t in ('User', 'Computer')}
    en.update(enabled or {})
    base = Facts(types=types, enabled=en, domain_sid={T: D}, haslaps={}, names={k: v for k, v in NAMES.items() if k in types},
                 member_of=member_of or {}, rights=tuple(rights), admin_to=tuple(admin_to), sessions=tuple(sessions))
    return GpoFacts(base, (), (), frozenset())


def shared_suffix():
    """A. entry -> a1 | a2 (two different first edges), both members of G; G AdminTo W; W session da; da in T.
    The shared suffix ADMIN_ACCESS(G->W) and SESSION(W->da) are the only single-edge chokes."""
    types = {E: 'User', A1: 'User', A2: 'User', DA: 'User', T: 'Group', G: 'Group', W: 'Computer'}
    return _facts(types, {A1: (G,), A2: (G,), DA: (T,)}, rights=[(E, 'GenericAll', A1), (E, 'GenericAll', A2)],
                  admin_to=[(G, W)], sessions=[(W, DA)])


def parallel_disjoint():
    """B. Two fully independent three-action routes: no single-edge choke exists."""
    types = {E: 'User', A1: 'User', A2: 'User', DA1: 'User', DA2: 'User', T: 'Group', G1: 'Group', G2: 'Group',
             W1: 'Computer', W2: 'Computer'}
    return _facts(types, {A1: (G1,), A2: (G2,), DA1: (T,), DA2: (T,)}, rights=[(E, 'GenericAll', A1), (E, 'GenericAll', A2)],
                  admin_to=[(G1, W1), (G2, W2)], sessions=[(W1, DA1), (W2, DA2)])


def two_edge_cut():
    """C. Two one-action routes (entry controls da1 or da2, both in T): only the pair cuts."""
    types = {E: 'User', DA1: 'User', DA2: 'User', T: 'Group'}
    return _facts(types, {DA1: (T,), DA2: (T,)}, rights=[(E, 'GenericAll', DA1), (E, 'GenericAll', DA2)])


def add_member_route():
    """E. entry holds GenericAll on group G (ADD_MEMBER creates entry in G at run time); G AdminTo W; W session da."""
    types = {E: 'User', DA: 'User', T: 'Group', G: 'Group', W: 'Computer'}
    return _facts(types, {DA: (T,)}, rights=[(E, 'GenericAll', G)], admin_to=[(G, W)], sessions=[(W, DA)])


def cyclic():
    """G. entry and a1 control each other (cycle); a1 in G; G AdminTo W; W session da."""
    types = {E: 'User', A1: 'User', DA: 'User', T: 'Group', G: 'Group', W: 'Computer'}
    return _facts(types, {A1: (G,), DA: (T,)}, rights=[(E, 'GenericAll', A1), (A1, 'GenericAll', E)],
                  admin_to=[(G, W)], sessions=[(W, DA)])


def unreachable():
    """H. No route from entry to T."""
    types = {E: 'User', DA: 'User', T: 'Group'}
    return _facts(types, {DA: (T,)})


def already_goal():
    """I. entry is already a member of T."""
    types = {E: 'User', T: 'Group'}
    return _facts(types, {E: (T,)})
