"""SPN facts are derived only from enabled synthetic User objects."""
from rladpath.env.goal_a_v4.facts import spn_users_from_loaded


def test_spn_fact_requires_enabled_and_nonempty_spn():
    users=[{'ObjectIdentifier':'good','Properties':{'enabled':True,'serviceprincipalnames':['svc/x']}},
           {'ObjectIdentifier':'empty','Properties':{'enabled':True,'hasspn':True,'serviceprincipalnames':[]}},
           {'ObjectIdentifier':'disabled','Properties':{'enabled':False,'serviceprincipalnames':['svc/y']}},
           {'ObjectIdentifier':'blank','Properties':{'enabled':True,'serviceprincipalnames':[' ']}},
           {'ObjectIdentifier':'string','Properties':{'enabled':True,'serviceprincipalnames':'svc/z'}}]
    assert spn_users_from_loaded({'users':users})==('good','string')
