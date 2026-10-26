"""Registry of the V2.2 controlled demo tasks and the fail-closed dataset eligibility check.

A dataset is eligible only when the SHA-256 of the ZIP it was imported from equals a registered controlled ZIP AND the
registered entry/target really exist in its graph with the registered names. There is no fallback: any other dataset is refused.
The registry only maps ZIP -> tasks; it never carries reward, risk, Q-learning or seed settings (those come from the frozen configs).
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
REGISTRY = ROOT / 'configs/evaluation/v2_2_controlled_demo_tasks.json'
CONTRACT = 'V2.2_CONTROLLED'
POLICY_ROLES = ('policy_primary', 'policy_and_choke_primary')
CHOKE_ROLES = ('policy_and_choke_primary', 'choke_primary_policy_diagnostic')
ROLES = set(POLICY_ROLES) | set(CHOKE_ROLES)
TASK_FIELDS = ('task_id', 'entry', 'entry_name', 'target', 'target_name', 'goal_mode', 'horizon', 'role', 'choke_scope', 'headline')


class ControlledError(Exception):
    def __init__(self, code: str, message: str, http: int = 422):
        super().__init__(message)
        self.code, self.message, self.http = code, message, http


def load_registry(path=REGISTRY) -> dict:
    raw = Path(path).read_bytes()
    registry = json.loads(raw.decode('utf-8'))
    if registry.get('contract') != CONTRACT or not isinstance(registry.get('datasets'), list):
        raise ControlledError('registry_invalid', 'Registry V2.2 controlled không hợp lệ.', 500)
    seen = set()
    for group in registry['datasets']:
        if group.get('dataset_class') != 'adsynth_derived_controlled' or group.get('synthetic') is not True \
                or group.get('empirical') is not False or group.get('topology_overlay') is not True:
            raise ControlledError('registry_invalid', 'Registry khai báo sai phân loại dataset.', 500)
        if len(str(group.get('source_zip_sha256', ''))) != 64:
            raise ControlledError('registry_invalid', 'Registry thiếu SHA-256 của ZIP.', 500)
        for task in group['tasks']:
            if set(TASK_FIELDS) - set(task) or task['role'] not in ROLES or task['task_id'] in seen:
                raise ControlledError('registry_invalid', f"Task registry không hợp lệ: {task.get('task_id')}", 500)
            seen.add(task['task_id'])
    registry['registry_sha256'] = hashlib.sha256(raw).hexdigest()
    return registry


def source_zip_sha256(config: dict) -> str | None:
    """SHA-256 of the ZIP a registered dataset was imported from (the manifest integrity record), or None."""
    from rladpath.data.manifest import read_manifest
    try:
        manifest = read_manifest(config['manifest'])
    except (OSError, ValueError, KeyError):
        return None
    value = (manifest.get('integrity') or {}).get('source_zip_sha256') if isinstance(manifest, dict) else None
    return value if isinstance(value, str) else None


def find_group(registry: dict, sha256: str | None):
    return next((g for g in registry['datasets'] if sha256 and g['source_zip_sha256'] == sha256), None)


def check_graph(graph, task: dict):
    """Entry and target must exist with the registered names; otherwise the dataset is not the registered graph."""
    for kind in ('entry', 'target'):
        node = graph.nodes.get(task[kind])
        if node is None:
            raise ControlledError('task_not_in_graph', f"{task['task_id']}: {kind} {task[kind]} không có trong graph.")
        if str(node.get('name')).upper() != task[f'{kind}_name'].upper():
            raise ControlledError('task_name_mismatch', f"{task['task_id']}: tên {kind} trong graph là {node.get('name')!r}, "
                                  f"registry khai báo {task[f'{kind}_name']!r}.")


def claims_for(task: dict) -> dict:
    role = task['role']
    return {'role': role,
            'policyClaimAllowed': role in POLICY_ROLES,
            'policyIsDiagnosticOnly': role not in POLICY_ROLES,
            'chokePointClaimAllowed': role in CHOKE_ROLES,
            'note': {'policy_primary': 'Task so sánh chính sách; không có xếp hạng choke point trong phạm vi bằng chứng đã khóa.',
                     'policy_and_choke_primary': 'Task dùng được cho cả so sánh chính sách và choke point.',
                     'choke_primary_policy_diagnostic': 'Task dùng cho choke point; kết quả chính sách chỉ mang tính chẩn đoán '
                                                        '(gate chính sách của cấu trúc này không được dùng để tuyên bố thắng).'}[role]}


def task_view(task: dict) -> dict:
    return {'taskId': task['task_id'], 'entry': task['entry'], 'entryName': task['entry_name'], 'target': task['target'],
            'targetName': task['target_name'], 'goalMode': task['goal_mode'], 'horizon': task['horizon'],
            'demoRole': task['role'], 'headline': task['headline'], 'chokeScope': task['choke_scope'],
            'claims': claims_for(task)}


def eligibility(dataset_id: str, config: dict, graph, registry: dict | None = None) -> dict:
    """GET /api/v2-2/datasets/{id}/tasks body. Never raises for a normal dataset: reports eligible=false with the reason."""
    registry = registry or load_registry()
    sha = source_zip_sha256(config)
    base = {'datasetId': dataset_id, 'contract': CONTRACT, 'sourceZipSha256': sha, 'registrySha256': registry['registry_sha256']}
    group = find_group(registry, sha)
    if group is None:
        return {**base, 'eligible': False, 'datasetClass': None, 'tasks': [],
                'reason': 'Dataset này không phải một trong hai ZIP controlled V2.2 đã đăng ký '
                          '(v22_dev_2026102601.zip cho t1–t3, v22_ext_2026102701.zip cho t4–t6). '
                          'Hệ thống không tự chuyển sang R1/V2 và vẫn gắn nhãn V2.2.'}
    try:
        for task in group['tasks']:
            check_graph(graph, task)
    except ControlledError as error:
        return {**base, 'eligible': False, 'datasetClass': group['dataset_class'], 'tasks': [], 'reason': error.message}
    return {**base, 'eligible': True, 'reason': None, 'datasetClass': group['dataset_class'], 'group': group['group'],
            'synthetic': group['synthetic'], 'empirical': group['empirical'], 'topologyOverlay': group['topology_overlay'],
            'purpose': group['purpose'], 'tasks': [task_view(t) for t in group['tasks']]}
