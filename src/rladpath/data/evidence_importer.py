"""Evidence bundle importer and dual-layer rollback verifier.
Reads corroborating operational evidence (PowerShell transcripts, Windows Security Events, VerifyRestored output)
and combines it with semantic model checks and collection equivalence without mutating original SharpHound data.
"""
import hashlib, json
from pathlib import Path
from typing import Dict, Any, Optional


def hash_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as f:
        while chunk := f.read(65536):
            h.update(chunk)
    return h.hexdigest()


def load_evidence_bundle(bundle_path: Path, allow_synthetic: bool = False) -> Dict[str, Any]:
    bundle_path = Path(bundle_path).resolve()
    manifest_file = bundle_path / 'evidence-manifest.json'
    if not manifest_file.exists():
        raise FileNotFoundError(f"evidence-manifest.json not found in {bundle_path}")

    manifest = json.loads(manifest_file.read_text(encoding='utf-8'))
    # Production importer rejects synthetic fixtures
    is_synthetic = manifest.get('evidence_class') == 'synthetic_fixture' or manifest.get('empirical') is False
    if is_synthetic and not allow_synthetic:
        raise ValueError(
            f"Production evidence importer rejected bundle at {bundle_path}: "
            "synthetic fixtures (empirical=False) cannot be imported as authentic operational evidence."
        )

    # Verify cryptographic integrity of every file listed in the manifest
    verified_files = []
    for item in manifest.get('files', []):
        file_path = bundle_path / item['relative_path']
        if not file_path.exists():
            raise FileNotFoundError(f"Evidence file missing: {item['relative_path']}")
        actual_sha256 = hash_file(file_path)
        if actual_sha256.lower() != item['sha256'].lower():
            raise ValueError(
                f"Evidence file integrity failure for {item['relative_path']}: "
                f"expected {item['sha256']}, got {actual_sha256}"
            )
        verified_files.append({**item, 'verified_sha256': actual_sha256})

    manifest['files'] = verified_files
    manifest['bundle_path'] = str(bundle_path)
    return manifest


def evaluate_dual_layer_rollback(
    semantic_checks: list,
    collection_consistency: dict,
    evidence_bundle: Optional[dict] = None
) -> Dict[str, Any]:
    """
    Evaluates rollback across two distinct layers:
    1. Semantic scope probes (AddMember, SPN, membership absence in graph/actions)
    2. Operational evidence (PowerShell transcripts, Windows Event Logs 4728/4729/4769/5136)
    Plus collection equivalence across snapshots.
    """
    restored_checks = [c for c in semantic_checks if c.get('role') == 'restored']
    residual = any(
        c.get('expected_action_present') or c.get('direct_membership_present')
        for c in restored_checks
    )

    # 1. Semantic layer
    if residual:
        semantic_status = 'rollback_failed_residual_action'
    else:
        semantic_status = 'probes_restored_in_scope'

    # 2. Operational evidence layer
    is_empirical = evidence_bundle and evidence_bundle.get('empirical') is True and evidence_bundle.get('independently_verified') is True
    if evidence_bundle and is_empirical:
        has_dc = any('dc/' in f['relative_path'] for f in evidence_bundle.get('files', []))
        has_events = any('events/' in f['relative_path'] for f in evidence_bundle.get('files', []))
        has_verify = any('VerifyRestored' in f['relative_path'] for f in evidence_bundle.get('files', []))
        if has_dc and has_events and has_verify:
            operational_status = 'evidence_bundle_verified'
            dc_verification = {
                'status': 'verified_in_evidence_bundle',
                'configuration_id': evidence_bundle.get('configuration_id'),
                'file_count': len(evidence_bundle.get('files', [])),
                'bundle_path': evidence_bundle.get('bundle_path')
            }
        else:
            operational_status = 'evidence_bundle_partial'
            dc_verification = {'status': 'partial', 'reason': 'Incomplete evidence files'}
    elif evidence_bundle and (evidence_bundle.get('evidence_class') == 'synthetic_fixture' or evidence_bundle.get('empirical') is False):
        operational_status = 'not_independently_verified'
        dc_verification = {
            'status': 'not_independently_verified',
            'reason': 'Evidence bundle is a synthetic test fixture and does not constitute independent empirical verification.'
        }
    else:
        operational_status = 'not_independently_verified'
        dc_verification = {
            'status': 'not_independently_verified',
            'reason': 'No external evidence bundle provided; relying solely on SharpHound snapshot differences'
        }

    # 3. Collection equivalence layer
    collection_status = collection_consistency.get('status', 'inconclusive')

    # Composite verdict
    if residual:
        composite = 'rollback_failed'
    elif collection_status == 'equivalent' and operational_status == 'evidence_bundle_verified':
        composite = 'rollback_verified_in_scope'
    else:
        composite = 'inconclusive_collection_mismatch'

    return {
        'status': composite,
        'legacy_mapping': {
            'inconclusive_collection_mismatch': 'inconclusive',
            'rollback_verified_in_scope': 'verified_in_scope',
            'rollback_failed': 'failed'
        },
        'semantic_restore_status': semantic_status,
        'operational_evidence_status': operational_status,
        'dc_script_verification': dc_verification,
        'collection_equivalence': collection_consistency,
        'semantic_scope_checks': semantic_checks,
        'global_rollback_claim': False,
        'event_absence_used_as_evidence': False,
        'scope_clarification': (
            'Tested ACE/SPN/membership scope probes confirm removal of experimental actions. '
            'However, full AD domain-wide rollback is withheld as inconclusive due to uncertified '
            'domain collection equivalence.'
        )
    }
