"""In-run evidence handed from the auto selector to `unified_v22.analyze`, so the selected task's exact results are
not computed a second time.

What may be reused is exactly what the selector already proved for the SAME task on the SAME graph with the SAME
code and configuration: the minimal-path enumeration, the counterfactual choke-point labels and the adaptive-gate
audit. Each part is reused only when it is complete; anything partial or inconclusive is recomputed (or, when the
time is gone, reported as inconclusive). Counterfactual graphs are never shared: `label_task` already ran every
removal on its own clone, and that whole label is reused or recomputed as one unit.

The object never comes from a client request: `auto_analysis` builds it in-process from the selector's own rows.
Nothing is persisted across runs.
"""
from __future__ import annotations

import copy
import hashlib
from pathlib import Path

from rladpath.evaluation import choke_point_ground_truth as gt

EVIDENCE_VERSION = 'task-evidence-v1'
SCOPE = 'auto_selector_selected_task'
ROOT = Path(__file__).resolve().parents[3]

# The code that produces the reusable parts. A change to any of these files changes the identity.
PRODUCER_SOURCES = ('src/rladpath/evaluation/choke_point_ground_truth.py', 'src/rladpath/experiment_v2/v22.py',
                    'src/rladpath/experiment_v2/adaptive_gate.py', 'src/rladpath/env/attack_path_env.py',
                    'src/rladpath/actions/action_model.py', 'src/rladpath/experiment_v2/auto_analysis.py')
# Configuration the parts depend on (risk model + gate parameters + action risk table).
PRODUCER_CONFIGS = ('configs/v2_2_risk_freeze.yaml', 'configs/v2_2.yaml', 'configs/v2_2_action_risk.yaml')
COMPLETE_SEARCH = ('complete_reachable', 'complete_unreachable')


def _sha(rel, root=ROOT):
    path = Path(root) / rel
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None


def identity(graph, actions, task, *, root=ROOT):
    """Everything that can change the reusable results. Display names are deliberately not part of it."""
    return {'version': EVIDENCE_VERSION,
            'graph_fingerprint': gt.graph_fingerprint(graph),
            'catalog_fingerprint': gt.catalog_fingerprint(actions),
            'ground_truth_contract': gt.CONTRACT_VERSION,
            'entry': task['entry'], 'target': task['target'],
            'goal_mode': task['goal_mode'], 'horizon': int(task['horizon']),
            'sources': {rel: _sha(rel, root) for rel in PRODUCER_SOURCES},
            'configs': {rel: _sha(rel, root) for rel in PRODUCER_CONFIGS}}


def build(graph, actions, task, parts, *, root=ROOT):
    """Evidence for the selected task from the selector's private parts (enumeration / label / audit)."""
    parts = parts or {}
    return {'version': EVIDENCE_VERSION, 'scope': SCOPE, 'identity': identity(graph, actions, task, root=root),
            'enumeration': copy.deepcopy(parts.get('enumeration')), 'label': copy.deepcopy(parts.get('label')),
            'audit': copy.deepcopy(parts.get('audit')), 'limits': copy.deepcopy(parts.get('limits'))}


def enumeration_complete(enumeration):
    return bool(enumeration) and enumeration.get('status') in COMPLETE_SEARCH


def label_complete(label):
    """Exact only when the base search and every counterfactual removal finished; no row may be inconclusive."""
    if not label or label.get('ground_truth_status') != 'complete':
        return False
    for row in label.get('candidates', []):
        if row.get('label') == 'inconclusive':
            return False
        counterfactual = row.get('counterfactual')
        if counterfactual is not None and counterfactual.get('status') not in COMPLETE_SEARCH:
            return False
    return True


def audit_complete(audit):
    """The gate audit is exact when its enumeration completed and its DP was not cut off."""
    if not audit:
        return False
    if audit.get('enumeration_status') != 'complete_reachable':
        return False
    reason = str(audit.get('rejection_reason') or '')
    return not (reason.startswith('dp_too_large') or reason.startswith('deadline_reached'))


def reusable(evidence, current_identity):
    """Return ({part: deep copy}, {part: reason refused}). Only exact, matching, complete parts are handed out."""
    refused = {}
    if not evidence:
        return {}, {'all': 'no_evidence'}
    if evidence.get('version') != EVIDENCE_VERSION or evidence.get('scope') != SCOPE:
        return {}, {'all': 'unknown_evidence_version_or_scope'}
    mismatched = sorted(k for k in current_identity if evidence.get('identity', {}).get(k) != current_identity[k])
    if mismatched:
        return {}, {'all': 'identity_mismatch:' + ','.join(mismatched)}
    parts = {}
    for name, complete in (('enumeration', enumeration_complete), ('label', label_complete), ('audit', audit_complete)):
        value = evidence.get(name)
        if value is None:
            refused[name] = 'not_computed_by_selector'
        elif not complete(value):
            refused[name] = 'partial_or_inconclusive'
        else:
            parts[name] = copy.deepcopy(value)  # analyze may annotate rows; the selector's copy stays untouched
    return parts, refused
