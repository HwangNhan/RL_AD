import {useState,type ReactNode} from 'react'

/** Charts for the RL development page. Every value comes from GET /api/rl-development/current; a metric the
 *  artifacts do not carry is left out of the chart and shown as "Chưa có dữ liệu" in its table view.
 *
 *  Palette: reference categorical slots 1-6, validated with the dataviz validator against this app's own
 *  surfaces (light #ffffff, dark #132334) - all checks pass in both modes. Light mode reports a sub-3:1 contrast
 *  warning for aqua/yellow/magenta, so every chart ships a table view (the relief rule). */

const SERIES_LABEL: Record<string,string> = {
  t1_admin_vs_acl:'t1 · admin vs ACL', t2_two_step_prefix:'t2 · tiền tố hai bước',
  t3_admin_vs_acl_variant:'t3 · biến thể admin/ACL', t4_three_routes:'t4 · ba tuyến song song',
  t5_late_branch:'t5 · rẽ nhánh muộn', t6_nested_switch:'t6 · chuyển lồng nhau',
}
const label = (cluster:string) => SERIES_LABEL[cluster] ?? cluster
const short = (cluster:string) => cluster.split('_')[0]
export const NO_DATA = 'Chưa có dữ liệu'
const isNum = (x:unknown):x is number => typeof x === 'number' && Number.isFinite(x)
const ratio = (x:unknown) => isNum(x) ? x.toLocaleString('vi-VN',{minimumFractionDigits:4,maximumFractionDigits:4}) : NO_DATA
const whole = (x:unknown) => isNum(x) ? x.toLocaleString('vi-VN') : NO_DATA

/** Chart frame: title, optional legend, the plot, and a table view toggle (identity never color-alone). */
function Figure({title,subtitle,legend,children,table,testid}:{title:string;subtitle:string;legend?:ReactNode;
  children:ReactNode;table:ReactNode;testid:string}) {
  const [showTable,setShowTable] = useState(false)
  return <figure className="viz-root" data-testid={testid}>
    <figcaption>
      <strong>{title}</strong>
      <button type="button" className="viz-table-toggle" aria-expanded={showTable}
        onClick={() => setShowTable(value => !value)}>{showTable ? 'Xem biểu đồ' : 'Xem dạng bảng'}</button>
      <small>{subtitle}</small>
    </figcaption>
    {legend}
    {showTable ? <div className="overflow-x-auto max-w-full">{table}</div> : children}
  </figure>
}

function Legend({items}:{items:{key:string;name:string;slot:number}[]}) {
  return <ul className="viz-legend">{items.map(item => <li key={item.key}>
    <span className="viz-key" data-slot={item.slot} aria-hidden="true"/>{item.name}</li>)}</ul>
}

/** 1. Learning curve: exact Q/DP against the training-episode budget, per benchmark cluster. */
export function LearningCurveChart({clusters}:{clusters:{cluster:string|null;learning_curve_q_over_dp_mean:Record<string,number>|null}[]}) {
  const [hover,setHover] = useState<number|null>(null)
  const series = clusters
    .filter(row => row.cluster && row.learning_curve_q_over_dp_mean && Object.keys(row.learning_curve_q_over_dp_mean).length)
    .map((row,index) => ({key:row.cluster as string, slot:(index % 6) + 1,
      points:Object.entries(row.learning_curve_q_over_dp_mean as Record<string,number>)
        .map(([episode,value]) => ({x:Number(episode), y:value}))
        .filter(p => isNum(p.x) && isNum(p.y)).sort((a,b) => a.x - b.x)}))
  const episodes = [...new Set(series.flatMap(s => s.points.map(p => p.x)))].sort((a,b) => a - b)
  if (!series.length || !episodes.length) return <p className="text-sm">{NO_DATA}</p>
  const W = 720, H = 300, pad = {t:16,r:20,b:40,l:52}
  const lows = series.flatMap(s => s.points.map(p => p.y))
  const yMin = Math.min(0.8, Math.floor(Math.min(...lows) * 20) / 20), yMax = 1
  const px = (x:number) => pad.l + (x - episodes[0]) / (episodes[episodes.length-1] - episodes[0] || 1) * (W - pad.l - pad.r)
  const py = (y:number) => pad.t + (yMax - y) / (yMax - yMin) * (H - pad.t - pad.b)
  const ticks = [yMin,(yMin+yMax)/2,yMax]
  return <Figure testid="chart-learning-curve"
    title="Q/DP theo số episode huấn luyện"
    subtitle="Nguồn: V2.3 capacity audit (chỉ đọc). Exact DP là cận trên, nên Q/DP ≤ 1."
    legend={<Legend items={series.map(s => ({key:s.key, name:label(s.key), slot:s.slot}))}/>}
    table={<table aria-label="Q/DP theo số episode"><thead><tr><th>Cluster</th>
      {episodes.map(e => <th key={e}>{whole(e)}</th>)}</tr></thead>
      <tbody>{series.map(s => <tr key={s.key}><td>{label(s.key)}</td>
        {episodes.map(e => <td key={e}>{ratio(s.points.find(p => p.x === e)?.y)}</td>)}</tr>)}</tbody></table>}>
    <div className="viz-plot">
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Biểu đồ đường: Q/DP theo số episode">
        {ticks.map(t => <g key={t}>
          <line className="viz-grid" x1={pad.l} x2={W-pad.r} y1={py(t)} y2={py(t)}/>
          <text className="viz-tick" x={pad.l-8} y={py(t)} dy="0.32em" textAnchor="end">{ratio(t)}</text></g>)}
        {episodes.map(e => <text key={e} className="viz-tick" x={px(e)} y={H-pad.b+18} textAnchor="middle">{whole(e)}</text>)}
        <text className="viz-axis-title" x={(pad.l+W-pad.r)/2} y={H-6} textAnchor="middle">Episode mỗi seed</text>
        {series.map(s => <polyline key={s.key} className="viz-line" data-slot={s.slot} fill="none"
          points={s.points.map(p => `${px(p.x)},${py(p.y)}`).join(' ')}/>)}
        {series.map(s => s.points.map(p => <circle key={`${s.key}-${p.x}`} className="viz-dot" data-slot={s.slot}
          cx={px(p.x)} cy={py(p.y)} r={hover === p.x ? 5 : 4}/>))}
        {episodes.map((e,index) => {
          const left = index === 0 ? pad.l : (px(episodes[index-1]) + px(e)) / 2
          const right = index === episodes.length-1 ? W-pad.r : (px(e) + px(episodes[index+1])) / 2
          return <rect key={`hit-${e}`} x={left} y={pad.t} width={Math.max(1,right-left)} height={H-pad.t-pad.b}
            fill="transparent" onMouseEnter={() => setHover(e)} onMouseLeave={() => setHover(null)}/>})}
        {hover !== null && <line className="viz-crosshair" x1={px(hover)} x2={px(hover)} y1={pad.t} y2={H-pad.b}/>}
      </svg>
      {hover !== null && <div className="viz-tooltip" role="status">
        <strong>{whole(hover)} episode</strong>
        <ul>{series.map(s => <li key={s.key}><span className="viz-key" data-slot={s.slot} aria-hidden="true"/>
          {label(s.key)}: {ratio(s.points.find(p => p.x === hover)?.y)}</li>)}</ul></div>}
    </div>
  </Figure>
}

/** 2. Final per-cluster Q/DP with the policy-gate outcome (icon + label, never colour alone). */
export function ClusterQOverDpChart({policyValue}:{policyValue:Record<string,{mean_q_over_dp?:number|null;gate_pass?:boolean|null;source?:string}>}) {
  const [hover,setHover] = useState<string|null>(null)
  const rows = Object.entries(policyValue ?? {}).filter(([,v]) => isNum(v?.mean_q_over_dp))
  if (!rows.length) return <p className="text-sm">{NO_DATA}</p>
  const W = 720, H = 280, pad = {t:16,r:20,b:56,l:52}
  const band = (W - pad.l - pad.r) / rows.length
  const yMin = 0, yMax = 1
  const py = (y:number) => pad.t + (yMax - y) / (yMax - yMin) * (H - pad.t - pad.b)
  return <Figure testid="chart-cluster-qdp"
    title="Q/DP trung bình theo cluster (kết luận V2.2)"
    subtitle="Đường đứt ở 1,0 là exact DP — cận trên, không phải đối thủ. Gate chính sách ghi riêng dưới mỗi cột."
    table={<table aria-label="Q/DP và gate theo cluster"><thead><tr><th>Cluster</th><th>Q/DP TB</th><th>Gate chính sách</th><th>Nguồn</th></tr></thead>
      <tbody>{rows.map(([name,v]) => <tr key={name}><td>{label(name)}</td><td>{ratio(v.mean_q_over_dp)}</td>
        <td>{v.gate_pass === true ? 'Đạt' : v.gate_pass === false ? 'Không đạt' : NO_DATA}</td>
        <td>{v.source ?? NO_DATA}</td></tr>)}</tbody></table>}>
    <div className="viz-plot">
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Biểu đồ cột: Q/DP trung bình theo cluster">
        {[0,0.5,1].map(t => <g key={t}>
          <line className="viz-grid" x1={pad.l} x2={W-pad.r} y1={py(t)} y2={py(t)}/>
          <text className="viz-tick" x={pad.l-8} y={py(t)} dy="0.32em" textAnchor="end">{t.toLocaleString('vi-VN')}</text></g>)}
        <line className="viz-reference" x1={pad.l} x2={W-pad.r} y1={py(1)} y2={py(1)}/>
        <text className="viz-tick" x={W-pad.r} y={py(1)-6} textAnchor="end">DP oracle = 1,0</text>
        {rows.map(([name,v],index) => {
          const value = v.mean_q_over_dp as number
          const width = Math.min(24, band - 10)
          const x = pad.l + index * band + (band - width) / 2
          return <g key={name} onMouseEnter={() => setHover(name)} onMouseLeave={() => setHover(null)}>
            <rect x={pad.l + index * band + 1} y={pad.t} width={band - 2} height={H-pad.t-pad.b} fill="transparent"/>
            <rect className="viz-bar" data-slot={1} x={x} y={py(value)} width={width} height={py(yMin)-py(value)} rx="4"/>
            <rect className="viz-bar" data-slot={1} x={x} y={py(value)+8} width={width} height={Math.max(0,py(yMin)-py(value)-8)}/>
            <text className="viz-value" x={x+width/2} y={py(value)-8} textAnchor="middle">{ratio(value)}</text>
            <text className="viz-tick" x={pad.l + index*band + band/2} y={H-pad.b+18} textAnchor="middle">{short(name)}</text>
            <text className="viz-tick" x={pad.l + index*band + band/2} y={H-pad.b+34} textAnchor="middle">
              {v.gate_pass === true ? '✓ đạt' : v.gate_pass === false ? '✕ không đạt' : '— ' + NO_DATA}</text>
          </g>})}
      </svg>
      {hover && <div className="viz-tooltip" role="status"><strong>{label(hover)}</strong>
        <ul><li>Q/DP trung bình: {ratio(policyValue[hover]?.mean_q_over_dp)}</li>
          <li>Gate chính sách: {policyValue[hover]?.gate_pass === true ? 'Đạt'
            : policyValue[hover]?.gate_pass === false ? 'Không đạt' : NO_DATA}</li>
          <li>Nguồn: {policyValue[hover]?.source ?? NO_DATA}</li></ul></div>}
    </div>
  </Figure>
}

/** 3. The four tuning candidates on the first locked selection criterion. */
export function TuningCandidatesChart({candidates}:{candidates:{candidate?:string;episodes?:number|null;exploration?:string;
  selection_scores?:number[]|null;selected?:boolean}[]}) {
  const [hover,setHover] = useState<string|null>(null)
  const rows = (candidates ?? []).filter(c => isNum(c.selection_scores?.[0]))
  if (!rows.length) return <p className="text-sm">{NO_DATA}</p>
  const W = 720, H = 260, pad = {t:16,r:20,b:56,l:52}
  const band = (W - pad.l - pad.r) / rows.length
  const py = (y:number) => pad.t + (1 - y) / (1 - 0.9) * (H - pad.t - pad.b)
  const clamp = (y:number) => Math.max(pad.t, Math.min(H-pad.b, py(y)))
  return <Figure testid="chart-tuning-candidates"
    title="Bốn ứng viên tuning trên tiêu chí chọn thứ nhất"
    subtitle="Tiêu chí: Q/DP trung bình nhỏ nhất giữa các cluster. Trục bắt đầu ở 0,90 để thấy chênh lệch; cột đặc là ứng viên được chọn."
    table={<table aria-label="Ứng viên tuning"><thead><tr><th>Ứng viên</th><th>Q/DP cluster thấp nhất</th><th>Episodes</th><th>Khám phá</th><th>Được chọn</th></tr></thead>
      <tbody>{rows.map(c => <tr key={c.candidate}><td>{c.candidate}</td><td>{ratio(c.selection_scores?.[0])}</td>
        <td>{whole(c.episodes)}</td><td>{c.exploration ?? NO_DATA}</td><td>{c.selected ? 'Có' : 'Không'}</td></tr>)}</tbody></table>}>
    <div className="viz-plot">
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Biểu đồ cột: điểm tiêu chí thứ nhất của từng ứng viên">
        {[0.9,0.95,1].map(t => <g key={t}>
          <line className="viz-grid" x1={pad.l} x2={W-pad.r} y1={clamp(t)} y2={clamp(t)}/>
          <text className="viz-tick" x={pad.l-8} y={clamp(t)} dy="0.32em" textAnchor="end">{t.toLocaleString('vi-VN',{minimumFractionDigits:2})}</text></g>)}
        {rows.map((c,index) => {
          const value = c.selection_scores?.[0] as number
          const width = Math.min(24, band - 10)
          const x = pad.l + index * band + (band - width) / 2
          const top = clamp(value)
          return <g key={c.candidate} onMouseEnter={() => setHover(c.candidate ?? null)} onMouseLeave={() => setHover(null)}>
            <rect x={pad.l + index*band + 1} y={pad.t} width={band-2} height={H-pad.t-pad.b} fill="transparent"/>
            <rect className={c.selected ? 'viz-bar' : 'viz-bar viz-bar-muted'} data-slot={1} x={x} y={top}
              width={width} height={Math.max(0,(H-pad.b)-top)} rx="4"/>
            <rect className={c.selected ? 'viz-bar' : 'viz-bar viz-bar-muted'} data-slot={1} x={x} y={top+8}
              width={width} height={Math.max(0,(H-pad.b)-top-8)}/>
            <text className="viz-value" x={x+width/2} y={top-8} textAnchor="middle">{ratio(value)}</text>
            <text className="viz-tick" x={pad.l+index*band+band/2} y={H-pad.b+18} textAnchor="middle">
              {c.candidate}{c.selected ? ' ✓' : ''}</text>
            <text className="viz-tick" x={pad.l+index*band+band/2} y={H-pad.b+34} textAnchor="middle">{whole(c.episodes)} ep</text>
          </g>})}
      </svg>
      {hover && <div className="viz-tooltip" role="status">
        <strong>Ứng viên {hover}</strong>
        <ul>{(() => { const c = rows.find(row => row.candidate === hover)
          return [<li key="s">Q/DP cluster thấp nhất: {ratio(c?.selection_scores?.[0])}</li>,
            <li key="e">Episodes: {whole(c?.episodes)}</li>,
            <li key="x">Khám phá: {c?.exploration ?? NO_DATA}</li>,
            <li key="p">{c?.selected ? 'Được chọn làm cấu hình cuối' : 'Không được chọn'}</li>] })()}</ul></div>}
    </div>
  </Figure>
}
