"""Presentation-only choke-point filtering/counting shared by selection and final results.

This module does not alter enumeration, counterfactual labels, gate policy, or training. It only prevents the
entry transition and unfinished counterfactuals from being reported as verified hard choke points.
"""

HARD_LABELS = frozenset({'hard_internal_choke_point', 'hard_terminal_transition'})
COMPLETE_COUNTERFACTUAL = frozenset({'complete_reachable', 'complete_unreachable'})


def is_reportable(candidate, entry):
    return candidate.get('identity', {}).get('source') != entry


def is_verified_hard(candidate):
    if candidate.get('label') not in HARD_LABELS:
        return False
    counterfactual = candidate.get('counterfactual')
    return counterfactual is None or counterfactual.get('status') in COMPLETE_COUNTERFACTUAL


def summarize_candidates(candidates, entry):
    rows = [row for row in candidates if is_reportable(row, entry)]
    hard = sum(is_verified_hard(row) for row in rows)
    not_choke = sum(row.get('label') == 'not_choke_point' for row in rows)
    return {
        'candidate_count': len(rows),
        'hard_choke_point_count': hard,
        'not_choke_point_count': not_choke,
        'inconclusive_choke_point_count': len(rows) - hard - not_choke,
    }
