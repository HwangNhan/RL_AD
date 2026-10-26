"""A1 collection limitations shared by organizer, pipeline and reports."""
V3_QUALITY = {
    'quality_status': 'biased_collection',
    'comparison_validity': 'limited',
    'limitations': [
        'Collector account differs from baseline',
        'WIN01/WIN02 availability differs from baseline',
        'Direct global edge-count comparison against B0 is invalid',
        'Pass-the-Hash is not verified',
    ],
    'allowed_claims': [
        'LAB.PTH01 membership in local-admin groups is observed',
        'AdminTo capability is observed in V3',
    ],
    'disallowed_claims': [
        'complete B0 versus V3 action-count comparison',
        'verified Pass-the-Hash',
        'exploit success',
    ],
}


def dataset_quality(manifest):
    if manifest.get('stage')=='AD_SNAPSHOT' and manifest.get('status')=='pending_review':
        return {'quality_status':'pending_review','comparison_validity':'unknown',
                'limitations':['ZIP/schema integrity is not collection completeness or ground-truth approval',
                               'No matched baseline or independent expected outcome has been reviewed'],
                'allowed_claims':['Validated input integrity and bounded modeled analysis'],
                'disallowed_claims':['verified collection completeness','verified exploitation','verified rollback']}
    quality = {key: manifest.get(key, value) for key, value in {
        'quality_status': 'functional_test_only', 'comparison_validity': 'valid',
        'limitations': [], 'allowed_claims': [], 'disallowed_claims': [],
    }.items()}
    # V3 provenance cannot be downgraded by a scenario setting.
    if manifest.get('dataset_id') == 'A1_V3_LOCAL_ADMIN':
        quality.update(V3_QUALITY)
    return quality
