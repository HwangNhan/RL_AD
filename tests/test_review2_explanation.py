from rladpath.review2 import explain_actions, survey_task
from test_security_scoped_remediation import security_fixture


def test_explanation_links_permission_to_membership_without_control():
    env=security_fixture('direct')
    rows=explain_actions(env)
    row=next(r for r in rows if r['action_type']=='ADD_MEMBER' and r['target']['id']=='G')
    assert row['effects']=='conditional_modeled_membership'
    assert row['actor']=='U' and row['target']['id']=='G'
    assert row['observed_evidence'] and row['evidence_status']=='snapshot_prerequisites_only'
    assert row['event_evidence'] is None and row['success_probability'] is None
    assert 'object control' in row['unsupported_inference']


def test_survey_is_bounded_and_does_not_train_or_mutate():
    env=security_fixture('shared_permission');before=env.initial_state()
    row=survey_task(env,max_states=1,max_seconds=1,max_paths=3)
    assert row['classification']=='inconclusive'
    assert row['dijkstra']['status']=='inconclusive'
    assert env.initial_state()==before and not env.history
