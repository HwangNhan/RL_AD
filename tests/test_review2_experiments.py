from copy import deepcopy
import networkx as nx
import pytest
from fastapi import HTTPException
from rladpath.review2 import evaluate_candidates
from test_security_scoped_remediation import security_fixture
from rladpath.planning import plan


def test_candidate_evaluator_independent_paths_and_graph():
    env=security_fixture('independent');original=deepcopy(env.G)
    path=plan(env)['path'];rows=evaluate_candidates(env,[path],limit=3)
    assert rows and all(row['after']['reachable'] is True for row in rows)
    assert all(row['old_paths_invalidated']==1 and row['alternative_path'] for row in rows)
    assert nx.utils.graphs_equal(original,env.G)
    assert all(row['global_cut'] is False and row['intervention_cost'] is None for row in rows)


def test_unknown_collection_fields_cannot_certify_equivalence():
    from rladpath.analysis import collection_equivalence
    record={'collection':{'collector_account':'unknown','collector_host':'unknown',
        'sharphound_version':'unknown','collection_methods':['unknown'],'utc_started':'unknown',
        'utc_completed':'unknown','completeness':'reviewed_complete'},'availability':{'errors':[]},
        'matched_conditions_reviewed':True,'collection_condition_id':'reviewed'}
    assert collection_equivalence(record,record)['status']=='inconclusive'


def test_planner_reports_actual_transition_count():
    env=security_fixture('direct')
    result=plan(env)
    assert result['status']=='found'
    assert result['transitions']>=len(result['path']) and result['expanded_states']>=2


def test_review2_api_endpoints():
    from rladpath.api import service as api
    # outputs/review2_acceptance supersedes the audited final acceptance; it must not claim release readiness.
    acceptance = api.get_review2_acceptance()
    assert acceptance['is_current_accepted_result'] is True
    assert acceptance['review2_release_ready'] is False

    with pytest.raises(HTTPException) as statistics_error:
        api.get_review2_statistics()
    assert statistics_error.value.status_code == 410

    choke = api.get_review2_choke_points()
    assert len(choke) > 0
    assert any(c['classification'] == 'alternative_path_found' for c in choke)

    amortized = api.get_review2_amortized()
    assert 'amortized_scaling_table' in amortized
