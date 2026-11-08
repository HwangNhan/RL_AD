"""proposal_alignment_final_v1: goal A (DOMAIN_ADMIN_PRIVILEGE) against goal B (OBJECT_CONTROL) on hand-built fixtures.

Every expected value is written by hand from the fixture's own story, never computed by the predicate under test.
`FIXTURES` is also read by scripts/r3_probes/proposal_goal_fixtures.py to write GOAL_FIXTURE_RESULTS.json.
No research data is read and nothing is trained.
"""
from __future__ import annotations

import networkx as nx
import pytest

from rladpath.domain.state import ADState
from rladpath.env import goal_domain_admin_v1 as ga
from rladpath.env import grounded_eval_contract_v1 as contract
from rladpath.env import grounded_exact_eval_v2 as ev
from rladpath.env import grounded_transition_v2 as gt2
from rladpath.experiment_v2 import choke_semantics_v1 as cs
from rladpath.experiment_v2 import traditional_baselines_v1 as tb

pytestmark = pytest.mark.grounded_release

DA = 'S-1-5-21-1-512'           # Domain Admins of domain S-1-5-21-1
DA_OTHER = 'S-1-5-21-2-512'     # Domain Admins of another domain, same display name


def world(nodes, actions, entry, target=DA, horizon=3, goal_mode=ga.GOAL_MODE, memberships=(), table=None):
    graph = nx.MultiDiGraph()
    for node, kind in nodes.items():
        graph.add_node(node, type=kind, name='DOMAIN ADMINS' if node in (DA, DA_OTHER) else node, enabled=True)
    for member, group in memberships:
        graph.add_edge(member, group, relation='MemberOf')
    catalog = {a['id']: a for a in actions}
    manifest = gt2.explicit_manifest(catalog, {a: (table or {}).get(a, (0.1, 0.1)) for a in catalog}, scope={'fixture': 'goal_a'})
    return ga.make_env(graph, catalog, entry, target, horizon, manifest, goal_mode)


def control(i, source, target):
    return {'id': i, 'type': 'CONTROL_OBJECT', 'capability': 'GenericAll', 'source': source, 'target': target}


def add_self(i, actor, group):
    return {'id': i, 'type': 'ADD_MEMBER', 'capability': 'AddMember', 'source': actor, 'target': group, 'actor': actor, 'member': actor, 'permission_holder': actor}


def kerberoast(i, source, target):
    return {'id': i, 'type': 'KERBEROAST', 'capability': 'hasspn', 'source': source, 'target': target}


def goals_of(env, ad):
    return {'A': env.base_env.is_goal(ad), 'B': ad.controlled_principals >= {env.target_node}}


def view(ad):
    return {'controlled': sorted(ad.controlled_principals), 'added_memberships': sorted(map(list, ad.added_memberships)), 'tickets': sorted(ad.obtained_tickets)}


def record(name, env, action, outcome, expected, basis):
    """Runs one step and returns the fixture record; `expected` is {'before': (A, B), 'after': (A, B)} written by hand."""
    start = env.initial_state()
    after = env.next_state(start, action, outcome).ad_state if action else start.ad_state
    got = {'before': goals_of(env, start.ad_state), 'after': goals_of(env, after)}
    return {'fixture': name, 'state_before': view(start.ad_state), 'action': action, 'outcome': outcome, 'state_after': view(after),
            'goal_a_before': got['before']['A'], 'goal_b_before': got['before']['B'], 'goal_a_after': got['after']['A'], 'goal_b_after': got['after']['B'],
            'expected': {'goal_a_before': expected['before'][0], 'goal_b_before': expected['before'][1], 'goal_a_after': expected['after'][0], 'goal_b_after': expected['after'][1]},
            'basis': basis}


# ---- the twelve fixtures ----------------------------------------------------------------------------------------------------------
def f01_already_domain_admin():
    env = world({'ALICE': 'User', DA: 'Group'}, [], 'ALICE', memberships=[('ALICE', DA)])
    return record('01 controlled account already in Domain Admins', env, None, None, {'before': (True, False), 'after': (True, False)},
                  'ALICE is the entry, so controlled, and a direct member of DA. The group object is not controlled.')


def f02_controlled_account_added():
    env = world({'ALICE': 'User', DA: 'Group'}, [add_self('m', 'ALICE', DA)], 'ALICE')
    return record('02 controlled account added to Domain Admins', env, 'm', 'success', {'before': (False, False), 'after': (True, False)},
                  'ADD_MEMBER adds (ALICE, DA); ALICE is controlled, so a controlled account is now a member. No group object is controlled.')


def f03_uncontrolled_account_in_group():
    env = world({'ALICE': 'User', 'BOB': 'User', DA: 'Group'}, [add_self('m', 'BOB', DA)], 'ALICE')
    rec = record('03 uncontrolled account in Domain Admins', env, None, None, {'before': (False, False), 'after': (False, False)},
                 'BOB is not controlled, so his ADD_MEMBER is not legal; even a state where BOB was added gives the agent nothing.')
    forced = ADState(controlled_principals=frozenset({'ALICE'}), added_memberships=frozenset({('BOB', DA)}), obtained_tickets=frozenset(), remaining_steps=2)
    rec['legal_actions_at_start'] = env.legal_actions(env.initial_state())
    rec['goal_a_with_bob_added'] = env.base_env.is_goal(forced)
    rec['expected'].update(legal_actions_at_start=[], goal_a_with_bob_added=False)
    return rec


def f04_right_not_used():
    env = world({'ALICE': 'User', DA: 'Group'}, [add_self('m', 'ALICE', DA)], 'ALICE')
    rec = record('04 right to add a member, not used yet', env, None, None, {'before': (False, False), 'after': (False, False)},
                 'The ADD_MEMBER action is available but not executed: holding the right is not membership.')
    rec['legal_actions_at_start'] = env.legal_actions(env.initial_state())
    rec['expected']['legal_actions_at_start'] = ['m']
    return rec


def f05_nested_membership():
    env = world({'EVE': 'User', 'ALICE': 'User', 'G1': 'Group', DA: 'Group'}, [control('c', 'EVE', 'ALICE')], 'EVE', memberships=[('ALICE', 'G1'), ('G1', DA)])
    return record('05 control of a nested member', env, 'c', 'success', {'before': (False, False), 'after': (True, False)},
                  'ALICE is in G1 and G1 is in DA. Taking control of ALICE gives a controlled account whose closure holds DA.')


def f06_membership_cycle():
    nodes = {'ALICE': 'User', 'G1': 'Group', 'G2': 'Group', DA: 'Group'}
    env = world(nodes, [], 'ALICE', memberships=[('ALICE', 'G1'), ('G1', 'G2'), ('G2', 'G1')])
    rec = record('06 membership cycle without Domain Admins', env, None, None, {'before': (False, False), 'after': (False, False)},
                 'G1 and G2 contain each other; DA is never reached and the closure stops.')
    closed = world(nodes, [], 'ALICE', memberships=[('ALICE', 'G1'), ('G1', 'G2'), ('G2', 'G1'), ('G2', DA)])
    rec['goal_a_when_cycle_reaches_da'] = closed.base_env.is_goal(closed.initial_state().ad_state)
    rec['expected']['goal_a_when_cycle_reaches_da'] = True
    return rec


def f07_same_name_other_domain():
    env = world({'ALICE': 'User', DA: 'Group', DA_OTHER: 'Group'}, [], 'ALICE', memberships=[('ALICE', DA_OTHER)])
    rec = record('07 Domain Admins of another domain', env, None, None, {'before': (False, False), 'after': (False, False)},
                 'ALICE is in S-1-5-21-2-512, which has the same name; the target is S-1-5-21-1-512. Identity is the SID.')
    other = world({'ALICE': 'User', DA: 'Group', DA_OTHER: 'Group'}, [], 'ALICE', target=DA_OTHER, memberships=[('ALICE', DA_OTHER)])
    rec['goal_a_for_the_other_domain'] = other.base_env.is_goal(other.initial_state().ad_state)
    rec['expected']['goal_a_for_the_other_domain'] = True
    return rec


def f08_group_object_only():
    env = world({'ALICE': 'User', DA: 'Group'}, [control('c', 'ALICE', DA)], 'ALICE')
    return record('08 control of the group object only', env, 'c', 'success', {'before': (False, False), 'after': (False, True)},
                  'GenericAll on DA puts DA in the controlled set (goal B). No account became a member, so goal A is not reached.')


def f09_kerberoast_ticket_only():
    env = world({'ALICE': 'User', 'SVC': 'User', DA: 'Group'}, [kerberoast('k', 'ALICE', 'SVC')], 'ALICE', memberships=[('SVC', DA)])
    return record('09 Kerberoast of a Domain Admin account', env, 'k', 'success', {'before': (False, False), 'after': (False, False)},
                  'KERBEROAST adds SVC to obtained_tickets only; SVC is not controlled, and no action in the model consumes tickets.')


def f10_failure_and_detection():
    nodes = {'EVE': 'User', 'ADMIN': 'User', DA: 'Group'}
    env = world(nodes, [control('c', 'EVE', 'ADMIN')], 'EVE', memberships=[('ADMIN', DA)])
    rec = record('10 failed and detected attempts', env, 'c', 'failure', {'before': (False, False), 'after': (False, False)},
                 'A failure leaves the AD state as it was and masks the edge; a detection ends the episode with the AD state unchanged.')
    detected = env.next_state(env.initial_state(), 'c', 'detected')
    _, reward, done, info = env.outcome(env.initial_state(), 'c', 'detected')
    rec['detected'] = {'goal_a': env.base_env.is_goal(detected.ad_state), 'terminal': done, 'reward': reward, 'is_goal': info['is_goal']}
    rec['success'] = {'goal_a': env.base_env.is_goal(env.next_state(env.initial_state(), 'c', 'success').ad_state)}
    rec['expected'].update(detected={'goal_a': False, 'terminal': True, 'reward': -51.0, 'is_goal': False}, success={'goal_a': True})
    return rec


def f11_entry_computer_already_admin():
    env = world({'SRV$': 'Computer', 'G1': 'Group', DA: 'Group'}, [], 'SRV$', memberships=[('SRV$', 'G1'), ('G1', DA)])
    rec = record('11 entry is a computer account already nested in Domain Admins', env, None, None, {'before': (True, False), 'after': (True, False)},
                 'Entry differs from the target; the computer account SRV$ is in G1, G1 is in DA. A computer account is an account.')
    rec['initial_goal_contract'] = contract.evaluate(env, lambda s: pytest.fail('no decision at a goal start'))
    rec['expected']['initial_goal_contract'] = dict(contract.INITIAL_GOAL_RESULT)
    return rec


def f12_removal_splits_a_and_b():
    nodes = {'EVE': 'User', 'ADMIN': 'User', DA: 'Group'}
    actions = [control('b', 'EVE', DA), control('a', 'EVE', 'ADMIN')]
    a_env = world(nodes, actions, 'EVE', horizon=2, memberships=[('ADMIN', DA)])
    b_env = world(nodes, actions, 'EVE', horizon=2, goal_mode='OBJECT_CONTROL', memberships=[('ADMIN', DA)])
    rec = record('12 removing one edge removes A but not B, and the reverse', a_env, None, None, {'before': (False, False), 'after': (False, False)},
                 "Edge 'a' (EVE controls ADMIN, a DA member) is the only way to A; edge 'b' (EVE controls the DA object) is the only way to B. DA holds no right on ADMIN.")
    rec['reachability'] = {f'{goal}_without_{edge}': cs.goal_reachability(env, {edge})['status'] for goal, env in (('A', a_env), ('B', b_env)) for edge in ('a', 'b')}
    rec['expected']['reachability'] = {'A_without_a': 'unreachable', 'A_without_b': 'reachable', 'B_without_a': 'reachable', 'B_without_b': 'unreachable'}
    return rec


FIXTURES = [f01_already_domain_admin, f02_controlled_account_added, f03_uncontrolled_account_in_group, f04_right_not_used, f05_nested_membership, f06_membership_cycle,
            f07_same_name_other_domain, f08_group_object_only, f09_kerberoast_ticket_only, f10_failure_and_detection, f11_entry_computer_already_admin, f12_removal_splits_a_and_b]


def observed(rec):
    out = {k: rec[k] for k in ('goal_a_before', 'goal_b_before', 'goal_a_after', 'goal_b_after')}
    out.update({k: rec[k] for k in rec['expected'] if k not in out})
    return out


@pytest.mark.parametrize('fixture', FIXTURES, ids=lambda f: f.__name__)
def test_fixture(fixture):
    rec = fixture()
    assert observed(rec) == rec['expected']


# ---- the predicate itself ------------------------------------------------------------------------------------------------------------
def test_targets_other_than_a_domain_admins_group_are_unsupported():
    with pytest.raises(ValueError, match='target_not_a_group'):
        world({'ALICE': 'User', 'S-1-5-21-1-512': 'User'}, [], 'ALICE')
    with pytest.raises(ValueError, match='rid_512'):
        world({'ALICE': 'User', 'S-1-5-21-1-519': 'Group'}, [], 'ALICE', target='S-1-5-21-1-519')


def test_a_controlled_group_inside_domain_admins_is_not_an_account():
    env = world({'EVE': 'User', 'G1': 'Group', DA: 'Group'}, [control('c', 'EVE', 'G1')], 'EVE', memberships=[('G1', DA)])
    ad = env.next_state(env.initial_state(), 'c', 'success').ad_state
    assert 'G1' in ad.controlled_principals and env.base_env.is_goal(ad) is False


def test_fast_path_equals_the_closure_on_every_state_of_a_small_world():
    nodes = {'E': 'User', 'U1': 'User', 'U2': 'User', 'C1': 'Computer', 'G1': 'Group', 'G2': 'Group', DA: 'Group'}
    actions = [control('1', 'E', 'U1'), control('2', 'U1', 'C1'), control('3', 'C1', 'U2'), add_self('4', 'U1', 'G1'), add_self('5', 'U2', 'G2'), control('6', 'E', 'G1')]
    env = world(nodes, actions, 'E', horizon=5, memberships=[('G1', 'G2'), ('G2', DA), ('C1', 'G1')])
    seen, frontier, checked = set(), [env.initial_state()], 0
    while frontier:
        state = frontier.pop()
        ad = state.ad_state
        key = (ad.controlled_principals, ad.added_memberships)
        if key in seen:
            continue
        seen.add(key)
        assert env.base_env.is_goal(ad) == bool(ga.admin_accounts(env.base_env, ad, DA))
        checked += 1
        frontier += [env.next_state(state, a, 'success') for a in env.legal_actions(state)]
    assert checked >= 10


# ---- the same MDP: reward, DP, evaluator and baselines aim at the same goal ------------------------------------------------------
def test_hand_computed_return_dp_and_baselines_follow_goal_a():
    nodes = {'EVE': 'User', 'ADMIN': 'User', DA: 'Group'}
    actions = [control('b', 'EVE', DA), control('a', 'EVE', 'ADMIN')]
    env = world(nodes, actions, 'EVE', horizon=1, memberships=[('ADMIN', DA)], table={'a': (0.1, 0.1), 'b': (0.0, 0.0)})
    # One step: 'a' succeeds 0.8 -> +99; fails 0.1 -> -1; detected 0.1 -> -51. 79.2 - 0.1 - 5.1 = 74.0. 'b' gives -1 (B is not A).
    assert ev.evaluate(env, lambda s: 'a')['return'] == pytest.approx(74.0)
    assert ev.evaluate(env, lambda s: 'b')['return'] == pytest.approx(-1.0)
    assert contract.solve(env)['value'] == pytest.approx(74.0)
    assert tb.fewest_hop_path(env) == ['a']
    assert tb.TopologyGreedy(env)(env.initial_state()) == 'a'
    b_env = world(nodes, actions, 'EVE', horizon=1, goal_mode='OBJECT_CONTROL', memberships=[('ADMIN', DA)], table={'a': (0.1, 0.1), 'b': (0.0, 0.0)})
    assert tb.fewest_hop_path(b_env) == ['b']


def test_removed_edges_and_horizon_copies_keep_goal_a():
    nodes = {'EVE': 'User', 'ADMIN': 'User', DA: 'Group'}
    actions = [control('b', 'EVE', DA), control('a', 'EVE', 'ADMIN')]
    env = world(nodes, actions, 'EVE', horizon=2, memberships=[('ADMIN', DA)])
    manifest = gt2.explicit_manifest(env.actions_dict, {a: (0.1, 0.1) for a in env.actions_dict})
    copy = ga.remove_edges(env, env.base_env.G, env.actions_dict, ['a'], manifest)
    assert isinstance(copy, ga.DomainAdminGroundedEnv) and copy.goal_mode == ga.GOAL_MODE and 'a' not in copy.actions_dict
    assert contract.solve(copy)['value'] < 0
    longer = ga.with_horizon(env, env.base_env.G, env.actions_dict, manifest, 4)
    assert longer.max_steps == 4 and longer.goal_mode == ga.GOAL_MODE
    assert env.base_env.clone().goal_mode == ga.GOAL_MODE


# ---- the app path ---------------------------------------------------------------------------------------------------------------------
def test_app_builds_goal_a_with_its_own_horizon_and_refuses_other_targets():
    from rladpath.experiment_v2 import grounded_analysis_v1 as app
    nodes = {'EVE': 'User', 'SRV': 'Computer', 'ADMIN': 'User', DA: 'Group', 'S-1-5-21-1-1200': 'Group'}
    graph = world(nodes, [], 'EVE', memberships=[('ADMIN', DA)]).base_env.G
    actions = {a['id']: a for a in [control('s', 'EVE', 'SRV'), control('a', 'SRV', 'ADMIN'), control('b', 'EVE', DA)]}
    env, _, sliced, d_star = app.build_env(graph, actions, 'EVE', DA, ga.GOAL_MODE, 7)
    assert isinstance(env, ga.DomainAdminGroundedEnv) and d_star == 2 and env.max_steps == 3
    b_env, _, _, b_star = app.build_env(graph, actions, 'EVE', DA, 'OBJECT_CONTROL', 7)
    assert type(b_env) is gt2.GroundedEnv and b_star == 1
    with pytest.raises(app.AnalysisError) as refused:
        app.build_env(graph, actions, 'EVE', 'S-1-5-21-1-1200', ga.GOAL_MODE, 7)
    assert refused.value.code == 'invalid_goal'


def test_app_cache_key_separates_goals_and_follows_the_goal_module():
    from rladpath.experiment_v2 import grounded_analysis_v1 as app
    assert 'src/rladpath/env/goal_domain_admin_v1.py' in app.Q_SOURCE_FILES
    task = {'entry': 'E', 'target': DA, 'horizon': 3}
    key_a = app.cache_key('d' * 64, 'c' * 64, {**task, 'goal_mode': ga.GOAL_MODE}, 5, 'm' * 64, 'f' * 64)
    key_b = app.cache_key('d' * 64, 'c' * 64, {**task, 'goal_mode': 'OBJECT_CONTROL'}, 5, 'm' * 64, 'f' * 64)
    assert key_a != key_b


def test_api_accepts_goal_a():
    from rladpath.api import grounded_v2_api as api
    assert ga.GOAL_MODE in api.GOAL_MODES.__args__


# ---- official goal-A results served by the app ----------------------------------------------------------------------------------------
def _goal_a_copy(tmp_path):
    import json
    import shutil
    from pathlib import Path
    from rladpath.api import rl_final_completion_api as api
    source = Path(__file__).resolve().parents[1] / api.GOAL_A_REL
    if not (source / 'RESULTS_MANIFEST.json').is_file():
        pytest.fail('RESULTS_MANIFEST.json of goal A is missing: run scripts/proposal_alignment_report.py')
    target = tmp_path / api.GOAL_A_REL
    target.mkdir(parents=True)
    for name in [*json.loads((source / 'RESULTS_MANIFEST.json').read_text(encoding='utf-8'))['files'], 'RESULTS_MANIFEST.json']:
        shutil.copy(source / name, target / name)
    return api, target


def test_goal_a_results_are_complete_and_wins_follow_the_rule(tmp_path):
    api, _ = _goal_a_copy(tmp_path)
    result = api.load_goal_a(tmp_path)
    assert result['goalMode'] == ga.GOAL_MODE and result['runKind'] == 'CORRECTED_GOAL_EVALUATION'
    assert result['run']['qRuns'] == 615 and result['run']['baselineRows'] == 123
    assert {(r['metric_key'], r['baseline']) for r in result['wins']} == {(r['metric_key'], r['baseline']) for r in result['comparison'] if r['decision'] == 'Q_ADVANTAGE'}
    for row in result['wins']:
        assert row['difference_favoring_q'] > 0 and row['ci95_low'] > 0 and row['groups_w_t_l'][0] >= 6, row['metric_key']


def test_goal_a_results_refuse_a_changed_file(tmp_path):
    from fastapi import HTTPException
    api, target = _goal_a_copy(tmp_path)
    (target / 'RL_STRENGTHS_GOAL_A.csv').write_bytes((target / 'RL_STRENGTHS_GOAL_A.csv').read_bytes() + b'\n')
    with pytest.raises(HTTPException) as caught:
        api.load_goal_a(tmp_path)
    assert caught.value.detail['code'] == 'goal_a_results_changed'
