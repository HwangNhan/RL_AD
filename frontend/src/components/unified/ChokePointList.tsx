import {AlertTriangle,CheckCircle2,HelpCircle,ShieldAlert} from 'lucide-react'
import {chokeLabelText,dependencyKey,pct,type ChokePoint} from '@/services/unified-analysis'

/** Renders only what the backend's ground truth actually says. A 'Hard choke point' badge appears only when
 * ground_truth_status is complete and the backend itself returned a hard_* label — never inferred here from coverage. */
export default function ChokePointList({chokePoints,onFocus}:{chokePoints:ChokePoint[];onFocus?:(key:string)=>void}) {
  if (chokePoints.length === 0) return <p className="text-sm text-neutral">Không có nút thắt nào được xác minh cho tuyến đường này.</p>
  return <ul className="choke-point-list space-y-3" aria-label="Choke point">
    {chokePoints.map((candidate,index) => {
      const hard = candidate.ground_truth_status === 'complete' && (candidate.label === 'hard_internal_choke_point' || candidate.label === 'hard_terminal_transition')
      const inconclusive = candidate.ground_truth_status !== 'complete' || candidate.label === 'inconclusive'
      return <li key={index} className="detail-card" data-testid="choke-point-row">
        <div className="flex items-center gap-2 flex-wrap">
          {hard ? <ShieldAlert size={15} className="text-red-500"/> : inconclusive ? <HelpCircle size={15} className="text-amber-500"/> : <CheckCircle2 size={15}/>}
          <strong>{candidate.identity.source_name ?? candidate.identity.source} → {candidate.identity.target_name ?? candidate.identity.target}</strong>
          <span className="contract-badge neutral">{candidate.identity.relation}{candidate.identity.capability ? ` · ${candidate.identity.capability}` : ''}</span>
          <span className={`contract-badge ${hard?'controlled':inconclusive?'exploratory':'neutral'}`}>{chokeLabelText[candidate.label]}</span>
        </div>
        <dl className="locked-fields mt-2">
          <div><dt>Scope</dt><dd>{candidate.scope}</dd></div>
          <div><dt>Subtype</dt><dd>{candidate.identity.subtype}</dd></div>
          <div><dt>Coverage</dt><dd>{pct(candidate.coverage,1)}</dd></div>
          <div><dt>Counterfactual</dt><dd>{candidate.counterfactual?.status ?? 'không áp dụng'}</dd></div>
          <div><dt>Removal reachability</dt><dd>{candidate.removal_reachability ?? 'not_checked'}</dd></div>
          <div><dt>Ground truth</dt><dd>{candidate.ground_truth_status}</dd></div>
        </dl>
        {candidate.counterfactual?.paths_after_removal !== undefined && candidate.counterfactual?.paths_after_removal !== null &&
          <p className="text-xs text-neutral mt-1">Số đường còn lại sau khi loại dependency: {candidate.counterfactual.paths_after_removal}</p>}
        {inconclusive && <p className="text-xs text-amber-500 flex items-center gap-1 mt-1"><AlertTriangle size={12}/>Chưa đủ bằng chứng để khẳng định đây là hard choke point.</p>}
        {onFocus && <button type="button" className="secondary-button mt-2"
          onClick={() => onFocus(dependencyKey(candidate.identity))}>Xem trên đồ thị</button>}
      </li>
    })}
  </ul>
}
