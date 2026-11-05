"""reward_profile_rigaki_goel_v1: R(s, a, s') = -1 + 100 * I(goal) - 50 * I(detected).

New, separate profile (2026-11-04, owner approval). reward_reference_v1 (`reward_reference.py`) is untouched and still used by
every earlier result. Weights: Rigaki et al., ICAART 2024 (step -1, goal +100, detection -50; simulation weights, not measured
costs). Step and terminal parts add on the same step: goal step +99, detection step -51.

* an action that is not taken (masked, or no legal action) earns nothing: 0;
* a dead end or an exhausted horizon reached by the last action adds nothing beyond that action's own reward;
* goal and detection are exclusive outcomes of the standard transition; if a caller still reports both, detection wins (-51);
* a solver deadline is not an MDP outcome: `solver_timeout` returns an inconclusive record with no reward and no terminal.
"""
from __future__ import annotations

PROFILE = {
    'name': 'reward_profile_rigaki_goel_v1',
    'version': 1,
    'step': -1.0,
    'goal': 100.0,
    'detection': -50.0,
    'source_weights': 'Rigaki, Lukas, Catania & Garcia, ICAART 2024, DOI 10.5220/0012391800003636 (-1 step, +100 goal, -50 detected)',
}


def transition_reward(action_taken, reached_goal=False, detected=False, dead_end=False, horizon_exhausted=False):
    """Breakdown {step, goal, detection, total} of one transition. `dead_end` / `horizon_exhausted` are stated, never added."""
    if not action_taken:
        if reached_goal or detected:
            raise ValueError('a goal or a detection needs an action on that step')
        return {'step': 0.0, 'goal': 0.0, 'detection': 0.0, 'total': 0.0}
    step = PROFILE['step']
    detection = PROFILE['detection'] if detected else 0.0
    goal = PROFILE['goal'] if (reached_goal and not detected) else 0.0  # detection has priority
    return {'step': step, 'goal': goal, 'detection': detection, 'total': step + goal + detection}


R_STEP = transition_reward(True)['total']                        # -1
R_GOAL_STEP = transition_reward(True, reached_goal=True)['total']  # +99
R_DETECTED = transition_reward(True, detected=True)['total']       # -51


def solver_timeout(stage, seconds):
    """A computation that ran out of time: inconclusive, no reward, not a terminal state of the MDP."""
    return {'status': 'inconclusive', 'reason': 'solver_deadline', 'stage': stage, 'seconds': seconds,
            'reward': None, 'terminal': None}
