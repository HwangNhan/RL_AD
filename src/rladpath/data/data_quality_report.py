"""Intake / build data-quality report: what a source contains, and nothing about what analysis will find.

The report classifies a source as `ready`, `ready_with_warnings` or `blocked_invalid_source`. Only a source that cannot be
read safely (malformed, unsupported schema, broken required identity) is blocked; a missing HighValue flag, a missing
optional collection, name-only local groups or an absent registered scenario are accepted with a warning. Nothing here
runs an exact search, deep analysis or RL, so no warning may say a path, a choke point or an adaptive opportunity does or
does not exist: those stay unknown until the exact analysis has run.

The body holds no timestamps and no raw objects (counts, types and identifiers' presence only), so the same inputs always
produce the same bytes. Provenance is category-level: a graph node does not carry its source file, so the member filename
is recorded per category and never guessed per node.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
from collections import Counter
from pathlib import Path

from rladpath.data import source_booleans as sb
from rladpath.data.loader import OPTIONAL_TYPES, REQUIRED_TYPES
from rladpath.experiment_v2 import task_scope
from rladpath.graph.capability_graph import is_local_administrators

SCHEMA_VERSION = 'rladpath-data-quality-v1'
FILE_SCHEMA = 'rladpath-data-quality-file-v1'
LIMITED_ENTRY_THRESHOLD = 3
LIMITED_TARGET_THRESHOLD = 3
KNOWN_NODE_TYPES = ('User', 'Group', 'Computer', 'Domain', 'GPO', 'OU', 'Container', 'Virtual')
SCOPES = ('source_highvalue', 'tier0_sid', 'high_privilege_sid', 'domain_object')

KNOWN_LIMITATIONS = [
    'Dataset không có HighValue không phải lỗi: vẫn có thể phân tích bằng target theo SID, domain object '
    'hoặc task do người dùng chọn có kiểm tra.',
    'Báo cáo intake không thể kết luận có hay không có hai route độc lập: điều đó chỉ được xác định bằng phân tích exact.',
    'Cơ hội thích ứng và nút thắt vẫn chưa kết luận cho tới khi phân tích exact hoàn tất; cảnh báo dữ liệu không thay thế kết luận đó.',
    'Trường nguồn bị thiếu hoặc sai kiểu được đếm riêng và không biến thành false (cũng không biến thành true).',
]


def _canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(',', ':'), default=str)


def _digest(value):
    return hashlib.sha256(_canonical(value).encode('utf-8')).hexdigest()


def _warning(code, severity, count, categories, impact, action):
    return {'code': code, 'severity': severity, 'count': int(count), 'categories': sorted(categories), 'impact': impact,
            'recommended_action': action}


def _properties(objects):
    return [o.get('Properties') for o in objects if isinstance(o, dict)]


def _by_category(loaded, *keys):
    return {category: sb.tally(_properties(loaded[category]), *keys) for category in sorted(loaded)}


def _sum_tally(per_category):
    total = {status: sum(t[status] for t in per_category.values()) for status in sb.STATUSES}
    invalid = Counter()
    for t in per_category.values():
        invalid.update(t['invalid_types'])
    return {**total, 'invalid_types': dict(sorted(invalid.items())), 'by_category': per_category}


def _identity(loaded, graph):
    ids, missing = Counter(), 0
    for objects in loaded.values():
        for o in objects:
            sid = o.get('ObjectIdentifier') if isinstance(o, dict) else None
            if isinstance(sid, str) and sid.strip():
                ids[sid] += 1
            else:
                missing += 1
    known = set(ids)
    members = aces = primary = 0
    for category, objects in loaded.items():
        for o in objects:
            if not isinstance(o, dict):
                continue
            if category == 'groups':
                members += sum(1 for m in o.get('Members', []) if m.get('ObjectIdentifier') not in known)
            aces += sum(1 for a in o.get('Aces', []) if a.get('PrincipalSID') is not None and a.get('PrincipalSID') not in known)
            pg = o.get('PrimaryGroupSID')
            primary += int(pg is not None and pg not in known)
    groups_total = with_id = name_only = recognised = computers_with = 0
    for o in loaded.get('computers', []):
        local = o.get('LocalGroups') or []
        computers_with += int(bool(local))
        for lg in local:
            groups_total += 1
            lid = lg.get('ObjectIdentifier')
            if isinstance(lid, str) and lid.strip():
                with_id += 1
                recognised += int(is_local_administrators(lid, o.get('ObjectIdentifier')))
            elif lg.get('Name'):
                name_only += 1
    types = Counter(data.get('type') for _, data in graph.nodes(data=True))
    return {
        'objects_missing_identifier': missing,
        'duplicate_identifiers': sum(1 for n in ids.values() if n > 1),
        'unsupported_node_types': {str(t): n for t, n in sorted(types.items(), key=lambda kv: str(kv[0])) if t not in KNOWN_NODE_TYPES},
        'dangling_references': {'group_members': members, 'ace_principals': aces, 'primary_groups': primary},
        'local_groups': {'computers_with_local_groups': computers_with, 'groups_total': groups_total,
                         'with_identifier': with_id, 'name_only': name_only, 'recognised_admin_groups': recognised,
                         'admin_to_edges': sum(1 for _, _, e in graph.edges(data=True) if e.get('relation') == 'AdminTo')},
    }, {str(t): n for t, n in sorted(types.items(), key=lambda kv: str(kv[0]))}


def _readiness(graph, actions, node_types, registered_scenarios):
    sources = task_scope._action_sources(actions)
    by_assurance = {name: 0 for name in task_scope.ENTRY_ASSURANCES}
    entries = eligible_entries = with_action = 0
    for node, data in graph.nodes(data=True):
        if data.get('type') not in task_scope.ENTRY_KINDS:
            continue
        entries += 1
        with_action += int(node in sources)
        found = task_scope.entry_assessment(graph, actions, node)
        by_assurance[found['assurance']] += 1
        eligible_entries += int(found['eligible'])
    by_scope = {name: 0 for name in SCOPES}
    eligible_targets = loose = 0
    for node in graph.nodes:
        candidate = task_scope.target_candidate(graph, node)
        if candidate['eligible']:
            eligible_targets += 1
            by_scope[candidate['target_scope']] += 1
        elif candidate['selectable']:
            loose += 1
    by_type = Counter(a.get('type') for a in actions.values())
    return {'nodes': graph.number_of_nodes(), 'edges': graph.number_of_edges(), 'node_types': node_types,
            'actions': {'count': len(actions), 'by_type': {str(k): n for k, n in sorted(by_type.items(), key=lambda kv: str(kv[0]))}},
            'entries': {'total': entries, 'eligible': eligible_entries, 'with_outgoing_action': with_action,
                        'by_assurance': by_assurance},
            'targets': {'eligible': eligible_targets, 'by_scope': by_scope, 'selectable_without_identity_scope': loose},
            'registered_scenarios': int(registered_scenarios)}


def _warnings(collections, identity, booleans, readiness):
    out = []
    hv, ac = booleans['highvalue'], booleans['admincount']
    if hv['true'] == 0:
        out.append(_warning('no_source_highvalue', 'info', 0, [], 'Nguồn không đánh dấu đối tượng HighValue nào nên scope source_highvalue trống.',
                            'Dùng chế độ tự động (target theo SID/domain) hoặc tự chọn task có kiểm tra.'))
    if hv['missing']:
        out.append(_warning('highvalue_missing', 'info', hv['missing'], [c for c, t in hv['by_category'].items() if t['missing']],
                            'Một số đối tượng không có thuộc tính HighValue; thiếu không được hiểu là false.',
                            'Kiểm tra bộ thu thập; tiếp tục với target theo SID hoặc task tự chọn.'))
    if hv['invalid']:
        out.append(_warning('highvalue_invalid_type', 'warning', hv['invalid'], [c for c, t in hv['by_category'].items() if t['invalid']],
                            'HighValue sai kiểu bị bỏ qua: không được coi là true, cũng không là xác nhận false; đối tượng đó không thành target nguồn.',
                            'Thu thập lại hoặc sửa nguồn nếu cần target HighValue; các phần còn lại vẫn dùng được.'))
    if ac['invalid']:
        out.append(_warning('admincount_invalid_type', 'warning', ac['invalid'], [c for c, t in ac['by_category'].items() if t['invalid']],
                            'admincount sai kiểu bị bỏ qua; không dùng làm bằng chứng đặc quyền hay thấp quyền.',
                            'Thu thập lại hoặc sửa nguồn nếu cần thuộc tính này.'))
    local = identity['local_groups']
    if local['name_only']:
        out.append(_warning('local_group_identity_missing', 'warning', local['name_only'], ['computers'],
                            'Local group chỉ có tên, thiếu ObjectIdentifier: không dựng AdminTo từ tên nên có thể thiếu quan hệ quản trị cục bộ.',
                            'Thu thập lại LocalGroups kèm ObjectIdentifier (cần quyền thu thập phù hợp).'))
    if collections['missing_optional']:
        out.append(_warning('optional_collection_missing', 'info', len(collections['missing_optional']), collections['missing_optional'],
                            'Thiếu collection tùy chọn; chúng không được mô hình hóa nên không ảnh hưởng graph hiện tại.',
                            'Không cần hành động nếu chỉ phân tích đường tấn công trong graph hiện có.'))
    if collections['missing_required']:
        out.append(_warning('required_collection_missing', 'warning', len(collections['missing_required']), collections['missing_required'],
                            'Thiếu collection bắt buộc nên graph có thể không đầy đủ.', 'Thu thập lại đủ các collection bắt buộc.'))
    if identity['objects_missing_identifier']:
        out.append(_warning('object_identifier_missing', 'warning', identity['objects_missing_identifier'], [],
                            'Đối tượng thiếu ObjectIdentifier không thể đưa vào graph.', 'Kiểm tra bộ thu thập và nguồn.'))
    dangling = sum(identity['dangling_references'].values())
    if dangling:
        out.append(_warning('dangling_references', 'warning', dangling, [],
                            'Một số tham chiếu trỏ tới đối tượng không có trong nguồn và bị bỏ qua khi dựng graph.',
                            'Kiểm tra độ đầy đủ của thu thập (collection thiếu hoặc lọc quá hẹp).'))
    if identity['unsupported_node_types']:
        out.append(_warning('unsupported_node_type', 'warning', sum(identity['unsupported_node_types'].values()), [],
                            'Có node thuộc loại chưa được hỗ trợ trong mô hình.', 'Không cần hành động; các node đó không được dùng làm entry/target.'))
    # GD8: an absent registered scenario is no longer a data-quality fact (the user flow no longer offers scenarios), so no
    # `no_registered_scenario` warning is produced. Reports stored earlier may still carry it; the UI ignores it.
    entries = readiness['entries']['eligible']
    if entries < LIMITED_ENTRY_THRESHOLD:
        out.append(_warning('limited_entry_candidates', 'warning' if entries == 0 else 'info', entries, [],
                            'Có ít entry hợp lệ (có hành động xuất phát và không có tín hiệu đặc quyền).',
                            'Xem danh sách entry và lý do loại; cân nhắc thu thập thêm session/ACL.'))
    targets = readiness['targets']['eligible']
    if targets < LIMITED_TARGET_THRESHOLD:
        out.append(_warning('limited_target_scope', 'warning' if targets == 0 else 'info', targets, [],
                            'Có ít target đủ điều kiện theo định danh (HighValue nguồn, SID Tier-0/đặc quyền cao, domain object).',
                            'Tự chọn target có kiểm tra hoặc dùng chế độ tự động rà toàn bộ.'))
    return out


def inputs_fingerprint(source_zip_sha256, parser_version, graph_schema_version, action_model_version,
                       scenarios_fingerprint):
    """What a stored report is valid for. Any change (new parser, new scenarios, other source) means rebuild."""
    return _digest([SCHEMA_VERSION, source_zip_sha256, parser_version, graph_schema_version, action_model_version,
                    sb.POLICY_VERSION, scenarios_fingerprint])


def build_report(loaded, graph, actions, *, dataset_id, members, optional_present, source_zip_sha256, source_zip_name,
                 collector_version, schema_versions, parser_version, graph_schema_version, action_model_version,
                 registered_scenarios, scenarios_fingerprint):
    """The deterministic report for an already-loaded source and its built graph. No exact search, no RL."""
    counts = {c: len(objects) for c, objects in sorted(loaded.items())}
    collections = {'present': sorted(loaded), 'missing_required': [c for c in REQUIRED_TYPES if c not in loaded],
                   'missing_optional': sorted(set(OPTIONAL_TYPES) - set(optional_present)),
                   'object_counts': counts, 'empty': sorted(c for c, n in counts.items() if n == 0)}
    identity, node_types = _identity(loaded, graph)
    booleans = {'highvalue': _sum_tally(_by_category(loaded, 'highvalue', 'HighValue')),
                'admincount': _sum_tally(_by_category(loaded, 'admincount'))}
    readiness = _readiness(graph, actions, node_types, registered_scenarios)
    warnings = _warnings(collections, identity, booleans, readiness)
    fingerprint = inputs_fingerprint(source_zip_sha256, parser_version, graph_schema_version, action_model_version,
                                     scenarios_fingerprint)
    return {'schema_version': SCHEMA_VERSION, 'status': 'ready_with_warnings' if warnings else 'ready', 'dataset_id': dataset_id,
            'provenance': {'provenance_level': 'category', 'source_zip_sha256': source_zip_sha256, 'source_zip_name': source_zip_name,
                           'collector_version': collector_version, 'schema_versions': dict(sorted((schema_versions or {}).items())),
                           'member_filenames': dict(sorted(members.items())), 'parser_version': parser_version,
                           'graph_schema_version': graph_schema_version, 'action_model_version': action_model_version,
                           'canonicalisation_policy': sb.POLICY_VERSION},
            'collections': collections, 'identity': identity, 'booleans': booleans, 'readiness': readiness,
            'warnings': warnings, 'known_limitations': list(KNOWN_LIMITATIONS), 'inputs_fingerprint': fingerprint}


def blocked_report(dataset_id, code, message):
    """A source that cannot be read safely. The only way a report is `blocked_invalid_source`."""
    return {'schema_version': SCHEMA_VERSION, 'status': 'blocked_invalid_source', 'dataset_id': dataset_id,
            'blocked': {'code': code, 'message': str(message)[:500]}, 'warnings': [], 'known_limitations': list(KNOWN_LIMITATIONS)}


# ------------------------------------------------------------------------------------- persistence


def report_path(directory, dataset_id, parser_version):
    """One file per dataset AND parser version: a report written under an older parser is never overwritten."""
    safe = re.sub(r'[^A-Za-z0-9_.-]', '_', f'{dataset_id}.{parser_version}')
    return Path(directory) / f'{safe}.quality.json'


def write_report(path, body):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps({'schema': FILE_SCHEMA, 'sha256': _digest(body), 'body': json.loads(_canonical(body))},
                         ensure_ascii=False, indent=1)
    temporary = path.with_name(path.name + '.tmp')
    with open(temporary, 'w', encoding='utf-8') as handle:
        handle.write(payload)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(temporary, path)


def read_report(path):
    """(body, None) when valid, else (None, 'missing' | 'unreadable' | 'schema' | 'digest')."""
    path = Path(path)
    if not path.is_file():
        return None, 'missing'
    try:
        raw = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None, 'unreadable'
    if not isinstance(raw, dict) or raw.get('schema') != FILE_SCHEMA:
        return None, 'schema' if isinstance(raw, dict) and 'schema' in raw else 'unreadable'
    body = raw.get('body')
    if not isinstance(body, dict) or raw.get('sha256') != _digest(body):
        return None, 'digest'
    return body, None


def summary_of(body):
    """The small additive block the dataset API carries; absent keys never raise."""
    warnings = body.get('warnings') or []
    return {'status': body.get('status'), 'schemaVersion': body.get('schema_version'),
            'warningCount': len(warnings), 'warningCodes': [w['code'] for w in warnings],
            'highvalueTrue': ((body.get('booleans') or {}).get('highvalue') or {}).get('true'),
            'eligibleEntries': ((body.get('readiness') or {}).get('entries') or {}).get('eligible'),
            'eligibleTargets': ((body.get('readiness') or {}).get('targets') or {}).get('eligible'),
            'parserVersion': (body.get('provenance') or {}).get('parser_version')}
