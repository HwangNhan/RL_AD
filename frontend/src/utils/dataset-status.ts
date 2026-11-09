export interface DatasetIntegrityInfo {
  status: 'verified' | 'pending' | 'failed' | 'empty' | 'registered'
  integrityBadge: string
  reviewBadge?: string
  canAnalyze: boolean
  isPending: boolean
  isFailed: boolean
  isVerified: boolean
  warningText: string | null
}

export function evaluateDatasetIntegrity(dataset: {
  id?: string
  validationStatus?: string
  nodeCount?: number | null
  integrityPassed?: boolean
} | null | undefined): DatasetIntegrityInfo {
  if (!dataset || !dataset.id) {
    return {
      status: 'empty',
      integrityBadge: 'Insufficient Data',
      canAnalyze: false,
      isPending: false,
      isFailed: false,
      isVerified: false,
      warningText: null,
    }
  }

  const raw = String(dataset.validationStatus ?? 'registered').toLowerCase()
  const hasGraph = typeof dataset.nodeCount === 'number' && dataset.nodeCount > 0

  // 1. Failed dataset: MUST BE BLOCKED
  if (raw === 'failed' || raw === 'corrupted' || raw === 'invalid') {
    return {
      status: 'failed',
      integrityBadge: 'Insufficient Data',
      canAnalyze: false,
      isPending: false,
      isFailed: true,
      isVerified: false,
      warningText: 'Dataset failed integrity or structure validation and cannot be analyzed.',
    }
  }

  // GD10: no dataset is "verified" because of its id. A dataset is verified only by what the backend says about it (validationStatus 'verified', or
  // 'validated' with a passed integrity check, below); two datasets with the same facts always get the same status.

  // 2. Technically valid dataset that can continue to analysis.
  if (raw === 'validated_pending_review' || raw === 'pending_review' || raw.includes('pending')) {
    return {
      status: 'pending',
      integrityBadge: 'Technically Valid',
      canAnalyze: hasGraph,
      isPending: true,
      isFailed: false,
      isVerified: false,
      warningText: null,
    }
  }

  // 3. Truly verified dataset
  if (raw === 'verified' || (raw === 'validated' && dataset.integrityPassed === true)) {
    return {
      status: 'verified',
      integrityBadge: 'Verified',
      canAnalyze: hasGraph,
      isPending: false,
      isFailed: false,
      isVerified: true,
      warningText: null,
    }
  }

  // 4. Registered / other
  return {
    status: 'registered',
    integrityBadge: hasGraph ? 'Technically Valid' : 'Insufficient Data',
    canAnalyze: hasGraph,
    isPending: false,
    isFailed: false,
    isVerified: false,
    warningText: null,
  }
}
