import type {RecommendationLevel} from './unified-analysis'

export const LEVELS:RecommendationLevel[] = ['very_high','high','medium','unknown','not_recommended']
export const LEVEL_LABEL:Record<RecommendationLevel,string> = {very_high:'Rất triển vọng',high:'Triển vọng',medium:'Trung bình',
  unknown:'Chưa rõ',not_recommended:'Không khuyến nghị'}
// Reason codes from the backend, in words. They describe structure and a bounded search; none of them is a verdict.
const REASON:Record<string,string> = {
  path_signal:'sàng lọc sơ bộ thấy đường',branching_signal:'có tín hiệu rẽ nhánh',target_has_identity_scope:'target có phạm vi định danh',
  target_without_identity_scope:'target chưa có phạm vi định danh',prescreen_inconclusive:'sàng lọc chưa kết luận',
  structural_signal:'có tín hiệu cấu trúc',weak_signal:'tín hiệu yếu',prescreen_not_run:'chưa sàng lọc bằng tìm kiếm',
  prescreen_complete_no_path:'sàng lọc hoàn tất nhưng không thấy đường (chưa phải kết luận exact)'}
export const reasonText = (code:string) => REASON[code] ?? code
