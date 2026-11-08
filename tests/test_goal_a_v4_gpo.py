"""Synthetic-only Goal A v4 transition tests."""
import pytest

from rladpath.env.goal_a_v3.facts import Facts
from rladpath.env.goal_a_v4.model import GpoFacts, V4Base

# Self-contained synthetic IDs keep the test independent of active research datasets.
S = {'domain': 'S-1-5-21-1-2-3', 'entry': 'S-1-5-21-1-2-3-1000',
     'target': 'S-1-5-21-1-2-3-512', 'user': 'S-1-5-21-1-2-3-1001',
     'host': 'S-1-5-21-1-2-3-1002', 'gpo': 'GPO-SYNTHETIC-1', 'ou': 'OU-SYNTHETIC-1'}


def make_base(right='GenericWrite', *, linked=True, host_enabled=True, nested=False, blocked=False):
    e,t,u,h,g,o = (S[k] for k in ('entry','target','user','host','gpo','ou'))
    child='OU-SYNTHETIC-CHILD'
    types={e:'User',t:'Group',u:'User',h:'Computer',g:'GPO',o:'OU',child:'OU'}
    f=Facts(types=types, enabled={e:True,u:True,h:host_enabled}, domain_sid={t:S['domain']},
            haslaps={}, names={}, member_of={u:(t,)}, rights=() if right is None else ((e,right,g),),
            admin_to=(),sessions=((h,u),))
    edges=((o,child),(child,h)) if nested else ((o,h),)
    return V4Base(GpoFacts(f, edges, ((g,o,False),) if linked else (), frozenset({child}) if blocked else frozenset()),e,t,8)


def apply(base,state,kind):
    matches=[a for a in base.get_available_actions(state) if base.actions_dict[a]['type']==kind]
    assert len(matches)==1, (kind,matches)
    return base.successor(state,matches[0])


@pytest.mark.parametrize('right', ['GenericWrite','GenericAll','WriteDacl','Owns','WriteOwner'])
def test_gpo_chain_reaches_goal_only_after_all_steps(right):
    base=make_base(right); state=base.initial_state()
    if right=='WriteOwner': state=apply(base,state,'TAKE_OWNERSHIP')
    if right in ('WriteDacl','Owns','WriteOwner'): state=apply(base,state,'GRANT_RIGHT')
    for kind in ('CONTROL_GPO','MODIFY_GPO','GPO_APPLY_HOST','SESSION_CREDENTIAL_ACCESS'):
        assert not base.is_goal(state)
        state=apply(base,state,kind)
    assert base.is_goal(state)


@pytest.mark.parametrize('options', [dict(right=None),dict(linked=False),dict(host_enabled=False),dict(nested=True,blocked=True)])
def test_no_goal_when_chain_missing(options):
    base=make_base(**options); state=base.initial_state()
    if options.get('right') is None and 'right' in options:
        assert not any(base.actions_dict[a]['type']=='CONTROL_GPO' for a in base.get_available_actions(state)); return
    state=apply(base,state,'CONTROL_GPO'); state=apply(base,state,'MODIFY_GPO')
    assert not any(base.actions_dict[a]['type']=='GPO_APPLY_HOST' for a in base.get_available_actions(state))
    assert not base.is_goal(state)


def test_nested_scope_and_action_identity_are_deterministic():
    left=make_base(nested=True); right=make_base(nested=True)
    s1=left.initial_state(); s2=right.initial_state()
    for kind in ('CONTROL_GPO','MODIFY_GPO','GPO_APPLY_HOST'):
        a1=[a for a in left.get_available_actions(s1) if left.actions_dict[a]['type']==kind]
        a2=[a for a in right.get_available_actions(s2) if right.actions_dict[a]['type']==kind]
        assert a1==a2 and len(a1)==1
        s1=left.successor(s1,a1[0]); s2=right.successor(s2,a2[0])


def test_canonical_key_distinguishes_gpo_capabilities():
    from dataclasses import replace
    base=make_base()
    initial=base.initial_state()
    changed=replace(initial, controlled_gpos=frozenset({S['gpo']}))
    assert initial.canonical_sort_key() != changed.canonical_sort_key()


def test_disabled_link_does_not_apply():
    from dataclasses import replace
    base=make_base()
    gpo_facts=replace(base.gpo_facts, links=((S['gpo'],S['ou'],False,False),))
    base=V4Base(gpo_facts,S['entry'],S['target'],8)
    state=apply(base,base.initial_state(),'CONTROL_GPO')
    state=apply(base,state,'MODIFY_GPO')
    assert not any(base.actions_dict[a]['type']=='GPO_APPLY_HOST' for a in base.get_available_actions(state))


def test_gpo_apply_action_exposes_ou_scope_for_replay_and_display():
    base=make_base(nested=True);state=base.initial_state()
    state=apply(base,state,'CONTROL_GPO');state=apply(base,state,'MODIFY_GPO')
    action=next(a for a in base.get_available_actions(state) if base.actions_dict[a]['type']=='GPO_APPLY_HOST')
    assert base.actions_dict[action]['scope_path']==[S['ou'],'OU-SYNTHETIC-CHILD',S['host']]
