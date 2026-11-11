/** Q-policy / reward identity of an uploaded-dataset (Demo) V4 job.
 *  goal-a-v4-demo-q-policy-t2-staged-v1 (new jobs since rl_goal_a_v4_t2_engineering_release_v1): T2 Staged — one Q-table for
 *    200,000 episodes, 0.5 / sqrt(n) for episodes 1-50,000 then 0.1 / sqrt(n); C5 Frozen reward; development-frozen with no
 *    fresh confirmatory holdout; released by a post-hoc engineering decision with a published limitation.
 *  goal-a-v4-demo-q-policy-k1-v1 (K1 jobs): K1 training policy — the C5 hyper-parameters with the visit-schedule coefficient
 *    0.1, so the step at the n-th update of a (state, action) pair is 0.1 / sqrt(n); 50,000 episodes; development-frozen
 *    with no fresh confirmatory holdout. The reward is C5 Frozen.
 *  goal-a-v4-demo-q-policy-c5-v1 and jobs without a Q-policy contract (historical): C5 legacy, 0.5 / sqrt(n), C5 Frozen reward.
 *  The API sends this view as task.qTraining; the fallbacks below only read a stored result and never invent a K1 job. */
export const C5_POLICY_CONTRACT = 'goal-a-v4-demo-q-policy-c5-v1'
export const K1_POLICY_CONTRACT = 'goal-a-v4-demo-q-policy-k1-v1'
export const T2_POLICY_CONTRACT = 'goal-a-v4-demo-q-policy-t2-staged-v1'
export const T2_SCHEDULE = 'staged-c5-50k-k1-150k-v1'
export const K1_ROLE = 'Learned long-term policy — K1 training policy, C5 Frozen reward'
export const T2_ROLE = 'Learned long-term policy — T2 Staged training policy, C5 Frozen reward'
export const C5_ROLE = 'Learned long-term policy — C5 frozen'

export type QTrainingView = {
  policyContract?: string | null; policyLabel?: string; rewardContract?: string; rewardLabel?: string
  alphaCoefficient?: number; alphaSchedule?: string; effectiveAlphaFormula?: string; learningRate?: string; episodes?: number
  validationStatus?: string; validation?: string; frozenCandidate?: string; sourcePlan?: string; sourcePlanSha256?: string
  provenance?: string; hyperParameters?: Record<string, unknown>
  algorithm?: string; phaseBoundary?: number; phase1Episodes?: number; phase1Alpha?: string; phase2Episodes?: number; phase2Alpha?: string
  totalEpisodes?: number; releaseDecision?: string; releaseNote?: string; knownLimitation?: string; decisionRecord?: string
}

const C5_LEGACY: QTrainingView = {
  policyContract: C5_POLICY_CONTRACT, policyLabel: 'C5 legacy · 0.5/sqrt(n)', rewardContract: 'C5 Frozen', rewardLabel: 'C5 Frozen',
  alphaCoefficient: 0.5, alphaSchedule: 'visit', effectiveAlphaFormula: '0.5 / sqrt(visit_count)', learningRate: '0.5 / sqrt(visit count)',
  validationStatus: 'C5_FROZEN_CONFIGURATION', validation: 'C5 frozen configuration (the configuration of the 615 registered research runs)',
  provenance: 'derived: historical job without a stored training contract',
}

type ResultLike = { q_training?: QTrainingView | null; q_policy_contract?: string | null; episodes?: number }

export function qTrainingOf(task?: { qTraining?: QTrainingView | null } | null, result?: ResultLike | null): QTrainingView {
  if (task?.qTraining) return task.qTraining
  if (result?.q_training?.policyContract) return { ...result.q_training, provenance: 'stored' }
  const contract = result?.q_policy_contract
  if (!contract || contract === C5_POLICY_CONTRACT) return { ...C5_LEGACY, ...(result?.episodes !== undefined ? { episodes: result.episodes } : {}) }
  return { policyContract: contract, policyLabel: contract, rewardContract: 'C5 Frozen', rewardLabel: 'C5 Frozen', provenance: 'unknown training contract' }
}

export const isK1 = (view: QTrainingView) => view.policyContract === K1_POLICY_CONTRACT
export const isT2 = (view: QTrainingView) => view.alphaSchedule === T2_SCHEDULE && view.phaseBoundary !== undefined
export const qRole = (policyContract?: string | null) =>
  policyContract === K1_POLICY_CONTRACT ? K1_ROLE : policyContract === T2_POLICY_CONTRACT ? T2_ROLE : C5_ROLE
