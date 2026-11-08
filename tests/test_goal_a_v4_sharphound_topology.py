"""Synthetic SharpHound-shaped container topology."""
from rladpath.env.goal_a_v4.topology_ingest import topology_from_sharphound


def test_links_child_objects_and_blocked_inheritance():
    loaded={'gpos':[{'ObjectIdentifier':'G','Properties':{}}],
            'ous':[{'ObjectIdentifier':'O','Properties':{},'Links':[{'GUID':'G','IsEnforced':False}],
                    'ChildObjects':[{'ObjectIdentifier':'C','ObjectType':'OU'}]},
                   {'ObjectIdentifier':'C','Properties':{'blocksinheritance':True},
                    'ChildObjects':[{'ObjectIdentifier':'H','ObjectType':'Computer'}]}],
            'computers':[{'ObjectIdentifier':'H','Properties':{'enabled':True}}]}
    t=topology_from_sharphound(loaded)
    assert t.links == (('G','O',False),)
    assert t.contains == (('C','H'),('O','C'))
    assert t.blocked_ous == frozenset({'C'})
