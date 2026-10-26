export const record=(v:unknown):Record<string,unknown>=>v&&typeof v==='object'&&!Array.isArray(v)?v as Record<string,unknown>:{}
export function reachability(value:Record<string,unknown>) {
  if(value.status==='inconclusive')return 'Chưa kết luận · tìm kiếm bị giới hạn'
  if(value.reachable===true)return 'Có đường đến mục tiêu'
  if(value.reachable===false)return 'Không còn đường trong phạm vi xét'
  return 'Chưa có bằng chứng tìm kiếm'
}
