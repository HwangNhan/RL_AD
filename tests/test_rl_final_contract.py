"""rl_final_completion_v1: what a goal means, the hand-computed environment contract, input flags, the cache, jobs and shutdown.
Probabilities are hand-set fixtures. No research data is read and no Q-table is trained in this file."""
from __future__ import annotations

import gzip
import json
import math
from pathlib import Path
import subprocess
import sys
from threading import Barrier, Thread
from types import SimpleNamespace

import networkx as nx
import pytest

from rladpath.api import grounded_v2_api as gapi
from rladpath.env import grounded_eval_contract_v1 as contract
from rladpath.env import grounded_exact_eval_v2 as ev
from rladpath.env import grounded_transition_v2 as gt2
from rladpath.experiment_v2 import choke_semantics_v1 as cs
from rladpath.experiment_v2 import goal_semantics_v1 as goals
from rladpath.experiment_v2 import grounded_analysis_v1 as ga
from rladpath.experiment_v2 import grounded_q_cache_v1 as cache
from rladpath.graph.capability_graph import build_multigraph

ROOT = Path(__file__).resolve().parents[1]
DA = 'S-DA'


def world(nodes, actions, entry, target, horizon=3, goal_mode='OBJECT_CONTROL', memberships=(), table=None):
    graph = nx.MultiDiGraph()
    for node, kind in nodes.items():
        graph.add_node(node, type=kind, name=node.split('#')[0], enabled=True)
    for member, group in memberships:
        graph.add_edge(member, group, relation='MemberOf')
    catalog = {a['id']: a for a in actions}
    manifest = gt2.explicit_manifest(catalog, {a: (table or {}).get(a, (0.1, 0.1)) for a in catalog}, scope={'fixture': 'rl_final'})
    return gt2.GroundedEnv(graph, catalog, entry, target, horizon, manifest, goal_mode)


def control(i, source, target):
    return {'id': i, 'type': 'CONTROL_OBJECT', 'capability': 'GenericAll', 'source': source, 'target': target}


def add_self(i, actor, group):
    return {'id': i, 'type': 'ADD_MEMBER', 'capability': 'AddMember', 'source': actor, 'target': group, 'actor': actor, 'member': actor, 'permission_holder': actor}


def after(env, *actions):
    state = env.initial_state()
    for action in actions:
        state = env.next_state(state, action, 'success')
    return state.ad_state


# ---- the eight goal fixtures -----------------------------------------------------------------------------------------------------
NODES = {'ALICE': 'User', 'BOB': 'User', DA: 'Group'}


def test_1_a_controlled_account_added_to_the_group_is_a_member_but_not_object_control():
    env = world(NODES, [add_self('m', 'ALICE', DA)], 'ALICE', DA)
    assert 'm' in env.available(env.initial_state().ad_state)
    ad = after(env, 'm')
    meaning = goals.classify(env.base_env, ad, DA)
    assert meaning['controlled_member_of_target'] is True and meaning['controlled_members'] == ['ALICE']
    assert meaning['controls_target_object'] is False and env.base_env.is_goal(ad) is False


def test_1b_the_same_edge_reaches_a_privilege_goal():
    env = world(NODES, [add_self('m', 'ALICE', DA)], 'ALICE', DA, goal_mode='PRIVILEGE_REACHED')
    assert env.base_env.is_goal(after(env, 'm')) is True


def test_2_an_uncontrolled_account_in_the_group_gives_the_agent_nothing():
    env = world(NODES, [], 'ALICE', DA, memberships=[('BOB', DA)])
    meaning = goals.classify(env.base_env, env.initial_state().ad_state, DA)
    assert meaning['controlled_member_of_target'] is False and meaning['controls_target_object'] is False


def test_3_rights_on_the_group_are_object_control_and_add_no_member():
    env = world(NODES, [control('c', 'ALICE', DA)], 'ALICE', DA)
    ad = after(env, 'c')
    meaning = goals.classify(env.base_env, ad, DA)
    assert env.base_env.is_goal(ad) is True and meaning['controls_target_object'] is True
    assert meaning['controlled_member_of_target'] is False and meaning['controlled_members'] == []


def test_4_nested_membership_counts_through_the_models_own_function():
    env = world({**NODES, 'G1': 'Group'}, [], 'ALICE', DA, memberships=[('ALICE', 'G1'), ('G1', DA)])
    assert goals.classify(env.base_env, env.initial_state().ad_state, DA)['controlled_members'] == ['ALICE']


def test_5_a_start_that_is_already_the_goal_takes_no_action():
    env = world({'ALICE': 'User', 'X': 'User'}, [control('c', 'ALICE', 'X')], 'ALICE', 'ALICE')
    assert env.legal_actions(env.initial_state()) == ['c']       # the locked env does not look at the goal
    # The locked evaluator asks the policy anyway; that is the case this contract settles.
    assert ev.evaluate(env, lambda s: 'c')['expected_actions'] == 1.0
    result = contract.evaluate(env, lambda s: pytest.fail('no decision at a goal start'))
    assert result == {**contract.INITIAL_GOAL_RESULT}
    solved = contract.solve(env)
    assert solved['value'] == 0.0 and solved['choose'](env.initial_state()) is None
    assert contract.static_path_evaluate(env, [])['p_goal'] == 1.0
    # The trainer never sees this state: the active path refuses a goal start before training.
    graph = env.base_env.G
    with pytest.raises(ga.AnalysisError) as refused:
        ga.build_env(graph, env.actions_dict, 'ALICE', 'ALICE', 'OBJECT_CONTROL', 1)
    assert refused.value.code == 'bad_endpoints'
    reach = cs.goal_reachability(env)
    assert reach['status'] == cs.REACHABLE and reach['witness_actions'] == [] and reach['already_goal'] is True


def test_6_controlling_the_group_is_not_controlling_a_domain_controller():
    env = world({**NODES, 'DC1': 'Computer'}, [control('c', 'ALICE', DA)], 'ALICE', DA)
    ad = after(env, 'c')
    assert goals.classify(env.base_env, ad, DA)['controls_domain_controller'] == 'unsupported'
    assert goals.classify(env.base_env, ad, DA, dc_nodes=['DC1'])['controls_domain_controller'] is False
    env_dc = world({**NODES, 'DC1': 'Computer'}, [control('d', 'ALICE', 'DC1')], 'ALICE', DA)
    assert goals.classify(env_dc.base_env, after(env_dc, 'd'), DA, dc_nodes=['DC1'])['controls_domain_controller'] is True


def test_7_a_node_with_the_same_name_but_another_identity_is_not_the_goal():
    env = world({'ALICE': 'User', 'DOMAIN ADMINS#1': 'Group', 'DOMAIN ADMINS#2': 'Group'}, [control('w', 'ALICE', 'DOMAIN ADMINS#2')], 'ALICE', 'DOMAIN ADMINS#1')
    assert env.base_env.G.nodes['DOMAIN ADMINS#1']['name'] == env.base_env.G.nodes['DOMAIN ADMINS#2']['name']
    assert env.base_env.is_goal(after(env, 'w')) is False
    assert cs.goal_reachability(env)['status'] == cs.UNREACHABLE


def test_8_kerberoast_grants_only_the_ticket(monkeypatch):
    nodes = {'ALICE': 'User', 'SVC': 'User'}
    action = {'id': 'k', 'type': 'KERBEROAST', 'capability': 'hasspn', 'source': 'ALICE', 'target': 'SVC'}
    env = world(nodes, [action], 'ALICE', 'SVC')
    ad = after(env, 'k')
    assert 'SVC' in ad.obtained_tickets and 'SVC' not in ad.controlled_principals
    assert env.base_env.is_goal(ad) is False
    ticket = world(nodes, [action], 'ALICE', 'SVC', goal_mode='TGS_ACQUIRED')
    assert ticket.base_env.is_goal(after(ticket, 'k')) is True


def test_every_goal_mode_the_form_offers_has_a_published_meaning():
    assert set(goals.GOAL_MODE_MEANING) == {'OBJECT_CONTROL', 'PRIVILEGE_REACHED', 'MEMBERSHIP_REACHED', 'REPLICATION_REACHED', 'TGS_ACQUIRED', 'TICKET_OBTAINED'}


def test_reachability_can_ask_about_membership_on_the_same_model():
    env = world(NODES, [control('c', 'ALICE', DA)], 'ALICE', DA)
    assert cs.goal_reachability(env)['status'] == cs.REACHABLE
    assert cs.goal_reachability(env, goal_predicate=goals.controlled_member_predicate(DA))['status'] == cs.UNREACHABLE


# ---- environment and evaluator, computed by hand ----------------------------------------------------------------------------------
def two_steps(horizon=3):
    return world({'E': 'User', 'A': 'User', 'G': 'User', 'X': 'User'}, [control('a', 'E', 'A'), control('g', 'A', 'G'), control('x', 'E', 'X')], 'E', 'G', horizon, table={'a': (0.2, 0.1), 'g': (0.1, 0.1), 'x': (0.0, 0.0)})


def test_outcomes_are_exclusive_and_sum_to_one():
    env = two_steps()
    state = env.initial_state()
    for action in env.legal_actions(state):
        distribution = env.outcome_distribution(state, action)
        assert [kind for _, kind in distribution] == ['success', 'failure', 'detected']
        assert math.isclose(sum(p for p, _ in distribution), 1.0, abs_tol=1e-12)


def test_rewards_of_each_outcome():
    env = two_steps()
    start = env.initial_state()
    nxt, reward, done, info = env.outcome(start, 'a', 'success')
    assert (reward, done, info['terminal_reason']) == (-1.0, False, None) and 'A' in nxt.ad_state.controlled_principals
    failed, reward, done, _ = env.outcome(start, 'a', 'failure')
    assert (reward, done) == (-1.0, False) and failed.failed_actions == frozenset({'a'}) and 'a' not in env.legal_actions(failed)
    assert failed.ad_state.controlled_principals == start.ad_state.controlled_principals and failed.ad_state.remaining_steps == 2
    caught, reward, done, info = env.outcome(start, 'a', 'detected')
    assert (reward, done, info['terminal_reason']) == (-51.0, True, 'detected') and env.legal_actions(caught) == []
    _, reward, done, info = env.outcome(nxt, 'g', 'success')
    assert (reward, done, info['terminal_reason']) == (99.0, True, 'goal')


def test_dead_end_and_horizon_add_no_reward_of_their_own():
    dead = world({'E': 'User', 'D': 'User', 'G': 'User'}, [control('d', 'E', 'D')], 'E', 'G', 3)
    _, reward, done, info = dead.outcome(dead.initial_state(), 'd', 'success')
    assert (reward, done, info['terminal_reason']) == (-1.0, True, 'dead_end')
    short = two_steps(horizon=1)
    _, reward, done, info = short.outcome(short.initial_state(), 'a', 'success')
    assert (reward, done, info['terminal_reason']) == (-1.0, True, 'horizon')
    assert short.abandon(short.initial_state()) == (0.0, True)


def test_a_hand_computed_policy_return_and_the_identity():
    env = world({'E': 'User', 'G': 'User'}, [control('g', 'E', 'G')], 'E', 'G', 1, table={'g': (0.2, 0.1)})
    result = contract.evaluate(env, lambda s: 'g')
    # 0.7 * 99 + 0.2 * (-1) + 0.1 * (-51) = 64.0
    assert result['return'] == pytest.approx(64.0) and result['p_goal'] == pytest.approx(0.7) and result['p_detected'] == pytest.approx(0.1) and result['expected_actions'] == pytest.approx(1.0)
    assert result['return'] == pytest.approx(100 * result['p_goal'] - 50 * result['p_detected'] - result['expected_actions'])
    assert contract.solve(env)['value'] == pytest.approx(64.0)


def test_dp_and_evaluator_agree_and_a_timeout_is_not_an_outcome():
    env = two_steps()
    solved = contract.solve(env)
    assert contract.evaluate(env, solved['choose'])['return'] == pytest.approx(solved['value'], abs=1e-9)
    with pytest.raises(contract.Timeout):
        contract.solve(env, deadline=0.0)


# ---- input flags ------------------------------------------------------------------------------------------------------------------
def user(sid, name, **props):
    return {'ObjectIdentifier': sid, 'Properties': {'name': name, **props}, 'Aces': [], 'SPNTargets': [], 'HasSIDHistory': []}


@pytest.mark.parametrize('bad', ['false', 'False', 'true', 1, 0, None, []])
def test_a_flag_of_the_wrong_type_is_false_and_reported(bad):
    graph = build_multigraph({'users': [user('U1', 'A', enabled=bad, hasspn=bad, dontreqpreauth=bad)]})
    node = graph.nodes['U1']
    assert (node['enabled'], node['hasspn'], node['dontreqpreauth']) == (False, False, False)
    assert {i['flag'] for i in graph.graph['input_flag_issues']} == {'enabled', 'hasspn', 'dontreqpreauth'}


def test_real_booleans_and_missing_flags_keep_their_meaning():
    graph = build_multigraph({'users': [user('U1', 'A', enabled=True, hasspn=True), user('U2', 'B')]})
    assert graph.nodes['U1']['enabled'] is True and graph.nodes['U1']['hasspn'] is True and graph.nodes['U1']['dontreqpreauth'] is False
    assert graph.nodes['U2']['enabled'] is False and 'input_flag_issues' not in graph.graph


# ---- cache ------------------------------------------------------------------------------------------------------------------------
KEY = 'a' * 64
TABLE = {(('s', 1), (), False): {'x': 1.5}}


def rewrite(tmp_path, change):
    """Rewrites a valid pair as a corrupted one with a correct hash, so only the content check can catch it."""
    import hashlib
    cache.save(tmp_path, KEY, TABLE, {'task': 't'})
    data, meta = tmp_path / f'{KEY}.json.gz', tmp_path / f'{KEY}.meta.json'
    raw = change(gzip.decompress(data.read_bytes()).decode('utf-8'))
    payload = gzip.compress(raw.encode('utf-8'), mtime=0)
    data.write_bytes(payload)
    record = json.loads(meta.read_text(encoding='utf-8'))
    record.update(bytes=len(payload), sha256=hashlib.sha256(payload).hexdigest())
    meta.write_text(json.dumps(record), encoding='utf-8')


def test_cache_round_trip(tmp_path):
    cache.save(tmp_path, KEY, TABLE, {'task': 't'})
    assert cache.load(tmp_path, KEY)[0] == TABLE
    assert cache.load(tmp_path, 'b' * 64) is None


@pytest.mark.parametrize('change,reason', [
    (lambda s: s.replace('1.5', 'NaN'), 'non_finite_value'), (lambda s: s.replace('1.5', 'Infinity'), 'non_finite_value'), (lambda s: s.replace('1.5', '1e999'), 'value_schema'),
    (lambda s: s.replace('1.5', '"x"'), 'value_schema'), (lambda s: s.replace('1.5', 'true'), 'value_schema'),
    (lambda s: s.replace('{"x":1.5}', '{"x":1.5,"x":2.5}'), 'duplicate_key'), (lambda s: s.replace('{"x":1.5}', '{"":1.5}'), 'value_schema'),
    (lambda s: s.replace('[[[["s",1],[],false],{"x":1.5}]]', '[[[["s",1],[],false],{"x":1.5}],[[["s",1],[],false],{"x":2.5}]]'), 'duplicate_state'),
    (lambda s: s.replace('[["s",1],[],false]', '"flat"'), 'row_schema'), (lambda s: s.replace('[["s",1],[],false]', '[{"a":1}]'), 'row_schema'),
])
def test_damaged_content_is_a_controlled_cache_error(tmp_path, change, reason):
    rewrite(tmp_path, change)
    with pytest.raises(cache.CacheCorrupt) as error:
        cache.load(tmp_path, KEY)
    assert error.value.reason == reason


def test_provenance_must_match(tmp_path):
    cache.save(tmp_path, KEY, TABLE, {'task': 't'})
    assert cache.load(tmp_path, KEY, expected_provenance={'task': 't'})[0] == TABLE
    with pytest.raises(cache.CacheCorrupt) as error:
        cache.load(tmp_path, KEY, expected_provenance={'task': 'other'})
    assert error.value.reason == 'provenance_mismatch'


def test_a_programming_error_is_not_turned_into_a_cache_error(tmp_path, monkeypatch):
    cache.save(tmp_path, KEY, TABLE, {'task': 't'})
    monkeypatch.setattr(cache, '_tuple', lambda x: (_ for _ in ()).throw(RuntimeError('bug')))
    with pytest.raises(RuntimeError):
        cache.load(tmp_path, KEY)


def test_the_cache_key_changes_with_every_part_it_is_bound_to(monkeypatch):
    base = dict(dataset_sha256='d', config_sha256='c', task={'goal_mode': 'OBJECT_CONTROL', 'horizon': 4}, seed=1, manifest_sha256='m', source_fingerprint='s')
    key = ga.cache_key(**base)
    assert ga.cache_key(**base) == key
    for name, value in (('dataset_sha256', 'x'), ('config_sha256', 'x'), ('task', {'goal_mode': 'PRIVILEGE_REACHED', 'horizon': 4}), ('seed', 2), ('manifest_sha256', 'x'), ('source_fingerprint', 'x')):
        assert ga.cache_key(**{**base, name: value}) != key
    monkeypatch.setattr(cache, 'SCHEMA', 'other')
    assert ga.cache_key(**base) != key


def test_the_source_fingerprint_follows_the_q_sources(tmp_path):
    for rel in ga.Q_SOURCE_FILES:
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_bytes((ROOT / rel).read_bytes())
    same = ga.q_source_fingerprint(tmp_path)
    assert same == ga.q_source_fingerprint(ROOT)
    target = tmp_path / ga.Q_SOURCE_FILES[0]
    target.write_bytes(target.read_bytes() + b'\n# changed')
    assert ga.q_source_fingerprint(tmp_path) != same


# ---- jobs -------------------------------------------------------------------------------------------------------------------------
class FakeProcess:
    def __init__(self):
        self.pid, self.code = 4242, None

    def poll(self):
        return self.code

    def kill(self):
        self.code = -9

    def wait(self, timeout=None):
        return self.code


@pytest.fixture
def jobs(tmp_path, monkeypatch):
    monkeypatch.setattr(gapi, 'ANALYSES_DIR', tmp_path / 'analyses')
    monkeypatch.setattr(gapi, 'CACHE_DIR', tmp_path / 'cache')
    gapi.PROCS.clear()
    gapi.RESERVED['slot'] = False
    graph = nx.MultiDiGraph()
    graph.add_node('E', name='E')
    graph.add_node('T', name='T')
    monkeypatch.setattr(gapi, '_dataset_identity', lambda service, dataset: ('p', 'sha', 'n', graph))
    monkeypatch.setattr(gapi, '_service', lambda: None)
    monkeypatch.setattr(gapi.release_lock, 'verify_config', lambda root: None)
    monkeypatch.setattr(gapi.process_identity, 'wait_for_token', lambda pid, alive: 'token')
    monkeypatch.setattr(gapi, '_ensure_watchdog', lambda: None)
    (tmp_path / 'analyses').mkdir()
    yield tmp_path
    gapi.PROCS.clear()
    gapi.RESERVED['slot'] = False


REQUEST = dict(datasetId='D', entry='E', target='T', goalMode='OBJECT_CONTROL', seed=None, researchSupplementary=False, waitSeconds=0)


def test_two_simultaneous_requests_start_one_worker(jobs, monkeypatch):
    started = []

    def popen(*args, **kwargs):
        started.append(args)
        return FakeProcess()
    monkeypatch.setattr(gapi.subprocess, 'Popen', popen)
    barrier, outcomes = Barrier(8), []

    def call():
        barrier.wait()
        try:
            outcomes.append(gapi.start_analysis(SimpleNamespace(**REQUEST))['status'])
        except gapi.HTTPException as error:
            outcomes.append(error.status_code)
    threads = [Thread(target=call) for _ in range(8)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert len(started) == 1 and outcomes.count(429) == 7


def test_a_failed_start_releases_the_slot(jobs, monkeypatch):
    def popen(*args, **kwargs):
        raise OSError('cannot start')
    monkeypatch.setattr(gapi.subprocess, 'Popen', popen)
    with pytest.raises(gapi.HTTPException):
        gapi.start_analysis(SimpleNamespace(**REQUEST))
    assert gapi.RESERVED['slot'] is False


def test_cancel_stops_only_this_job_and_is_terminal(jobs, monkeypatch):
    process = FakeProcess()
    monkeypatch.setattr(gapi.subprocess, 'Popen', lambda *a, **k: process)
    analysis = gapi.start_analysis(SimpleNamespace(**REQUEST))['analysisId']
    assert gapi.cancel(analysis)['status'] == 'cancelled' and process.code == -9 and not gapi.PROCS
    assert gapi.cancel(analysis)['status'] == 'cancelled'


def test_a_reused_pid_is_not_killed_after_a_restart(jobs, monkeypatch):
    analysis = 'f' * 32
    folder = jobs / 'analyses' / analysis
    folder.mkdir()
    gapi._write(folder / 'request.json', {'datasetId': 'D'})
    gapi._write(folder / 'worker.json', {'pid': 4242, 'startToken': 'old'})
    monkeypatch.setattr(gapi.process_identity, 'start_token', lambda pid: 'another process')
    import psutil
    monkeypatch.setattr(psutil, 'Process', lambda pid: pytest.fail('must not touch a reused PID'))
    assert gapi.cancel(analysis)['status'] == 'cancelled'


def test_a_job_past_the_limit_is_timed_out_without_any_polling(jobs, monkeypatch):
    process = FakeProcess()
    monkeypatch.setattr(gapi.subprocess, 'Popen', lambda *a, **k: process)
    monkeypatch.setattr(gapi, 'TIMEOUT_SECONDS', -1)
    analysis = gapi.start_analysis(SimpleNamespace(**REQUEST))['analysisId']
    assert gapi._running() == []                  # what the watchdog thread calls
    assert process.code == -9 and gapi.status(analysis)['status'] == 'timed_out'


def test_completed_is_never_reported_without_a_result(jobs, monkeypatch):
    process = FakeProcess()
    monkeypatch.setattr(gapi.subprocess, 'Popen', lambda *a, **k: process)
    analysis = gapi.start_analysis(SimpleNamespace(**REQUEST))['analysisId']
    process.code = 0
    view = gapi.status(analysis)
    assert view['status'] == 'failed' and view['error']['code'] == 'worker_crashed'


# ---- CSV --------------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize('text', ['=cmd()', '+1', '-1', '@x', '\tx'])
def test_csv_text_cells_cannot_be_formulas(text):
    assert gapi._text_cell(text) == "'" + text


def test_csv_keeps_numeric_columns_numeric():
    edge = {'actionId': '=a', 'type': 'T', 'sourceName': '=cmd()', 'targetName': 'B', 'occupancy': 0.5}
    method = {'top3': [edge], 'delta_V': -1.5}
    result = {'comparison': {'rows': []}, 'choke_points': {'occupancy_horizon': 4, 'methods': {m: method for m in gapi.METHOD_KEYS}}}
    table = gapi.export_csv(result)
    assert "'=cmd()" in table and ',=cmd()' not in table and ',0.5,4' in table and ',-1.5,' in table


# ---- shutdown ---------------------------------------------------------------------------------------------------------------------
@pytest.mark.skipif(sys.platform != 'win32', reason='Windows process tree')
def test_stopping_a_service_also_stops_its_children():
    import run_app
    code = "import subprocess,sys,time;p=subprocess.Popen([sys.executable,'-c','import time;time.sleep(60)']);print(p.pid,flush=True);time.sleep(60)"
    parent = subprocess.Popen([sys.executable, '-c', code], stdout=subprocess.PIPE, text=True)
    child_pid = int(parent.stdout.readline())
    import psutil
    assert psutil.pid_exists(child_pid)
    run_app.stop_tree(parent)
    parent.stdout.close()
    assert parent.poll() is not None and psutil.wait_procs([psutil.Process(child_pid)], timeout=5)[1] == [] if psutil.pid_exists(child_pid) else True


# ---- official results served by the app ---------------------------------------------------------------------------------------
def _completion_copy(tmp_path):
    from rladpath.api import rl_final_completion_api as api
    import shutil
    source = ROOT / api.OUT_REL
    if not (source / 'RESULTS_MANIFEST.json').is_file():
        pytest.fail('RESULTS_MANIFEST.json is missing: run scripts/rl_final_completion_report.py')
    target = tmp_path / api.OUT_REL
    target.mkdir(parents=True)
    records = json.loads((source / 'RESULTS_MANIFEST.json').read_text(encoding='utf-8'))['files']
    for name in [*records, 'RESULTS_MANIFEST.json']:
        shutil.copy(source / name, target / name)
    return api, target


def test_official_results_are_complete_and_wins_match_the_rule(tmp_path):
    api, _ = _completion_copy(tmp_path)
    result = api.load_results(tmp_path)
    assert result['run'] == {'qRuns': 615, 'baselineRows': 123, 'sameQAsRegistered': 615}
    assert result['runKind'] == 'REPRODUCTION' and 'not a new independent holdout' in result['scope']
    assert {(r['metric_key'], r['baseline']) for r in result['wins']} == {(r['metric_key'], r['baseline']) for r in result['comparison'] if r['decision'] == 'Q_ADVANTAGE'}
    for row in result['wins']:
        low, high = row['ci95_low'], row['ci95_high']
        assert row['difference_favoring_q'] > 0 and low > 0 and high > 0 and row['groups_w_t_l'][0] >= 6, row['metric_key']
    # Measured with the old protocol this one counted as a win. It does not under the common protocol.
    assert not [r for r in result['wins'] if r['metric_key'] == 'load_or_planning_seconds' and r['baseline'] == 'Dijkstra fewest hop']


def test_official_results_refuse_a_changed_file(tmp_path):
    from fastapi import HTTPException
    api, target = _completion_copy(tmp_path)
    (target / 'RL_STRENGTHS.csv').write_bytes((target / 'RL_STRENGTHS.csv').read_bytes() + b'\n')
    with pytest.raises(HTTPException) as caught:
        api.load_results(tmp_path)
    assert caught.value.status_code == 503 and caught.value.detail['code'] == 'rl_completion_results_changed'


def test_official_results_refuse_a_missing_manifest_and_a_win_outside_the_rule(tmp_path):
    import hashlib
    from fastapi import HTTPException
    api, target = _completion_copy(tmp_path)
    lines = (target / 'RL_STRENGTHS.csv').read_text(encoding='utf-8').splitlines()
    (target / 'RL_STRENGTHS.csv').write_text('\n'.join(lines[:-1]) + '\n', encoding='utf-8')
    manifest = json.loads((target / 'RESULTS_MANIFEST.json').read_text(encoding='utf-8'))
    manifest['files']['RL_STRENGTHS.csv'] = hashlib.sha256((target / 'RL_STRENGTHS.csv').read_bytes()).hexdigest()
    (target / 'RESULTS_MANIFEST.json').write_text(json.dumps(manifest), encoding='utf-8')
    with pytest.raises(HTTPException) as caught:
        api.load_results(tmp_path)
    assert caught.value.detail['code'] == 'rl_completion_results_inconsistent'
    (target / 'RESULTS_MANIFEST.json').unlink()
    with pytest.raises(HTTPException) as caught:
        api.load_results(tmp_path)
    assert caught.value.detail['code'] == 'rl_completion_results_missing'
