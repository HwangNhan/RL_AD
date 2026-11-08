"""Witnesses must be replayed on the actual unsliced transition model."""
import pytest

from rladpath.env.goal_a_v3.model import STOP_ACTION_ID, V3Base
from rladpath.env.goal_a_v3.witness import replay_witness_on_full_model
from test_goal_a_v3_semantics import ENTRY, GROUP, TARGET, make_base


def test_replays_legal_witness_and_rejects_continuation():
    base = make_base(rights=((ENTRY, 'GenericAll', GROUP),))
    action = base.get_available_actions(base.initial_state())[0]
    state, reached = replay_witness_on_full_model(base, [action])
    assert reached and base.is_goal(state)
    with pytest.raises(ValueError, match='termination'):
        replay_witness_on_full_model(base, [action, action])


def test_rejects_stop_horizon_and_sliced_model():
    base = make_base(rights=((ENTRY, 'GenericAll', GROUP),))
    action = base.get_available_actions(base.initial_state())[0]
    with pytest.raises(ValueError, match='illegal'):
        replay_witness_on_full_model(base, [STOP_ACTION_ID])
    with pytest.raises(ValueError, match='termination'):
        replay_witness_on_full_model(base, [action], horizon=0)
    sliced = V3Base(base.facts, ENTRY, TARGET, 4, sliced=True)
    with pytest.raises(ValueError, match='unsliced'):
        replay_witness_on_full_model(sliced, [])
