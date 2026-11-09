"""Small synthetic ACL tasks (no real data) for the fixed-H8 demo contract tests.

chain(2): entry --GenericAll--> user --GenericAll--> Domain Admins            (d* = 2: CONTROL_OBJECT, ADD_MEMBER)
chain(3): entry --WriteDacl--> user --GenericAll--> Domain Admins             (d* = 3: GRANT_RIGHT, CONTROL_OBJECT, ADD_MEMBER)
branch(): two routes, so methods can differ once the horizon is not forced to d*+1.
"""
from rladpath.env.goal_a_v3.facts import Facts
from rladpath.env.goal_a_v4.model import GpoFacts

D = 'S-1-5-21-7-7-7'
E, U, V, T = D + '-1100', D + '-1101', D + '-1102', D + '-512'


def _facts(types, rights):
    names = {E: 'ENTRY@LAB', U: 'HOP@LAB', V: 'ALT@LAB', T: 'DOMAIN ADMINS@LAB'}
    f = Facts(types=types, enabled={k: True for k, t in types.items() if t == 'User'}, domain_sid={T: D},
              haslaps={}, names=names, member_of={}, rights=tuple(rights), admin_to=(), sessions=())
    return GpoFacts(f, (), (), frozenset())


def chain(d_star):
    first = {2: 'GenericAll', 3: 'WriteDacl'}[d_star]
    return _facts({E: 'User', U: 'User', T: 'Group'}, [(E, first, U), (U, 'GenericAll', T)])


def branch():
    return _facts({E: 'User', U: 'User', V: 'User', T: 'Group'},
                  [(E, 'GenericAll', U), (U, 'GenericAll', T), (E, 'WriteDacl', V), (V, 'GenericAll', T)])
