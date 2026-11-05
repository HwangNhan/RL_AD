"""Target scope with provenance, entry assurance, and validation of explicitly chosen tasks.

Three rules shape everything here:

* Identity, not names. A target is a Tier-0 / domain / high-value object because of its object identifier (SID/RID),
  its parsed type, or a property the *source* carried (`highvalue`). A display name is returned for people to read and is
  never consulted to decide eligibility, scope or privilege.
* Unknown stays unknown. "No privileged signal found" is `no_known_privileged_signal`, never proof of low privilege;
  missing data is `unknown`, never `False`.
* Validation proves inputs, not outcomes. `user_selected_validated` / `registered_scenario` mean the endpoints exist, the
  goal and horizon are supported and the environment builds. A small prescreen is only a diagnostic; it never produces a
  route, a choke point or an adaptive opportunity (`claims` says so explicitly).
"""
from __future__ import annotations

import hashlib
from pathlib import Path
from time import perf_counter

import yaml

from rladpath.env.attack_path_env import AttackPathEnv
from rladpath.evaluation import choke_point_ground_truth as gt
from rladpath.evaluation.choke_point_targets import (HIGH_PRIVILEGE_BUILTIN_RIDS, TIER0_BUILTIN_RIDS, TIER0_DOMAIN_RIDS,
                                                     parse_sid, privileged_closure, target_eligibility)
from rladpath.scenarios import validate_scenario

TASK_MODES = ('auto', 'registered_scenario', 'user_selected_validated')
EXPLICIT_MODES = ('registered_scenario', 'user_selected_validated')
SCOPE_ORDER = ('user_selected_validated', 'registered_scenario', 'source_highvalue', 'tier0_sid', 'high_privilege_sid',
               'domain_object')
ENTRY_ASSURANCES = ('explicit_low_privilege', 'no_known_privileged_signal', 'rejected_known_privileged', 'unknown')
ENTRY_KINDS = ('User', 'Computer')
# Exactly the goal modes the unified pipeline (`unified_v22.GOAL_MODES`) can analyse; a test keeps the two in step.
# TICKET_OBTAINED exists in the environment but the analyzer does not support it, so it is refused by name.
USER_GOAL_MODES = ('OBJECT_CONTROL', 'PRIVILEGE_REACHED', 'REPLICATION_REACHED', 'MEMBERSHIP_REACHED', 'TGS_ACQUIRED')
MIN_HORIZON, MAX_HORIZON = 1, 12
SUPPORTED_ACTION_MODELS = ('a1-capabilities-v2', 'a3-capabilities-v2')
# The prescreen is a diagnostic with a small budget: a cut-off is "inconclusive", never "unreachable".
PRESCREEN_LIMITS = {'max_states': 5000, 'max_seconds': 2.0, 'max_raw_paths': 5000}
EXPLICIT_SELECTOR_VERSION = 'not_applicable_explicit_task'
HIGHVALUE_EVIDENCE = 'source marks the object highvalue=true'
NO_SIGNAL_NOTE = ('Không phát hiện tín hiệu đặc quyền trong dữ liệu nguồn; đây không phải chứng minh tuyệt đối '
                  'rằng tài khoản thấp quyền.')

_IDENTITY_SCOPE = {'domain_object': 'domain_object', 'tier0_group': 'tier0_sid',
                   'high_privilege_group': 'high_privilege_sid'}


def _source_highvalue(data):
    """(is_highvalue, ambiguous). Only a real boolean True is evidence; a string such as "false" is neither evidence
    nor a negative, it is an ambiguous value that must not silently become one or the other."""
    data = data or {}
    value = data.get('highvalue')
    # The graph builder records highvalue_status; a node built elsewhere may carry a raw non-boolean value instead.
    ambiguous = data.get('highvalue_status') == 'invalid' or (value is not None and not isinstance(value, bool))
    return value is True, ambiguous


def _node(graph, node):
    return graph.nodes[node] if isinstance(node, str) and node in graph else None


def _page(items, limit, offset):
    limit = max(1, min(int(limit), 200))
    offset = max(0, int(offset))
    return items[offset:offset + limit], limit, offset


def _matches(needle, *values):
    if not needle:
        return True
    haystack = ' '.join(str(value) for value in values).casefold()
    return needle.casefold() in haystack


# ------------------------------------------------------------------------------------- targets


def target_candidate(graph, node):
    """One node as a target: identity scope + provenance when the locked gate admits it, else why not."""
    data = _node(graph, node)
    if data is None:
        return {'id': node, 'found': False, 'eligible': False, 'selectable': False, 'target_scope': None,
                'also_scopes': [], 'security_class': None, 'reason': 'not found in dataset', 'provenance': {}}
    kind = data.get('type')
    highvalue, ambiguous = _source_highvalue(data)
    meta = target_eligibility(node, data, source_highvalue=highvalue)
    sid, rid, sid_scope = parse_sid(node)
    out = {'id': node, 'found': True, 'name': data.get('name', node), 'type': kind, 'eligible': bool(meta['eligible']),
           'target_scope': None, 'also_scopes': [], 'security_class': meta['target_security_class'],
           'selectable': kind not in (None, 'Virtual'), 'reason': meta['target_eligibility_reason'],
           'scope_if_user_selected': 'user_selected_validated'}
    if not meta['eligible']:
        out['provenance'] = {'object_identifier': node, 'source_category': kind, 'source_value': highvalue,
                             'source_value_ambiguous': ambiguous}
        return out
    scopes = []
    if highvalue:
        scopes.append('source_highvalue')
    if meta['target_security_class'] in _IDENTITY_SCOPE:
        scopes.append(_IDENTITY_SCOPE[meta['target_security_class']])
    scopes.sort(key=SCOPE_ORDER.index)
    out['target_scope'], out['also_scopes'] = scopes[0], scopes[1:]
    if out['target_scope'] == 'source_highvalue':
        out['provenance'] = {'object_identifier': node, 'source_category': kind, 'source_property': 'highvalue',
                             'source_value': True, 'evidence': HIGHVALUE_EVIDENCE}
    else:
        out['provenance'] = {'object_identifier': node, 'source_category': kind, 'sid': sid, 'rid': rid,
                             'sid_scope': sid_scope, 'mapping': meta['target_eligibility_reason'],
                             'tier0': meta['target_security_class'] == 'tier0_group'
                             if meta['target_security_class'] != 'domain_object' else None}
    return out


def list_targets(graph, *, q=None, limit=50, offset=0, scope=None, selectable=False):
    """Deterministic page of target candidates. `selectable=False` lists identity-eligible targets only; `True` also
    lists every ordinary node a user may choose (they carry no identity scope)."""
    rows = []
    summary = {'nodes': graph.number_of_nodes(), 'eligible_count': 0, 'source_highvalue_count': 0}
    for node in graph.nodes:
        candidate = target_candidate(graph, node)
        if candidate['eligible']:
            summary['eligible_count'] += 1
            summary['source_highvalue_count'] += int(candidate['target_scope'] == 'source_highvalue'
                                                     or 'source_highvalue' in candidate['also_scopes'])
        if not (candidate['eligible'] or (selectable and candidate['selectable'])):
            continue
        if scope and candidate['target_scope'] != scope:
            continue
        if not _matches(q, candidate['id'], candidate.get('name')):
            continue
        rows.append(candidate)
    rows.sort(key=lambda c: (SCOPE_ORDER.index(c['target_scope']) if c['target_scope'] else len(SCOPE_ORDER), c['id']))
    items, limit, offset = _page(rows, limit, offset)
    return {'items': items, 'total': len(rows), 'limit': limit, 'offset': offset, 'summary': summary}


# ------------------------------------------------------------------------------------- entries


def _privileged_groups(graph, node):
    """Privileged groups the node belongs to through MemberOf edges, recognised by SID/RID only."""
    found = []
    for group in sorted(privileged_closure(graph, node)):
        _, rid, sid_scope = parse_sid(group)
        if (sid_scope == 'builtin' and (rid in TIER0_BUILTIN_RIDS or rid in HIGH_PRIVILEGE_BUILTIN_RIDS)) or (
                sid_scope == 'domain' and rid in TIER0_DOMAIN_RIDS):
            found.append(group)
    return found


def _action_sources(actions):
    return {a.get('actor', a.get('source')) if a.get('type') == 'ADD_MEMBER' else a.get('source')
            for a in actions.values()}


def entry_assessment(graph, actions, node, target=None, explicit_evidence=None):
    """Entry eligibility and privilege assurance. Only identifiers and source properties are read."""
    data = _node(graph, node)
    if data is None:
        return {'id': node, 'type': None, 'assurance': 'unknown', 'eligible': False, 'rejections': ['not_found'],
                'warnings': [], 'evidence': {}, 'note': 'Không tìm thấy ID này trong dataset.'}
    kind = data.get('type')
    rejections, warnings = [], []
    if kind not in ENTRY_KINDS:
        rejections.append('unsupported_entry_type')
    if target is not None and node == target:
        rejections.append('entry_equals_target')
    if kind == 'User' and data.get('enabled') is False:
        rejections.append('disabled_account')
    if node not in _action_sources(actions):
        rejections.append('no_outgoing_action')
    highvalue, ambiguous = _source_highvalue(data)
    groups = _privileged_groups(graph, node)
    evidence = {'source_highvalue': highvalue, 'privileged_groups': groups}
    if highvalue or groups:
        assurance = 'rejected_known_privileged'
        rejections.append('known_privileged')
        note = 'Có bằng chứng đặc quyền trong dữ liệu nguồn.'
    elif explicit_evidence:
        assurance, evidence = 'explicit_low_privilege', {**evidence, **explicit_evidence}
        note = 'Nguồn có bằng chứng tường minh về foothold thấp quyền.'
    elif ambiguous:
        assurance, note = 'unknown', 'Thuộc tính highvalue không phải boolean: không dùng làm bằng chứng.'
        warnings.append('highvalue_not_boolean')
    elif data.get('admincount') is True:
        assurance, note = 'unknown', 'Thuộc tính admincount=true: không đủ để kết luận thấp quyền hay đặc quyền.'
        warnings.append('admincount_true')
    else:
        assurance, note = 'no_known_privileged_signal', NO_SIGNAL_NOTE
    return {'id': node, 'name': data.get('name', node), 'type': kind, 'assurance': assurance,
            'eligible': not rejections, 'rejections': rejections, 'warnings': warnings, 'evidence': evidence,
            'note': note}


def list_entries(graph, actions, *, q=None, limit=50, offset=0, assurance=None, target=None):
    rows = []
    for node, data in graph.nodes(data=True):
        if data.get('type') not in ENTRY_KINDS or not _matches(q, node, data.get('name')):
            continue
        row = entry_assessment(graph, actions, node, target)
        if assurance and row['assurance'] != assurance:
            continue
        rows.append(row)
    rows.sort(key=lambda r: (0 if r['eligible'] else 1, r['id']))
    items, limit, offset = _page(rows, limit, offset)
    return {'items': items, 'total': len(rows), 'limit': limit, 'offset': offset}


# ------------------------------------------------------------------------------------- validation


def _claims(valid, prescreen_status=None):
    """What validation proved. `inputs_valid` is the only thing it checks, so it is the only boolean. Everything an exact
    analysis decides is None (unknown) with an explicit status, never False: a prescreen signal is not a proof, and
    "not evaluated" is not "absent"."""
    return {'inputs_valid': bool(valid), 'path_proven': None, 'choke_point_verified': None, 'adaptive_opportunity': None,
            'path_status': 'prescreen_signal' if prescreen_status == 'prescreen_path_found' else 'not_evaluated',
            'choke_point_status': 'not_evaluated', 'adaptive_status': 'not_evaluated'}


def _prescreen(env, limits):
    """Diagnostic only. Complete + no path is the one refusal; any cut-off stays "inconclusive"."""
    found = gt.enumerate_minimal_paths(env, dict(limits), use_slice=True)
    status = found.get('status')
    paths = found.get('paths') or []
    if status == 'complete_reachable':
        label = 'prescreen_path_found'
    elif status == 'complete_unreachable':
        label = 'prescreen_unreachable'
    else:
        label = 'prescreen_inconclusive'
    return {'status': label, 'enumeration_status': status, 'limits': dict(limits), 'minimality_proven': False,
            'route_hops': min((len(p.get('actions', p) if isinstance(p, dict) else p) for p in paths), default=None),
            'note': 'Chẩn đoán sơ bộ với ngân sách nhỏ; không phải kết quả exact và không đưa vào routes.'}


def validate_task(graph, actions, dataset_id, task, *, mode, scenario=None, allow_privileged_entry=False,
                  explicit_entry_evidence=None, prescreen_limits=None):
    """Check an explicit task before any run exists. Returns a record; nothing is raised for a bad task."""
    limits = dict(prescreen_limits or PRESCREEN_LIMITS)
    entry, target = task.get('entry'), task.get('target')
    goal, horizon = task.get('goal_mode'), task.get('horizon')
    rejections, warnings = [], []
    out = {'valid': False, 'mode': mode, 'dataset_id': dataset_id,
           'task': {'entry': entry, 'target': target, 'goal_mode': goal, 'horizon': horizon},
           'rejections': rejections, 'warnings': warnings, 'entry': None, 'target': None,
           'prescreen': {'status': 'not_run', 'limits': limits}, 'claims': _claims(False)}
    entry_found, target_found = _node(graph, entry) is not None, _node(graph, target) is not None
    if not entry_found:
        rejections.append('entry_not_found')
    if not target_found:
        rejections.append('target_not_found')
    if entry_found and target_found and entry == target:
        rejections.append('entry_equals_target')
    if goal in AttackPathEnv.GOAL_MODES and goal not in USER_GOAL_MODES:
        rejections.append('pipeline_goal_mode_unsupported')  # the environment knows it, the unified analyzer does not
    elif goal not in USER_GOAL_MODES:
        rejections.append('goal_mode_unsupported')
    if isinstance(horizon, bool) or not isinstance(horizon, int) or not MIN_HORIZON <= horizon <= MAX_HORIZON:
        rejections.append('horizon_out_of_range')
    version = graph.graph.get('action_model_version')
    if version not in SUPPORTED_ACTION_MODELS:
        rejections.append('action_model_unsupported')
    if entry_found:
        assessment = entry_assessment(graph, actions, entry, target if target_found else None,
                                      explicit_evidence=explicit_entry_evidence)
        out['entry'] = assessment
        if 'known_privileged' in assessment['rejections']:
            if allow_privileged_entry:
                warnings.append('entry_privileged_by_scenario_policy')
            else:
                rejections.append('entry_known_privileged')
        for raw, code in (('no_outgoing_action', 'entry_no_outgoing_action'),
                          ('unsupported_entry_type', 'entry_unsupported_type'), ('disabled_account', 'entry_disabled')):
            if raw in assessment['rejections']:
                rejections.append(code)
        if assessment['assurance'] in ('no_known_privileged_signal', 'unknown'):
            warnings.append(f"entry_assurance_{assessment['assurance']}")
    if target_found:
        candidate = target_candidate(graph, target)
        chosen_scope = 'registered_scenario' if mode == 'registered_scenario' else 'user_selected_validated'
        out['target'] = {**candidate, 'target_scope': chosen_scope, 'also_scopes': [],
                         'provenance': {'selection': chosen_scope, 'object_identifier': target,
                                        'source_category': candidate['type'],
                                        'underlying_scope': candidate['target_scope'],
                                        'underlying_also_scopes': candidate['also_scopes'],
                                        'underlying_evidence': candidate['reason'],
                                        **({'scenario': scenario} if scenario else {})}}
        if not candidate['selectable']:
            rejections.append('target_not_selectable')
        if goal == 'REPLICATION_REACHED' and candidate['type'] != 'Domain':
            rejections.append('goal_mode_target_mismatch')
    if not rejections:
        try:
            env = AttackPathEnv(graph, actions, entry, target, horizon, goal, action_model_version=version)
        except ValueError as error:
            rejections.append('environment_invalid')
            out['environment_error'] = str(error)
        else:
            started = perf_counter()
            out['prescreen'] = _prescreen(env, limits)
            out['prescreen']['seconds'] = round(perf_counter() - started, 3)
            if out['prescreen']['status'] == 'prescreen_unreachable':
                rejections.append('target_unreachable_complete')
            elif out['prescreen']['status'] == 'prescreen_inconclusive':
                warnings.append('prescreen_inconclusive_limits')
    out['valid'] = not rejections
    out['claims'] = _claims(out['valid'], out['prescreen']['status'])
    return out


# ------------------------------------------------------------------------------------- registered scenarios


def registered_scenarios(dataset_id, graph, actions, directory):
    """Scenario files registered for this dataset only. Auto-discovered scenarios are not registered scenarios."""
    items, rejected = [], []
    for path in sorted(Path(directory).glob('*.yaml')):
        raw_bytes = path.read_bytes()
        try:
            scenario = yaml.safe_load(raw_bytes.decode('utf-8-sig'))
        except (yaml.YAMLError, UnicodeDecodeError):
            continue
        if not isinstance(scenario, dict) or scenario.get('dataset_id') != dataset_id:
            continue
        name = scenario.get('name')
        try:
            source, target = validate_scenario(scenario, dataset_id, graph, actions)
        except ValueError as error:
            rejected.append({'id': name, 'reason': str(error)})
            continue
        items.append({'id': name, 'version': hashlib.sha256(raw_bytes).hexdigest()[:16], 'path': path.name,
                      'entry': source, 'entry_name': graph.nodes[source].get('name', source),
                      'target': target, 'target_name': graph.nodes[target].get('name', target),
                      'goal_mode': scenario.get('goal_mode', 'OBJECT_CONTROL'), 'horizon': scenario.get('horizon', 8),
                      'goal_mode_supported': scenario.get('goal_mode', 'OBJECT_CONTROL') in USER_GOAL_MODES,
                      # The analyzer builds its environment from entry/target/goal only, so a scenario that needs a
                      # non-default goal_spec cannot be analysed faithfully and is refused rather than approximated.
                      'goal_spec_extra': sorted(set((scenario.get('goal_spec') or {}) if isinstance(scenario.get('goal_spec') or {}, dict)
                                                    else {'goal_spec'}) - {'goal_mode', 'target'}),
                      'allow_privileged_entry': scenario.get('allow_privileged_entry') is True})
    items.sort(key=lambda item: str(item['id']))
    return {'items': items, 'rejected': rejected}


def resolve_scenario(dataset_id, graph, actions, directory, scenario_id):
    """Validate a registered scenario of THIS dataset by id; anything else is `scenario_not_found`."""
    found = registered_scenarios(dataset_id, graph, actions, directory)
    item = next((s for s in found['items'] if s['id'] == scenario_id), None)
    if item is None:
        return {'valid': False, 'mode': 'registered_scenario', 'dataset_id': dataset_id,
                'rejections': ['scenario_not_found'], 'warnings': [], 'claims': _claims(False),
                'prescreen': {'status': 'not_run'}, 'task': None, 'entry': None, 'target': None}
    task = {'entry': item['entry'], 'target': item['target'], 'goal_mode': item['goal_mode'], 'horizon': item['horizon']}
    scenario = {'id': item['id'], 'version': item['version'], 'path': item['path']}
    result = validate_task(graph, actions, dataset_id, task, mode='registered_scenario', scenario=scenario,
                           allow_privileged_entry=item['allow_privileged_entry'])
    if item['goal_spec_extra']:
        result['rejections'].append('pipeline_goal_spec_unsupported')
        result['valid'], result['claims'] = False, _claims(False, result['prescreen']['status'])
    return {**result, 'scenario': scenario, 'task': task}


# ------------------------------------------------------------------------------------- receipt


def explicit_task_receipt(validation, graph, *, mode, dataset_id):
    """The task-selection receipt of a run whose endpoints were chosen by the caller: the selector was bypassed and
    this says so, with everything that was verified about the inputs (and nothing about the outcome)."""
    task = validation['task']
    entry, target = validation['entry'] or {}, validation['target'] or {}
    name = lambda n: graph.nodes[n].get('name', n) if n in graph else n  # noqa: E731
    return {
        'selector_version': EXPLICIT_SELECTOR_VERSION, 'uses_q_table_or_outcomes': False, 'mode': 'manual',
        'task_selection_mode': mode, 'dataset_id': dataset_id, 'outcome': 'selected', 'selector_bypassed': True,
        'selector_bypass_reason': f'explicit_task:{mode}',
        'selected': {'entry': task['entry'], 'entry_name': name(task['entry']), 'target': task['target'],
                     'target_name': name(task['target']), 'goal_mode': task['goal_mode'], 'horizon': task['horizon'],
                     'target_security_class': target.get('security_class'), 'target_scope': target.get('target_scope'),
                     'entry_assurance': entry.get('assurance')},
        'entry_assurance': entry.get('assurance'), 'entry_evidence': entry.get('evidence'),
        'entry_warnings': entry.get('warnings', []),
        'target_scope': target.get('target_scope'), 'target_provenance': target.get('provenance'),
        'scenario': validation.get('scenario'),
        'validation': {'valid': validation['valid'], 'rejections': validation['rejections'],
                       'warnings': validation['warnings'], 'claims': validation['claims']},
        'prescreen': validation['prescreen'],
        'selection_final': True, 'selection_scope': 'partial', 'stop_reason': 'explicit_task',
        'candidate_pairs_considered': 0, 'considered_pairs': [], 'retry_queue': [], 'retry_pending_count': 0,
        'coverage': {'shortlist': {}, 'universe': {}},
        'search_budgets': {}, 'effective_search_limits': {},
    }
