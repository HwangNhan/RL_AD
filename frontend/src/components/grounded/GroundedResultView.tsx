import {Download} from 'lucide-react'
import ChokeSemanticsPanels from '@/components/choke/ChokeSemanticsPanels'
import {
  exportUrl,METHOD_COLORS,METHOD_KEYS,METHOD_LABELS,METHOD_SHORT,TASK_OUTCOME_TEXT,bytes,metricValue,seconds,vn,
  type GroundedResult,type MethodKey,type RouteStep,
} from '@/services/grounded-v2'

function Swatch({method}:{method:MethodKey}) {
  return <span aria-hidden="true" style={{display:'inline-block',width:10,height:10,borderRadius:3,background:METHOD_COLORS[method],marginRight:6}}/>
}

function MethodCard({result,method}:{result:GroundedResult;method:MethodKey}) {
  const m = result.methods[method]
  return <article data-testid={`method-card-${method}`} style={{borderTop:`3px solid ${METHOD_COLORS[method]}`}}>
    <small><Swatch method={method}/>{METHOD_SHORT[method]}</small>
    <strong>{METHOD_LABELS[method]}</strong>
    <p className="text-xs text-neutral mt-2">{m.description}</p>
    <dl className="text-xs mt-3 grid gap-1">
      <div className="flex justify-between"><dt>Expected return</dt><dd>{vn(m.expected_return,2)}</dd></div>
      <div className="flex justify-between"><dt>P(goal)</dt><dd>{vn(m.p_goal)}</dd></div>
      <div className="flex justify-between"><dt>P(detected)</dt><dd>{vn(m.p_detected)}</dd></div>
      <div className="flex justify-between"><dt>Số action kỳ vọng</dt><dd>{vn(m.expected_actions,2)}</dd></div>
      {method === 'q_learning' && <div className="flex justify-between"><dt>Train / cache</dt>
        <dd data-testid="q-cache">{m.cache?.status === 'hit' ? `cache hit · không train lại (lần train gốc ${seconds(m.training_seconds)})`
          : m.cache?.status === 'corrupt_retrained' ? `cache hỏng (${m.cache.corrupt_reason}) → train lại ${seconds(m.training_seconds)}`
          : `cache miss → đã train ${seconds(m.training_seconds)}`}</dd></div>}
    </dl>
    <p className="text-[11px] text-neutral mt-2">Đọc: {m.reads.join(', ')}</p>
    <p className="text-[11px] text-neutral mt-1" data-testid={`variant-${method}`}>Biến thể: {m.variant}</p>
  </article>
}

function Route({steps,method,reaches}:{steps:RouteStep[];method:MethodKey;reaches:boolean}) {
  if (!steps.length) return <p className="text-sm text-neutral">Không có bước nào.</p>
  return <ol className="flex flex-wrap items-center gap-2 text-xs" aria-label={`Đường đi của ${METHOD_SHORT[method]}`}>
    <li className="px-2 py-1 rounded border border-border break-all max-w-full">{steps[0].sourceName}</li>
    {steps.map((s,i) => <li key={s.actionId+i} className="flex flex-wrap items-center gap-2 min-w-0 max-w-full">
      <span className="break-all" style={{color:'var(--muted)'}}>—{s.type}→</span>
      <span className="px-2 py-1 rounded border break-all" style={{borderColor:METHOD_COLORS[method]}}>{s.targetName}</span>
    </li>)}
    {!reaches && <li className="text-warning">(chưa tới goal trong horizon)</li>}
  </ol>
}

export default function GroundedResultView({result}:{result:GroundedResult}) {
  const meta = result.metadata
  const choke = result.choke_points
  const id = meta.analysisId
  return <div className="space-y-6" data-testid="grounded-result">
    <section className="detail-card">
      <p className="eyebrow">TASK</p>
      <h2 className="text-lg font-semibold mt-1">{meta.task.entryName} → {meta.task.targetName}</h2>
      <p className="text-xs text-neutral mt-2">Goal {meta.task.goal_mode} · d* = {meta.task.dStar} · horizon {meta.task.horizon} ·
        graph {meta.graph.nodes} node / {meta.graph.actions} action (slice {meta.graph.sliceActions}) · manifest seed {meta.manifest.seed} ·
        Q seed {meta.seed} ({meta.seedSource === 'derived' ? 'tất định từ dataset/config' : 'người dùng đặt'}) · C5 {meta.config.episodes.toLocaleString('vi-VN')} episode</p>
      <dl className="locked-fields mt-3 text-xs" data-testid="run-identity">
        <div><dt>Engine</dt><dd>{meta.engine ?? 'Chưa ghi trong kết quả cũ'}</dd></div>
        <div><dt>Schema</dt><dd>{result.contract_version}{meta.semanticsVersion ? ` · ${meta.semanticsVersion}` : ''}</dd></div>
        <div><dt>Config</dt><dd title={meta.config.sha256}>{meta.config.sha256.slice(0,16)}…</dd></div>
        <div><dt>Dataset</dt><dd title={meta.datasetSha256}>{meta.datasetId} · {meta.datasetSha256.slice(0,16)}…</dd></div>
        <div><dt>Manifest</dt><dd title={meta.manifest.sha256}>{meta.manifest.seed} · {meta.manifest.sha256.slice(0,16)}…</dd></div>
        <div><dt>Seed</dt><dd>{meta.seed}</dd></div>
        <div><dt>Thời điểm chạy</dt><dd>{meta.finishedAt ?? 'Chưa ghi trong kết quả cũ'}</dd></div>
      </dl>
      {meta.goalMeaning && <p className="text-xs mt-2" data-testid="goal-meaning"><strong>Goal {meta.task.goal_mode}:</strong> {meta.goalMeaning}{meta.finalStateMeaning ? ` Trên đường witness: ${meta.finalStateMeaning.controls_target_object ? 'điều khiển đối tượng đích' : 'chưa điều khiển đối tượng đích'}, ${meta.finalStateMeaning.controlled_member_of_target ? 'có principal đang điều khiển là thành viên' : 'chưa có principal đang điều khiển nào là thành viên'}${Array.isArray(meta.finalStateMeaning.domain_admin_accounts) ? (meta.finalStateMeaning.domain_admin_accounts.length ? `, tài khoản có quyền Domain Admin: ${meta.finalStateMeaning.domain_admin_accounts.join(', ')}` : ', chưa kiểm soát tài khoản có quyền Domain Admin') : ''}.` : ''}</p>}
      <p className="notice mt-3">Kết quả một task trên dataset của bạn: mô tả, không có khoảng tin cậy, không phải bằng chứng luận văn và không
        thuộc holdout. Kết luận thống kê xem trang “Kết quả RL cuối”.</p>
    </section>

    <ChokeSemanticsPanels input={{methods:choke.methods,semanticsVersion:choke.semantics_version,occupancyHorizon:choke.occupancy_horizon,requiredEdges:choke.required_edges,paddingNote:choke.paddingNote,status:choke.status,reason:choke.reason}}/>

    <section className="summary-cards" aria-label="Ba phương pháp">
      {METHOD_KEYS.map(k => <MethodCard key={k} result={result} method={k}/>)}
    </section>

    <section className="detail-card">
      <h2 className="font-semibold">Bảng chỉ số</h2>
      <div className="comparison-table-wrap mt-3"><table className="evidence-table" aria-label="Bảng chỉ số ba phương pháp">
        <thead><tr><th>Chỉ số</th>{METHOD_KEYS.map(k => <th key={k}><Swatch method={k}/>{METHOD_SHORT[k]}</th>)}<th>Q so với Dijkstra</th><th>Q so với Greedy</th></tr></thead>
        <tbody>{result.comparison.rows.map(r => <tr key={r.metric}>
          <th>{r.label} {r.direction === 'higher' ? '↑' : '↓'}</th>
          {METHOD_KEYS.map(k => <td key={k} className={r.best.includes(k) ? 'font-semibold' : undefined}>{metricValue(r.metric,r.values[k])}</td>)}
          {(['dijkstra','greedy'] as const).map(o => <td key={o}>{r.q_vs[o] ? TASK_OUTCOME_TEXT[r.q_vs[o]!.outcome] : '—'}</td>)}
        </tr>)}</tbody>
      </table></div>
      <p className="text-xs text-neutral mt-2">In đậm: tốt nhất trên task này. Dijkstra lưu đường: {bytes(result.methods.dijkstra.stored_path_bytes)}.</p>
    </section>

    <section className="detail-card">
      <h2 className="font-semibold">Đường đi khi mọi bước thành công</h2>
      <div className="space-y-4 mt-3">{METHOD_KEYS.map(k => <div key={k}>
        <p className="text-xs font-semibold mb-1"><Swatch method={k}/>{METHOD_LABELS[k]}</p>
        <Route steps={result.methods[k].route.steps} method={k} reaches={result.methods[k].route.reaches_goal}/>
      </div>)}</div>
    </section>

    <section className="detail-card grid gap-4 md:grid-cols-2">
      <div><h2 className="font-semibold">Điểm mạnh trên task này</h2>
        <ul className="text-sm list-disc ml-5 mt-2">{result.comparison.strengths.length ? result.comparison.strengths.map(s => <li key={s}>{s}</li>)
          : <li className="text-neutral">Không có chỉ số nào Q tốt hơn cả hai baseline trên task này.</li>}</ul></div>
      <div><h2 className="font-semibold">Hạn chế trên task này</h2>
        <ul className="text-sm list-disc ml-5 mt-2">{result.comparison.limitations.map(s => <li key={s}>{s}</li>)}</ul></div>
    </section>

    {id && <section className="inline-actions" aria-label="Xuất kết quả">
      {(['json','csv','md'] as const).map(f => <a key={f} className="secondary-button" href={exportUrl(id,f)} download>
        <Download size={13}/> Xuất {f.toUpperCase()}</a>)}
    </section>}
  </div>
}
