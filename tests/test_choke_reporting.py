from rladpath.experiment_v2.choke_reporting import summarize_candidates


def candidate(source, label, status='complete_unreachable'):
    return {'identity': {'source': source}, 'label': label,
            'counterfactual': {'status': status}}


def test_report_counts_exclude_the_entry_and_keep_inconclusive_out_of_hard_count():
    summary = summarize_candidates([
        candidate('ENTRY', 'hard_internal_choke_point'),
        candidate('MID', 'hard_internal_choke_point'),
        candidate('SOFT', 'not_choke_point', 'complete_reachable'),
        candidate('UNKNOWN', 'hard_internal_choke_point', 'inconclusive_deadline'),
    ], 'ENTRY')
    assert summary == {
        'candidate_count': 3,
        'hard_choke_point_count': 1,
        'not_choke_point_count': 1,
        'inconclusive_choke_point_count': 1,
    }
