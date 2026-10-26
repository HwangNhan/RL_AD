export default function ResultStatus({loading,error,empty}:{loading?:boolean;error?:string;empty?:string}) {
  if(loading)return <div className="p-8 text-neutral" role="status">Đang tải kết quả đã xuất…</div>
  if(error)return <div className="p-8 text-warning" role="alert">{error}</div>
  if(empty)return <div className="p-8 text-neutral" role="status">{empty}</div>
  return null
}
