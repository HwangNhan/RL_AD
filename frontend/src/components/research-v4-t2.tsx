import {fmt} from '@/services/rl-final-v4'
import type {T2View} from '@/services/v4-t2-research'

/** C5 vs T2 on the registered tasks: every number comes from the integrity-checked T2 view (no client-side values). */
export function C5T2Section({t}:{t:T2View}){
  const o=t.overall
  const fb=Object.values(t.fallback.researchT2)
  const fbMax=fb.length?Math.max(...fb.map(x=>x.max)):null
  return <section className="detail-card space-y-3" data-testid="c5-t2">
    <h2 className="text-lg font-semibold">C5 and T2 on the {o.tasks} registered tasks</h2>
    <div className="overflow-x-auto"><table className="text-sm w-full" aria-label="C5 and T2 comparison"><thead><tr><th className="text-left">Metric</th><th className="text-right">C5</th><th className="text-right">T2</th><th className="text-left">Meaning</th></tr></thead>
      <tbody>
        <tr><td>Episodes</td><td className="text-right">{t.training.c5.registeredEpisodes?.toLocaleString('en-US')}</td><td className="text-right">{t.training.t2.episodes.toLocaleString('en-US')}</td><td>training budget per run</td></tr>
        <tr><td>Learning schedule</td><td className="text-right">{t.training.c5.learningRate}</td><td className="text-right">{t.training.t2.phase1Alpha} → {t.training.t2.phase2Alpha} (switch after {t.training.t2.phaseBoundary?.toLocaleString('en-US')})</td><td>alpha formula, n = visit count</td></tr>
        <tr><td>Mean expected return</td><td className="text-right">{fmt(o.c5Mean)}</td><td className="text-right">{fmt(o.t2Mean)}</td><td>DP optimum {fmt(o.dpMean)}</td></tr>
        <tr data-testid="row-dp-gap"><td>Mean DP gap (DP − policy)</td><td className="text-right">{fmt(o.dpMinusC5)}</td><td className="text-right">{fmt(o.dpMinusT2)}</td><td>lower is better</td></tr>
        <tr data-testid="row-equal-dp"><td>Tasks equal to DP</td><td className="text-right">{o.c5EqualsDp}/{o.tasks}</td><td className="text-right">{o.t2EqualsDp}/{o.tasks}</td><td>task mean within {o.equalTolerance} of DP</td></tr>
        <tr data-testid="row-wdl"><td>T2 vs C5 (task level)</td><td className="text-right">—</td><td className="text-right">{o.t2VsC5.win} win / {o.t2VsC5.draw} draw / {o.t2VsC5.loss} loss</td><td>per task, mean over 15 runs</td></tr>
        <tr data-testid="row-seed-sd"><td>Mean seed SD</td><td className="text-right">{fmt(t.seedSd.c5Mean,6)}</td><td className="text-right">{fmt(t.seedSd.t2Mean,6)}</td><td>stability across the 5 seeds ({t.seedSd.cells} task × manifest cells)</td></tr>
        <tr data-testid="row-fallback"><td>Unseen-state fallback</td><td className="text-right" title={t.fallback.researchC5Note}>Unavailable</td><td className="text-right">median 0 · max {fbMax===null?'Unavailable':`${(fbMax*100).toFixed(1)}%`}</td><td>decision-state rate, not a failure rate</td></tr>
      </tbody></table></div>
    <p className="text-xs text-neutral">C5 fallback is unavailable for the registered runs: {t.fallback.researchC5Note.replace('Unavailable: ','')} Gate at 50,000 episodes: T2 Q digest equal to C5 in {t.gate.qDigestEqualAt50k}/{t.gate.expected} runs; no run has T2 above DP ({t.gate.t2AboveDp}).</p>
  </section>
}
