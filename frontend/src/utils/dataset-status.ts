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
      integrityBadge: 'Không đủ dữ liệu',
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
      integrityBadge: 'Không đủ dữ liệu',
      canAnalyze: false,
      isPending: false,
      isFailed: true,
      isVerified: false,
      warningText: 'Dataset không vượt qua kiểm tra toàn vẹn hoặc cấu trúc; đã bị chặn phân tích.',
    }
  }

  // Pre-verified research datasets (ADSynth 1k official datasets)
  if ((dataset.id === 'UP_9ae74dfe117f4ef2' || dataset.id === 'UP_43e41dd21ecb4860') && hasGraph) {
    return {
      status: 'verified',
      integrityBadge: 'Đã xác minh',
      canAnalyze: true,
      isPending: false,
      isFailed: false,
      isVerified: true,
      warningText: null,
    }
  }

  // 2. Technically valid dataset that can continue to analysis.
  if (raw === 'validated_pending_review' || raw === 'pending_review' || raw.includes('pending')) {
    return {
      status: 'pending',
      integrityBadge: 'Đủ điều kiện kỹ thuật',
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
      integrityBadge: 'Đã xác minh',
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
    integrityBadge: hasGraph ? 'Đủ điều kiện kỹ thuật' : 'Không đủ dữ liệu',
    canAnalyze: hasGraph,
    isPending: false,
    isFailed: false,
    isVerified: false,
    warningText: null,
  }
}
