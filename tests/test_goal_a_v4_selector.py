from rladpath.api.grounded_v4_selector import SELECTOR_VERSION,survey
from rladpath.env.goal_a_v4.facts import facts_from_adsynth
from test_goal_a_v4_gpo import S,make_base


def test_topology_selector_is_deterministic_q_free_and_recommends_a_reachable_task():
    facts=make_base().gpo_facts
    first=survey(facts);second=survey(facts)
    assert first==second
    assert first['selectorVersion']==SELECTOR_VERSION
    assert first['usesQTableOrOutcomes'] is False
    assert first['summary']['coverageComplete'] is True
    assert first['recommended'] is not None
    assert first['recommended']['entry']==S['entry']
    assert first['recommended']['target']==S['target']
    assert first['recommended']['dStar']>0


def test_selector_reports_deterministic_partial_coverage_at_pair_cap():
    # Pairs beyond max_pairs are reported as not surveyed (own count), not folded into 'inconclusive' and never as a conclusion.
    result=survey(make_base().gpo_facts,max_pairs=1)
    summary=result['summary']
    assert summary['visitedPairs']==1 and summary['eligiblePairs']==summary['sameDomainPairs']==3
    assert summary['notSurveyedPairs']==summary['sameDomainPairs']-summary['visitedPairs']==2
    assert summary['coverageComplete'] is False and summary['limits']['maxPairs']==1
    assert len(result['pairs'])==1 and sum(summary['statusCounts'].values())==1
    assert survey(make_base().gpo_facts,max_pairs=1)==result


_ROW_KEYS={'entry','entryName','target','targetName','status','horizon','dStar','searchedStates','actionTypes','features','reasonCode'}


def _assert_rows_match_summary(result):
    summary=result['summary'];rows=result['pairs']
    assert all(set(row)==_ROW_KEYS for row in rows)
    assert {row['status'] for row in rows}<={'reachable','no_path_within_horizon','goal_already_satisfied','inconclusive'}
    assert set(summary['statusCounts'])=={'reachable','no_path_within_horizon','goal_already_satisfied','inconclusive'}
    for status,count in summary['statusCounts'].items():assert sum(row['status']==status for row in rows)==count
    assert summary['statusCounts']=={'reachable':summary['reachablePairs'],'no_path_within_horizon':summary['noPathPairs'],
                                     'goal_already_satisfied':summary['goalAtStartPairs'],'inconclusive':summary['inconclusivePairs']}
    assert len(rows)==summary['visitedPairs']==summary['eligiblePairs']-summary['notSurveyedPairs']


def test_survey_returns_one_row_per_surveyed_pair_with_explicit_status():
    result=survey(make_base().gpo_facts)
    _assert_rows_match_summary(result)
    by_entry={row['entry']:row for row in result['pairs']}
    reachable=by_entry[S['entry']];goal=by_entry[S['user']];no_path=by_entry[S['host']]
    assert (reachable['status'],reachable['reasonCode'],reachable['horizon'])==('reachable','witness_found',8)
    assert reachable['dStar']==result['recommended']['dStar']>0 and reachable['actionTypes'] and reachable['features']
    assert (goal['status'],goal['reasonCode'],goal['dStar'],goal['actionTypes'])==('goal_already_satisfied','goal_holds_in_initial_state',0,[])
    assert (no_path['status'],no_path['reasonCode'],no_path['dStar'])==('no_path_within_horizon','search_completed_without_witness',None)
    assert no_path['searchedStates']>=1 and no_path['actionTypes']==[] and no_path['features']==[]
    assert result['summary']['coverageComplete'] is True and result['summary']['notSurveyedPairs']==0


def test_state_limit_makes_a_pair_inconclusive_never_no_path():
    result=survey(make_base().gpo_facts,max_states=3)
    _assert_rows_match_summary(result)
    row=next(r for r in result['pairs'] if r['entry']==S['entry'])
    assert (row['status'],row['reasonCode'],row['dStar'],row['searchedStates'])==('inconclusive','state_limit_exceeded',None,3)
    assert result['summary']['inconclusivePairs']==1 and result['summary']['limits']['maxStates']==3
    assert result['recommended'] is None and result['candidates']==[]   # an inconclusive pair is never offered as a task


def test_no_status_is_called_safe_or_structurally_unreachable():
    import json
    text=json.dumps([survey(make_base().gpo_facts),survey(make_base().gpo_facts,max_states=3)]).lower()
    assert 'safe' not in text and 'unreachable' not in text


def test_selector_imports_topology_only():
    import ast
    from pathlib import Path
    from rladpath.api import grounded_v4_selector
    tree=ast.parse(Path(grounded_v4_selector.__file__).read_text(encoding='utf8'))
    modules={node.module for node in ast.walk(tree) if isinstance(node,ast.ImportFrom)}
    modules|={alias.name for node in ast.walk(tree) if isinstance(node,ast.Import) for alias in node.names}
    assert modules=={'collections','rladpath.env.goal_a_v3.model','rladpath.env.goal_a_v4.mdp','rladpath.env.goal_a_v4.slice',
                     'rladpath.env.goal_a_v4.task_profiles'}
    names={alias.name for node in ast.walk(tree) if isinstance(node,ast.ImportFrom) for alias in node.names}
    assert names.isdisjoint({'exact','training','analyze','evaluate','solve','reward','q_sha256'})


def test_per_pair_rows_do_not_change_the_automatic_choice():
    # The task choice is a function of the witness search only: same recommendation, representatives and candidates
    # whether or not the per-pair rows are read, and stable across state limits large enough to find the witness.
    first=survey(make_base().gpo_facts);second=survey(make_base().gpo_facts,max_states=10)
    for key in ('selectorVersion','recommended','representatives','candidates'):assert first[key]==second[key]
    assert (first['recommended']['entry'],first['recommended']['target'],first['recommended']['dStar'])==(S['entry'],S['target'],4)
    assert {(r['entry'],r['target']) for r in first['candidates']}<={(r['entry'],r['target']) for r in first['pairs'] if r['status']=='reachable'}


def test_selector_covers_all_v4_profiles_on_the_active_adsynth_dataset():
    from pathlib import Path
    root=Path(__file__).resolve().parents[1]
    facts,_=facts_from_adsynth(root/'datasets/ad_final_adsynth_v2.jsonl')
    result=survey(facts)
    assert result['summary']['coverageComplete'] is True
    assert {row['profile'] for row in result['representatives']}=={
        'ACL_PROFILE','KERBEROS_PROFILE','GPO_PROFILE','MIXED_PROFILE','FULL_PROFILE'}
    assert result['recommended']['profile']=='MIXED_PROFILE'
