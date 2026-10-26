/** Kết quả cũ: lịch sử của luồng R1/R3/exploratory trước khi hợp nhất. Giữ lại để tra cứu/tương thích. */
import {Link} from 'react-router-dom'
import AnalysisHistoryPanel from '@/components/AnalysisHistoryPanel'

export default function LegacyAnalysisHistoryPage(){
  return <div className="workspace space-y-6">
    <header className="page-heading"><div><p className="eyebrow">LƯỢT PHÂN TÍCH ĐÃ LƯU (CŨ)</p><h1 className="text-2xl font-bold mt-2">Lịch sử phân tích cũ</h1><p className="text-sm text-neutral mt-2">Luồng chính hiện tại là <Link to="/history" className="text-accent">/history</Link> (RL_ADPATH_V2_2_UNIFIED).</p></div></header>
    <AnalysisHistoryPanel/>
  </div>
}
