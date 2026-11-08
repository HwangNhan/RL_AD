"""Full/sliced decision semantics on a fixed, hand-parameterized world."""

from rladpath.env import grounded_exact_eval_v2, grounded_transition_v2
import random
from dataclasses import replace

import pytest

from rladpath.env.goal_a_v3 import adapter, exact
from rladpath.env.goal_a_v3.facts import Facts
from rladpath.env.goal_a_v3.model import STOP_ACTION_ID, V3Base, V3GroundedEnv, universe
from rladpath.env.goal_a_v3.reachability import bounded_shortest_distance, structural_closure


DOMAIN = 'S-1-5-21-1-2-3'
ENTRY, ADMIN, IRRELEVANT, TARGET = (DOMAIN + suffix for suffix in ('-1000', '-1001', '-1002', '-512'))


def environments():
    facts = Facts(types={ENTRY: 'User', ADMIN: 'User', IRRELEVANT: 'User', TARGET: 'Group'},
                  enabled={ENTRY: True, ADMIN: True, IRRELEVANT: True}, domain_sid={TARGET: DOMAIN},
                  haslaps={}, names={}, member_of={ADMIN: (TARGET,)},
                  rights=((ENTRY, 'GenericAll', ADMIN), (ENTRY, 'GenericAll', IRRELEVANT)),
                  admin_to=(), sessions=())
    full_base = V3Base(facts, ENTRY, TARGET, 2, sliced=False)
    actions, _ = universe(full_base, 2)
    table = {aid: ((0.2, 0.1) if action['target'] == ADMIN else (0.0, 0.2))
             for aid, action in actions.items()}
    manifest = grounded_transition_v2.explicit_manifest(actions, table)
    return (V3GroundedEnv(facts, ENTRY, TARGET, 2, manifest, actions, sliced=False),
            V3GroundedEnv(facts, ENTRY, TARGET, 2, manifest, actions, sliced=True))


def test_before_stop_full_slice_value_mismatch():
    adapter.install()
    full, sliced = environments()
    # Reproduce the pre-amendment solver, which did not offer STOP.
    full.legal_actions = full.real_legal_actions
    sliced.legal_actions = sliced.real_legal_actions
    assert structural_closure(full.base_env).reachable == structural_closure(sliced.base_env).reachable
    assert bounded_shortest_distance(full.base_env, 2)[0] == bounded_shortest_distance(sliced.base_env, 2)[0] == 1
    full_value = grounded_exact_eval_v2.solve(full)['value']
    sliced_value = grounded_exact_eval_v2.solve(sliced)['value']
    print(f'DEPENDENCY_SLICE_VALUE_NOT_PRESERVED_BEFORE_STOP full={full_value} slice={sliced_value}')
    assert full_value != sliced_value


def test_after_stop_full_and_slice_agree():
    full, sliced = environments()
    full_result, slice_result = exact.solve(full), exact.solve(sliced)
    assert full_result['value'] == pytest.approx(slice_result['value'], abs=1e-12, rel=0)
    assert exact.evaluate(full, full_result['choose'])['return'] == pytest.approx(full_result['value'], abs=1e-12, rel=0)
    assert exact.evaluate(sliced, slice_result['choose'])['return'] == pytest.approx(slice_result['value'], abs=1e-12, rel=0)
    assert full_result['p_stop'] == pytest.approx(0.2)
    assert full_result['choose'](full.initial_state()) != STOP_ACTION_ID
    assert STOP_ACTION_ID in full.legal_actions(full.initial_state())


def test_stop_is_available_initially_and_after_failure_without_rng():
    full, _ = environments()
    initial = full.initial_state()
    assert STOP_ACTION_ID in full.legal_actions(initial)
    useful = next(a for a in full.real_legal_actions(initial) if full.actions_dict[a]['target'] == ADMIN)
    failed = full.next_state(initial, useful, 'failure')
    assert STOP_ACTION_ID in full.legal_actions(failed)
    assert STOP_ACTION_ID not in full.actions_dict
    assert STOP_ACTION_ID not in full.manifest['manifest']['edges']
    actions, _ = universe(full.base_env, 2)
    assert STOP_ACTION_ID not in actions
    rng = random.Random(5)
    before = rng.getstate()
    successor, reward, done, info = full.sampled_transition(initial, STOP_ACTION_ID, rng)
    assert rng.getstate() == before
    assert successor == initial and reward == 0 and done
    assert info['terminal_reason'] == 'voluntary_stop'
    assert full.sampled_transition(failed, STOP_ACTION_ID, rng)[2]
    with pytest.raises(ValueError):
        full.get_action_params(STOP_ACTION_ID)
    with pytest.raises(ValueError):
        full.outcome_distribution(failed, STOP_ACTION_ID)


def test_stop_only_at_nonterminal_states():
    env, _ = environments()
    initial = env.initial_state()
    irrelevant = next(a for a in env.real_legal_actions(initial) if env.actions_dict[a]['target'] == IRRELEVANT)
    useful = next(a for a in env.real_legal_actions(initial) if env.actions_dict[a]['target'] == ADMIN)
    ongoing = env.next_state(initial, irrelevant, 'success')
    goal = env.next_state(initial, useful, 'success')
    assert env.can_stop(ongoing)
    assert not env.can_stop(goal)
    assert not env.can_stop(replace(initial, detected=True))
    assert not env.can_stop(replace(initial, ad_state=replace(initial.ad_state, remaining_steps=0)))


def test_exact_tie_at_zero_prefers_stop(monkeypatch):
    env, _ = environments()
    monkeypatch.setattr(env, 'outcome_distribution', lambda state, action: [(1.0, 'success')])
    monkeypatch.setattr(env, 'outcome', lambda state, action, kind: (
        state, 0.0, True, {'is_goal': False, 'detected': False}))
    result = exact.solve(env)
    assert result['value'] == 0
    assert result['choose'](env.initial_state()) == STOP_ACTION_ID


def test_slicing_preserves_exact_value_when_goal_requires_four_steps():
    intermediate = DOMAIN + '-1003'
    facts = Facts(types={ENTRY: 'User', ADMIN: 'User', IRRELEVANT: 'User', intermediate: 'User', TARGET: 'Group'},
                  enabled={ENTRY: True, ADMIN: True, IRRELEVANT: True, intermediate: True}, domain_sid={TARGET: DOMAIN},
                  haslaps={}, names={}, member_of={ADMIN: (TARGET,)},
                  rights=((ENTRY, 'GenericAll', intermediate), (intermediate, 'WriteOwner', ADMIN),
                          (ENTRY, 'GenericAll', IRRELEVANT)), admin_to=(), sessions=())
    base = V3Base(facts, ENTRY, TARGET, 4, sliced=False)
    actions, _ = universe(base, 4)
    table = {aid: ((0.2, 0.0) if a['target'] == IRRELEVANT else (0.2, 0.2)) for aid, a in actions.items()}
    manifest = grounded_transition_v2.explicit_manifest(actions, table)
    full = V3GroundedEnv(facts, ENTRY, TARGET, 4, manifest, actions, sliced=False)
    sliced = V3GroundedEnv(facts, ENTRY, TARGET, 4, manifest, actions, sliced=True)
    assert bounded_shortest_distance(full.base_env, 4)[0] == bounded_shortest_distance(sliced.base_env, 4)[0] == 4
    assert structural_closure(full.base_env).reachable == structural_closure(sliced.base_env).reachable
    full_value, slice_value = exact.solve(full)['value'], exact.solve(sliced)['value']
    print(f'LONG_PATH_AFTER_STOP full={full_value} slice={slice_value}')
    assert full_value == pytest.approx(slice_value, abs=1e-12, rel=0)
    assert full_value == 0
    assert exact.solve(full)['choose'](full.initial_state()) == STOP_ACTION_ID


def test_slicing_preserves_value_for_five_step_goal():
    intermediate = DOMAIN + '-1003'
    facts = Facts(types={ENTRY: 'User', ADMIN: 'User', IRRELEVANT: 'User', intermediate: 'User', TARGET: 'Group'},
                  enabled={ENTRY: True, ADMIN: True, IRRELEVANT: True, intermediate: True}, domain_sid={TARGET: DOMAIN},
                  haslaps={}, names={}, member_of={ADMIN: (TARGET,)},
                  rights=((ENTRY, 'WriteDacl', intermediate), (intermediate, 'WriteOwner', ADMIN),
                          (ENTRY, 'GenericAll', IRRELEVANT)), admin_to=(), sessions=())
    base = V3Base(facts, ENTRY, TARGET, 5, sliced=False)
    actions, _ = universe(base, 5)
    table = {aid: ((0.2, 0.0) if action['target'] == IRRELEVANT else (0.2, 0.2))
             for aid, action in actions.items()}
    manifest = grounded_transition_v2.explicit_manifest(actions, table)
    full = V3GroundedEnv(facts, ENTRY, TARGET, 5, manifest, actions, sliced=False)
    sliced = V3GroundedEnv(facts, ENTRY, TARGET, 5, manifest, actions, sliced=True)
    assert bounded_shortest_distance(full.base_env, 5)[0] == bounded_shortest_distance(sliced.base_env, 5)[0] == 5
    assert structural_closure(full.base_env).reachable == structural_closure(sliced.base_env).reachable
    full_value, slice_value = exact.solve(full)['value'], exact.solve(sliced)['value']
    print(f'FIVE_STEP_AFTER_STOP full={full_value} slice={slice_value}')
    assert full_value == pytest.approx(slice_value, abs=1e-12, rel=0)


def test_slicing_preserves_value_for_structurally_unreachable_goal():
    facts = Facts(types={ENTRY: 'User', ADMIN: 'User', IRRELEVANT: 'User', TARGET: 'Group'},
                  enabled={ENTRY: True, ADMIN: True, IRRELEVANT: True}, domain_sid={TARGET: DOMAIN},
                  haslaps={}, names={}, member_of={ADMIN: (TARGET,)},
                  rights=((ENTRY, 'GenericAll', IRRELEVANT),), admin_to=(), sessions=())
    base = V3Base(facts, ENTRY, TARGET, 2, sliced=False)
    actions, _ = universe(base, 2)
    manifest = grounded_transition_v2.explicit_manifest(actions, {a: (0.1, 0.1) for a in actions})
    full = V3GroundedEnv(facts, ENTRY, TARGET, 2, manifest, actions, sliced=False)
    sliced = V3GroundedEnv(facts, ENTRY, TARGET, 2, manifest, actions, sliced=True)
    assert not structural_closure(full.base_env).reachable
    assert not structural_closure(sliced.base_env).reachable
    assert bounded_shortest_distance(full.base_env, 2)[0] is None
    assert bounded_shortest_distance(sliced.base_env, 2)[0] is None
    full_value, slice_value = exact.solve(full)['value'], exact.solve(sliced)['value']
    print(f'UNREACHABLE_AFTER_STOP full={full_value} slice={slice_value}')
    assert full_value == pytest.approx(slice_value, abs=1e-12, rel=0)
    for env in (full, sliced):
        result = exact.solve(env)
        assert result['value'] == 0
        assert result['choose'](env.initial_state()) == STOP_ACTION_ID
        assert (result['p_goal'], result['p_detected'], result['expected_real_actions'], result['p_stop']) == (0, 0, 0, 1)
