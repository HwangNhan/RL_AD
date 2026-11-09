import type {RecommendationLevel} from './unified-analysis'

export const LEVELS:RecommendationLevel[] = ['very_high','high','medium','unknown','not_recommended']
export const LEVEL_LABEL:Record<RecommendationLevel,string> = {very_high:'Very High',high:'High',medium:'Medium',
  unknown:'Unknown',not_recommended:'Not Recommended'}
// Reason codes from the backend, in words. They describe structure and a bounded search; none of them is a verdict.
const REASON:Record<string,string> = {
  path_signal:'path signal',branching_signal:'branching signal',target_has_identity_scope:'target has identity scope',
  target_without_identity_scope:'target lacks identity scope',prescreen_inconclusive:'prescreen inconclusive',
  structural_signal:'structural signal',weak_signal:'weak signal',prescreen_not_run:'search prescreen not run',
  prescreen_complete_no_path:'prescreen complete but no path found (not an exact conclusion)'}
export const reasonText = (code:string) => REASON[code] ?? code
