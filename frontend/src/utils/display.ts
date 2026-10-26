import type {Algorithm, Dataset} from '@/types'

export const algorithmName=(algorithm:Algorithm)=>({qlearning:'Q-learning · chính sách đã học',bfs:'BFS · ít hành động nhất',dijkstra:'Dijkstra · chi phí có trọng số'})[algorithm]
export const nodeTypeName=(type:string)=>({User:'Người dùng',Group:'Nhóm',Computer:'Máy tính',Domain:'Miền',OU:'Đơn vị tổ chức',Container:'Vùng chứa',GPO:'Chính sách nhóm',Virtual:'Điểm khởi đầu mô phỏng'}[type]??type)
export const relationName=(value:string)=>({MemberOf:'Thành viên nhóm',AdminTo:'Quản trị máy đích',GenericAll:'Toàn quyền',GenericWrite:'Ghi thuộc tính',WriteDacl:'Sửa quyền truy cập',WriteOwner:'Đổi chủ sở hữu',AddMember:'Thêm thành viên',ForceChangePassword:'Đặt lại mật khẩu',CanRDP:'Đăng nhập từ xa',CanPSRemote:'PowerShell từ xa',ExecuteDCOM:'Thực thi qua DCOM',Contains:'Chứa đối tượng',GPLink:'Liên kết chính sách nhóm',HasSession:'Có phiên đăng nhập'}[value]??value)
export const datasetName=(dataset:Pick<Dataset,'id'|'name'>)=>dataset.name
export const actionName=(value:string)=>({SESSION_CREDENTIAL_ACCESS:'Tiếp cận phiên đăng nhập',ASREP_ROAST:'Lấy thông tin xác thực qua AS-REP',KERBEROAST:'Yêu cầu vé TGS dịch vụ',ADMIN_ACCESS:'Truy cập bằng quyền quản trị',CONTROL_OBJECT:'Kiểm soát đối tượng',DIRECTORY_REPLICATION_ACCESS:'Truy cập quyền sao chép thư mục',ADMIN_TO:'Quản trị máy đích',AdminTo:'Quản trị máy đích',GENERIC_ALL:'Toàn quyền trên đối tượng',GENERIC_WRITE:'Ghi thuộc tính đối tượng',WRITE_DACL:'Sửa quyền truy cập',WRITE_OWNER:'Đổi chủ sở hữu',ADD_MEMBER:'Thêm thành viên nhóm',FORCE_CHANGE_PASSWORD:'Đặt lại mật khẩu',CAN_RDP:'Đăng nhập từ xa',CAN_PS_REMOTE:'Truy cập PowerShell từ xa',EXECUTE_DCOM:'Thực thi qua DCOM'}[value]??value)
const terms:Record<string,string>={
  'N/A':'Chưa có',true:'Có',false:'Không',completed:'Hoàn tất',queued:'Đang chờ',running:'Đang chạy',failed:'Thất bại',error:'Lỗi',poll_error:'Lỗi cập nhật trạng thái',found:'Tìm thấy đường',unreachable:'Không thể tới đích',not_found:'Chưa tìm thấy',goal:'Đạt mục tiêu',max_steps:'Hết giới hạn bước',budget_exhausted:'Hết ngân sách',dead_end:'Hết hành động hợp lệ',action_exhaustion:'Hết hành động hợp lệ',evaluated_successful:'Đã đánh giá · đạt mục tiêu',evaluated_unsuccessful:'Đã đánh giá · chưa đạt',not_evaluated:'Chưa đánh giá',synthetic_fixture:'Dữ liệu mô phỏng có kiểm soát',provisional_lab_extract:'Bản trích xuất AD Lab tạm thời',placeholder_unreviewed:'Tham số chờ thẩm định',experimental:'Thử nghiệm',biased_collection:'Thu thập có thiên lệch',limited:'Hạn chế',valid:'Hợp lệ',passed:'Đạt',OBJECT_CONTROL:'Kiểm soát đối tượng',EFFECTIVE_PRIVILEGE:'Có quyền hiệu lực',node:'Đối tượng',edge:'Quan hệ',action:'Hành động',validated_pending_review:'Chờ review ngữ nghĩa',pending_review:'Chờ review ngữ nghĩa',
  'No matched baseline':'Chưa có mốc cơ sở tương ứng',
  'A3 completeness':'Khẳng định dữ liệu đầy đủ ở mức A3',
  'Collector account differs from baseline':'Tài khoản thu thập khác mốc cơ sở',
  'Direct global edge-count comparison against B0 is invalid':'Không thể so sánh trực tiếp tổng số quan hệ với B0',
  'Exploit success was not tested':'Chưa kiểm tra khai thác thực tế thành công',
  'No matched baseline was collected under identical host availability':'Chưa thu thập mốc cơ sở với cùng tình trạng sẵn sàng của các máy',
  'Old B0 cannot support an unrestricted global comparison with KAP':'B0 cũ không đủ để so sánh toàn bộ với KAP',
  'Pass-the-Hash is not verified':'Chưa xác minh Pass-the-Hash',
  'Pass-the-Hash was not verified':'Chưa xác minh Pass-the-Hash',
  'Session collection contains access-denied or incomplete results':'Thu thập phiên có kết quả bị từ chối truy cập hoặc chưa đầy đủ',
  'This dataset is not an A3 release':'Bộ dữ liệu này chưa phải bản A3',
  'Ubuntu is not a Windows SharpHound collection target':'Ubuntu không phải máy Windows để thu thập bằng SharpHound',
  'WIN01/WIN02 availability differs from baseline':'Trạng thái sẵn sàng của WIN01/WIN02 khác mốc cơ sở',
  'WIN02 was unavailable, therefore local administrator data may be incomplete':'WIN02 không sẵn sàng nên dữ liệu quyền quản trị cục bộ có thể chưa đầy đủ',
  'biased_collection: B0 versus V3 comparison is limited':'Thu thập có thiên lệch: so sánh B0 với V3 bị hạn chế',
  'complete B0 versus V3 action-count comparison':'So sánh đầy đủ số hành động giữa B0 và V3',
  'confirmed compromise of Domain Admin':'Khẳng định đã chiếm quyền Domain Admin',
  'exploit success':'Khai thác thành công thực tế',
  'production enterprise representativeness':'Đại diện cho hệ thống doanh nghiệp thực tế',
  'unrestricted global comparison with the old B0':'So sánh toàn bộ không hạn chế với B0 cũ',
  'verified Pass-the-Hash':'Pass-the-Hash đã được xác minh',
  'verified exploit success':'Khai thác thực tế thành công đã được xác minh',
  membership:'Quan hệ thành viên',complete_modeled_comparison:'So sánh mô hình đã hoàn tất',
}
export function display(value:unknown):string {
  if(value===null||value===undefined)return 'Chưa có'
  if(typeof value==='number')return Number.isFinite(value)?truncate4(value):'Chưa có'
  if(typeof value==='object')return JSON.stringify(value)
  if(typeof value==='string'&&value.endsWith(' was unavailable during collection'))return value.slice(0,-' was unavailable during collection'.length)+' không sẵn sàng lúc thu thập'
  return terms[String(value)]??String(value)
}
export const percent=(value:unknown)=>typeof value==='number'&&Number.isFinite(value)?truncate4(100*value)+'%':'Chưa có'

/** Presentation only. Decimal text expansion avoids binary multiply/round errors. */
export function truncate4(value: number | string): string {
  const text = String(value)
  const match = /^([+-]?)(\d+)(?:\.(\d*))?(?:e([+-]?\d+))?$/i.exec(text)
  if (!match || !Number.isFinite(Number(text))) throw new Error('Display value must be finite')
  const [, sign, integer, fraction = '', exponent = '0'] = match
  const digits = integer + fraction
  const point = integer.length + Number(exponent)
  const whole = (point <= 0 ? '0' : digits.slice(0, point).padEnd(point, '0')).replace(/^0+(?=\d)/, '')
  const tail = (point < 0 ? '0'.repeat(-point) + digits : digits.slice(point)).padEnd(4, '0').slice(0, 4)
  const negative = sign === '-' && /[1-9]/.test(whole + tail)
  return `${negative ? '-' : ''}${whole}.${tail}`
}
