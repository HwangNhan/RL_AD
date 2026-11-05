"""The one place the analysis profiles (`standard`, `deep`) are defined.

standard : exactly the behaviour the workflow had before profiles existed (one search round at 20 000 states / 8 s,
           840 s workflow deadline, watchdog 900 s, no deep retry).
deep     : the same first round, then up to three retry rounds with larger explicit limits, a 4 hour workflow
           deadline, and a separate reserve for the selected task's final analysis.

Limits are always passed explicitly to the search functions; `choke_point_ground_truth.DEFAULT_LIMITS` is never
mutated, and nothing outside this module holds a copy of these numbers. The watchdog of a run is its persisted
workflow deadline plus the commit margin, so a worker is always given time to write an honest result before the
supervisor stops it.
"""
from __future__ import annotations

import copy

STANDARD = 'standard'
DEEP = 'deep'
DEFAULT_DEPTH = STANDARD
DEPTHS = (STANDARD, DEEP)

_ROUND_ONE = {'round': 1, 'max_states': 20000, 'max_seconds': 8.0}

_PROFILES = {
    STANDARD: {
        'depth': STANDARD, 'deep_retry': False,
        'ladder': [dict(_ROUND_ONE)],
        'workflow_deadline_seconds': 840.0, 'commit_margin_seconds': 60.0,
        'final_analysis_budget_seconds': None, 'final_analysis_limits': None,
    },
    DEEP: {
        'depth': DEEP, 'deep_retry': True,
        'ladder': [dict(_ROUND_ONE),
                   {'round': 2, 'max_states': 75000, 'max_seconds': 30.0},
                   {'round': 3, 'max_states': 150000, 'max_seconds': 90.0},
                   {'round': 4, 'max_states': 300000, 'max_seconds': 300.0}],
        'workflow_deadline_seconds': 4 * 3600.0, 'commit_margin_seconds': 120.0,
        # What the selected task's own enumeration, counterfactual labelling and gate may use, reserved out of the
        # workflow deadline so a long candidate survey can never leave the final analysis without time.
        'final_analysis_budget_seconds': 3600.0,
        'final_analysis_limits': {'max_states': 300000, 'max_seconds': 300.0, 'max_raw_paths': 300000},
    },
}


def resolve(depth, *, default=False):
    """A deep copy of the named profile. An unknown name is refused (never silently replaced by `standard`)."""
    if depth is None and default:
        depth = DEFAULT_DEPTH
    if not isinstance(depth, str) or depth not in _PROFILES:
        raise ValueError(f'analysisDepth must be one of {list(DEPTHS)}, got {depth!r}')
    return copy.deepcopy(_PROFILES[depth])


def watchdog_seconds(profile):
    return float(profile['workflow_deadline_seconds']) + float(profile['commit_margin_seconds'])


def selection_deadline_seconds(profile):
    """Seconds after the start by which candidate search must stop, or None when there is no separate reserve."""
    reserve = profile.get('final_analysis_budget_seconds')
    return None if reserve is None else float(profile['workflow_deadline_seconds']) - float(reserve)


def limits_of(round_spec):
    """The explicit limits dict handed to enumeration / labelling / the gate for one round."""
    return {'max_states': int(round_spec['max_states']), 'max_seconds': float(round_spec['max_seconds']),
            'max_raw_paths': int(round_spec['max_states'])}


# Round one is the selector's own pass, capped in production by DEFAULT_BUDGETS['max_total_seconds'] (360 s).
def worst_case_seconds(profile, *, pairs, round_one_seconds=360.0):
    """Upper bound if every shortlisted pair needs every retry round: per round the enumeration and the gate's DP
    each run to their cap. Reported, never used to change a budget."""
    retry = sum(2 * float(r['max_seconds']) for r in profile['ladder'][1:]) * pairs
    final = float(profile.get('final_analysis_budget_seconds') or 0.0)
    total = float(round_one_seconds) + retry + final
    deadline = float(profile['workflow_deadline_seconds'])
    return {'pairs': pairs, 'selection_round_one_seconds': float(round_one_seconds), 'retry_seconds': retry,
            'final_analysis_seconds': final, 'total_seconds': total, 'workflow_deadline_seconds': deadline,
            'fits_workflow_deadline': total <= deadline, 'margin_seconds': deadline - total}
