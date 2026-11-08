"""Synthetic topology-only slice and original transition replay."""
from dataclasses import replace

import pytest

from rladpath.env.goal_a_v3.facts import Facts
from rladpath.env.goal_a_v3.reachability import bounded_shortest_distance
from rladpath.env.goal_a_v4.model import GpoFacts, V4Base
from rladpath.env.goal_a_v4.slice import build_goal_slice, replay_full_witness
from test_goal_a_v4_gpo import S, make_base


def test_irrelevant_gpo_excluded_and_useful_gpo_retained():
    base=make_base()
    irrelevant='GPO-SYNTHETIC-IRRELEVANT'
    facts=replace(base.facts,types={**base.facts.types,irrelevant:'GPO'},rights=base.facts.rights+((S['entry'],'GenericWrite',irrelevant),))
    v4=GpoFacts(facts,base.gpo_facts.contains,base.gpo_facts.links,base.gpo_facts.blocked_ous)
    sliced,cert=build_goal_slice(v4,S['entry'],S['target'],8)
    actions=sliced.get_available_actions(sliced.initial_state())
    assert not any(sliced.actions_dict[a]['target']==irrelevant for a in actions)
    assert any(sliced.actions_dict[a]['target']==S['gpo'] for a in actions)
    assert irrelevant in cert['excluded_gpos'] and S['gpo'] in cert['included_gpos']
    assert len(cert['facts_sha256'])==64


def test_computer_entry_dynamic_user_counterexample_is_preserved():
    d='S-1-5-21-11-12-13'; c=d+'-1000'; u=d+'-1001'; g=d+'-512'
    f=Facts(types={c:'Computer',u:'User',g:'Group'},enabled={c:True,u:True},domain_sid={g:d},
            haslaps={},names={},member_of={},rights=((c,'GenericAll',u),(c,'AddMember',g)),admin_to=(),sessions=())
    f4=GpoFacts(f,(),(),frozenset())
    sliced,_=build_goal_slice(f4,c,g,3)
    assert bounded_shortest_distance(V4Base(f4,c,g,3),3)[0] == 2
    assert bounded_shortest_distance(sliced,3)[0] == 2


def test_irrelevant_user_without_goal_dependencies_is_pruned():
    d='S-1-5-21-11-12-13'; entry=d+'-1000'; unused=d+'-1001'; target=d+'-512'
    f=Facts(types={entry:'User',unused:'User',target:'Group'},enabled={entry:True,unused:True},domain_sid={target:d},
            haslaps={},names={},member_of={},rights=((entry,'GenericAll',unused),),admin_to=(),sessions=())
    f4=GpoFacts(f,(),(),frozenset())
    full=V4Base(f4,entry,target,3)
    sliced,cert=build_goal_slice(f4,entry,target,3)
    assert len(full.get_available_actions(full.initial_state()))==1
    assert sliced.get_available_actions(sliced.initial_state())==[]


def test_slice_witness_replays_on_full_model_and_rejects_stop():
    base=make_base()
    sliced,_=build_goal_slice(base.gpo_facts,S['entry'],S['target'],8)
    state=sliced.initial_state(); witness=[]
    for kind in ('CONTROL_GPO','MODIFY_GPO','GPO_APPLY_HOST','SESSION_CREDENTIAL_ACCESS'):
        action=next(a for a in sliced.get_available_actions(state) if sliced.actions_dict[a]['type']==kind)
        witness.append(action); state=sliced.successor(state,action)
    final=replay_full_witness(base.gpo_facts,S['entry'],S['target'],8,witness)
    assert base.is_goal(final)
    with pytest.raises(ValueError): replay_full_witness(base.gpo_facts,S['entry'],S['target'],8,['__GOAL_A_V3_VOLUNTARY_STOP__'])
