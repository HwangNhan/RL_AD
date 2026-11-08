"""In-run reuse of the selector's exact evidence, and the workflow deadline inside unified_v22.analyze.

Reuse may only skip recomputing the SAME complete proof: the result must be semantically identical to a full
recompute, and anything mismatched, partial or inconclusive must be recomputed (or reported inconclusive).
"""
import copy
import json
from pathlib import Path
from time import perf_counter

import jsonschema
import pytest

from rladpath.experiment_v2 import auto_analysis, auto_task_selection as sel, task_evidence
from rladpath.experiment_v2 import unified_v22 as u, v22
from rladpath.experiment_v2.fixtures_v22 import alert_switch
from test_v22_unified import request, small_chain

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = json.loads((ROOT / 'schemas/v22_unified_result.schema.json').read_text(encoding='utf-8'))
CONFIG = {'dataset_id': 'fixture'}


def semantic(value):
    """Drop volatile fields only: the run id, wall-clock durations, and whether this session's test cache already held the Q-table.
    The cache starts empty for each test session, so miss or hit depends on test order; the table and its results do not."""
    if isinstance(value, dict):
        kept = {k: semantic(v) for k, v in value.items() if k != 'run_id' and 'seconds' not in k.lower()}
        if isinstance(kept.get('cache'), dict):
            kept['cache'] = {k: v for k, v in kept['cache'].items() if k != 'status'}
        return kept
    if isinstance(value, list):
        return [semantic(v) for v in value]
    return value


def selector_evidence(graph, actions, req):
    """Produce evidence exactly the way the auto workflow does: survey (+ gate) then label the winner."""
    cfg = v22.read_config()
    table, p_max = v22.load_table22(ROOT / cfg['data']['action_table'])
    gate = auto_analysis.build_gate(cfg, table, p_max, graph, actions, 'fixture')
    candidate = {'entry': req['entry'], 'target': req['target'], 'goal_mode': req['goalMode'],
                 'horizon': req['horizon'], 'target_security_class': 'tier0_group'}
    budgets = sel.DEFAULT_BUDGETS
    row = sel.survey(graph, actions, candidate, budgets=budgets, gate=gate)
    row = sel.label_choke_points(graph, actions, row, budgets=budgets)
    parts = {'enumeration': row.get('_enumeration'), 'label': row.get('_label'), 'audit': row.get('_audit'),
             'limits': row.get('_limits')}
    return task_evidence.build(graph, actions, candidate, parts)


@pytest.fixture(scope='module')
def chain_case():
    graph, actions = small_chain()
    req = request()
    evidence = selector_evidence(graph, actions, req)
    recomputed = u.analyze(req, graph, actions, CONFIG)
    return graph, actions, req, evidence, recomputed


def test_reuse_gives_the_same_result_with_no_exact_recompute(chain_case):
    graph, actions, req, evidence, recomputed = chain_case
    timings = {}
    reused = u.analyze(req, graph, actions, CONFIG, evidence=evidence, timings=timings)
    jsonschema.validate(reused, SCHEMA)
    assert semantic(reused) == semantic(recomputed)
    assert timings['reuse']['reused'] == ['audit', 'enumeration', 'label']
    assert timings['calls'] == {'enumerate_minimal_paths': 0, 'label_task': 0, 'audit_task22': 0}


def test_without_evidence_the_manual_flow_is_unchanged(chain_case):
    graph, actions, req, _, recomputed = chain_case
    timings = {}
    again = u.analyze(req, graph, actions, CONFIG, timings=timings)
    assert semantic(again) == semantic(recomputed)
    assert timings['reuse'] == {'reused': [], 'refused': {'all': 'no_evidence'}}
    assert timings['calls'] == {'enumerate_minimal_paths': 1, 'label_task': 1, 'audit_task22': 1}


@pytest.mark.parametrize('field,change', [
    ('entry', 'A'), ('target', 'A'), ('horizon', 4), ('goal_mode', 'PRIVILEGE_REACHED'),
    ('graph_fingerprint', 'x' * 64), ('catalog_fingerprint', 'x' * 64), ('ground_truth_contract', 'other'),
])
def test_any_identity_mismatch_refuses_all_reuse(chain_case, field, change):
    graph, actions, req, evidence, recomputed = chain_case
    tampered = copy.deepcopy(evidence)
    tampered['identity'][field] = change
    timings = {}
    result = u.analyze(req, graph, actions, CONFIG, evidence=tampered, timings=timings)
    assert timings['reuse']['reused'] == []
    assert timings['reuse']['refused']['all'].startswith('identity_mismatch:') and field in timings['reuse']['refused']['all']
    assert timings['calls']['enumerate_minimal_paths'] == 1
    assert semantic(result) == semantic(recomputed)


@pytest.mark.parametrize('section', ['sources', 'configs'])
def test_a_changed_producer_source_or_config_refuses_reuse(chain_case, section):
    graph, actions, req, evidence, _ = chain_case
    tampered = copy.deepcopy(evidence)
    first = sorted(tampered['identity'][section])[0]
    tampered['identity'][section][first] = '0' * 64
    timings = {}
    u.analyze(req, graph, actions, CONFIG, evidence=tampered, timings=timings)
    assert timings['reuse']['reused'] == [] and section in timings['reuse']['refused']['all']


def test_a_different_graph_refuses_reuse():
    graph, actions = small_chain()
    req = request()
    evidence = selector_evidence(graph, actions, req)
    graph.add_node('EXTRA', name='EXTRA', type='User', enabled=True)
    timings = {}
    u.analyze(req, graph, actions, CONFIG, evidence=evidence, timings=timings)
    assert 'graph_fingerprint' in timings['reuse']['refused']['all']


def test_a_partial_label_is_recomputed_never_promoted_to_complete(chain_case):
    graph, actions, req, evidence, recomputed = chain_case
    partial = copy.deepcopy(evidence)
    partial['label']['candidates'][0]['label'] = 'inconclusive'
    timings = {}
    result = u.analyze(req, graph, actions, CONFIG, evidence=partial, timings=timings)
    assert timings['reuse']['refused'] == {'label': 'partial_or_inconclusive'}
    assert timings['calls'] == {'enumerate_minimal_paths': 0, 'label_task': 1, 'audit_task22': 0}
    assert semantic(result) == semantic(recomputed)


def test_an_incomplete_enumeration_or_cut_off_audit_is_not_reused(chain_case):
    graph, actions, req, evidence, _ = chain_case
    partial = copy.deepcopy(evidence)
    partial['enumeration']['status'] = 'inconclusive_timeout'
    partial['audit']['rejection_reason'] = 'dp_too_large: deadline reached while solving the exact DP'
    timings = {}
    u.analyze(req, graph, actions, CONFIG, evidence=partial, timings=timings)
    assert timings['reuse']['refused'] == {'enumeration': 'partial_or_inconclusive', 'audit': 'partial_or_inconclusive'}
    assert timings['calls']['enumerate_minimal_paths'] == 1 and timings['calls']['audit_task22'] == 1


def test_analyze_never_mutates_the_shared_evidence(chain_case):
    graph, actions, req, evidence, _ = chain_case
    before = json.dumps(evidence, sort_keys=True, default=str)
    u.analyze(req, graph, actions, CONFIG, evidence=evidence)
    assert json.dumps(evidence, sort_keys=True, default=str) == before


def test_reuse_on_an_adaptive_task_keeps_the_same_semantic_result():
    fixture = alert_switch()
    graph, actions = fixture['graph'], fixture['actions']
    req = request(entry=fixture['entry'], target=fixture['target'], horizon=fixture['horizon'])
    evidence = selector_evidence(graph, actions, req)
    timings = {}
    reused = u.analyze(req, graph, actions, CONFIG, evidence=evidence, timings=timings)
    recomputed = u.analyze(req, graph, actions, CONFIG)
    assert reused['analysis_level'] == recomputed['analysis_level'] == 'path_and_choke_point'
    assert recomputed['grounded_c5']['cache']['status'] == 'hit'  # the second analysis reuses the table, so it cannot differ by training
    assert semantic(reused) == semantic(recomputed)
    assert timings['calls'] == {'enumerate_minimal_paths': 0, 'label_task': 0, 'audit_task22': 0}


# ------------------------------------------------------------------------------------------------ deadline


def test_an_expired_workflow_deadline_is_inconclusive_never_unreachable_and_never_trained():
    graph, actions = small_chain()
    timings = {}
    result = u.analyze(request(), graph, actions, CONFIG, deadline=perf_counter() - 1, timings=timings)
    jsonschema.validate(result, SCHEMA)
    assert result['analysis_level'] == 'inconclusive' and result['ground_truth_status'] == 'inconclusive'
    assert result['training_summary'] == {'trained': False, 'not_trained_reason': 'workflow_deadline'}
    assert result['methods'] == {} and 'win_tie_loss' not in result
    assert timings['deadline_hit_before'] == 'enumeration'
    assert timings['calls'] == {'enumerate_minimal_paths': 0, 'label_task': 0, 'audit_task22': 0}


def test_a_deadline_after_proven_choke_points_keeps_them_but_stays_inconclusive(chain_case):
    graph, actions, req, evidence, recomputed = chain_case
    no_audit = copy.deepcopy(evidence)
    no_audit['audit'] = None
    timings = {}
    result = u.analyze(req, graph, actions, CONFIG, evidence=no_audit, deadline=perf_counter() - 1, timings=timings)
    jsonschema.validate(result, SCHEMA)
    assert timings['deadline_hit_before'] == 'adaptive_gate'
    assert result['analysis_level'] == 'inconclusive' and result['ground_truth_status'] != 'complete'
    assert result['choke_points'] == [c for c in recomputed['choke_points'] if c['ground_truth_status'] == 'complete']
    gate = result['adaptive_gate']
    assert gate['pass'] is None, 'the gate did not run, so this is unknown rather than a negative verdict'
    assert gate['status'] == 'inconclusive'
    assert gate['reasons'] == [
        'Hết ngân sách thời gian của workflow trước bước "adaptive_gate"; chưa đủ bằng chứng để kết luận.'
    ]
    assert result['training_summary'] == {'trained': False, 'not_trained_reason': 'workflow_deadline'}


def test_the_remaining_budget_is_passed_down_never_re_granted(monkeypatch):
    graph, actions = small_chain()
    seen = {}
    original_enumerate, original_audit = u.gt.enumerate_minimal_paths, v22.audit_task22

    def spy_enumerate(env, limits=None, use_slice=True, deadline=None):
        seen.setdefault('enumeration_deadlines', []).append(deadline)
        return original_enumerate(env, limits, use_slice=use_slice, deadline=deadline)

    def spy_audit(*args, **kwargs):
        seen['audit'] = kwargs
        return original_audit(*args, **kwargs)
    monkeypatch.setattr(u.gt, 'enumerate_minimal_paths', spy_enumerate)
    monkeypatch.setattr(v22, 'audit_task22', spy_audit)
    budget = 20.0
    deadline = perf_counter() + budget
    u.analyze(request(), graph, actions, CONFIG, deadline=deadline)
    # one absolute deadline everywhere: never re-granted as a fresh 30 s / 120 s budget
    assert seen['enumeration_deadlines'] and all(d == deadline for d in seen['enumeration_deadlines'])
    assert seen['audit']['deadline'] == deadline
    assert 0 < seen['audit']['deadline_seconds'] <= budget, 'the gate DP got more time than the workflow had left'


def test_the_workflow_budget_ends_before_the_api_kills_the_worker():
    from rladpath.api import service
    assert auto_analysis.WORKFLOW_BUDGET_SECONDS < service.AUTO_TIMEOUT_SECONDS
    assert sel.DEFAULT_BUDGETS['max_total_seconds'] == 360.0
