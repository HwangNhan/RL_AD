import {useCallback,useEffect,useMemo,useRef,useState} from 'react'
import {useSearchParams} from 'react-router-dom'
import {ChevronLeft,ChevronRight,Download,LoaderCircle,Maximize2,ShieldAlert,ShieldCheck,X} from 'lucide-react'
import {Bars,CurveChart,type Series} from '@/components/training-evidence/Charts'
import {ConfirmedAdvantages} from '@/components/training-evidence/ConfirmedAdvantages'
import {
  EvidenceIntegrityError,INTEGRITY_TITLE,SERIES,decisionText,exportUrl,fixed,getDevelopment,getHoldout,getHyperparameters,getLearningCurve,getPhases,getReproducibility,getRuns,getSources,getSummary,getVariants,
  metricName,metricText,miB,percent,wtl,
  type CurveRow,type HyperRow,type LevelRow,type MetricRow,type PhaseRow,type Repro,type RunsPage,type RunsQuery,type Sources,type Summary,type VariantRow,
} from '@/services/rl-training-evidence'

type TabKey = 'overview'|'strengths'|'config'|'phases'|'variants'|'curve'|'development'|'holdout'|'runs'|'repro'|'sources'
const TABS:{key:TabKey;label:string;exportSection:string}[] = [
  {key:'overview',label:'Tổng quan',exportSection:'summary'},{key:'strengths',label:'Điểm mạnh của RL',exportSection:'holdout'},{key:'config',label:'Cấu hình train',exportSection:'hyperparameters'},{key:'phases',label:'Lịch sử phát triển',exportSection:'phases'},
  {key:'variants',label:'Biến thể RL',exportSection:'variants'},{key:'curve',label:'Learning curves',exportSection:'learning-curve'},{key:'development',label:'Development',exportSection:'development'},
  {key:'holdout',label:'Holdout',exportSection:'holdout'},{key:'runs',label:'Các run',exportSection:'runs'},{key:'repro',label:'Runtime & tái lập',exportSection:'reproducibility'},{key:'sources',label:'Nguồn',exportSection:'sources'},
]
const SLIDES:TabKey[] = ['overview','strengths','config','phases','variants','curve','holdout','repro']
const isTab = (value:string|null):value is TabKey => TABS.some(t => t.key === value)
type Report = (error:unknown) => void

/** Loads one section when it is first shown. Any failure goes to the page, which then shows no number at all. */
function useSection<T>(load:() => Promise<T>,report:Report) {
  const [data,setData] = useState<T|null>(null)
  useEffect(() => {
    let live = true
    load().then(value => {if (live) setData(value)}).catch(error => {if (live) report(error)})
    return () => {live = false}
  },[load,report])
  return data
}
const Loading = () => <p role="status" className="text-sm text-neutral"><LoaderCircle size={14} className="inline animate-spin mr-1"/>Đang đọc và kiểm tra bằng chứng…</p>
const Scope = ({kind,children}:{kind:'holdout'|'development'|'config'|'evidence';children:React.ReactNode}) => <p className={`te-scope te-scope-${kind}`}>{children}</p>

function Table({label,head,rows,dense}:{label:string;head:string[];rows:React.ReactNode[][];dense?:boolean}) {
  return <div className="comparison-table-wrap"><table className={`evidence-table te-table${dense ? ' te-dense' : ''}`} aria-label={label}>
    <thead><tr>{head.map(h => <th key={h} scope="col">{h}</th>)}</tr></thead>
    <tbody>{rows.map((row,i) => <tr key={i}>{row.map((cell,j) => <td key={j}>{cell}</td>)}</tr>)}</tbody>
  </table></div>
}
const Path = ({value}:{value:string}) => <code className="te-path">{value.replace('outputs/reward_reference_v2_grounded/','grounded/').replace('outputs/review3/final_training_evidence_v1/','pack/')}</code>
const Status = ({value}:{value:string}) => <span className="te-chip" data-value={value}>{value}</span>

function Overview({summary}:{summary:Summary}) {
  const h = summary.holdout,c = summary.counts
  const cards:[string,string,string?][] = [
    ['Expected return (holdout)',fixed(h.expectedReturn,2)],['P(goal)',fixed(h.pGoal,3)],['P(detected)',fixed(h.pDetected,3)],['Expected actions',fixed(h.expectedActions,2)],
    ['Run Q cuối',String(h.qRuns),`${h.tasks} task · ${h.manifests.length} manifest · ${h.seeds.length} seed · ${h.groups} nhóm`],
    ['Hyperparameter',String(c.hyperparameters),`${c.hyperparametersNotRecorded} giá trị NOT_RECORDED`],['Phase phát triển',String(c.phases)],
    ['Biến thể bị loại',String(c.rejected),`${c.notRun} hướng không chạy`],['Lỗi audit',String(c.auditErrors),`${c.evidenceFiles} file đã kiểm SHA-256`],
  ]
  return <div className="space-y-5">
    <section className="detail-card"><h2 className="font-semibold">Phương pháp cuối</h2><p className="mt-2 text-lg">{summary.algorithm}</p><p className="text-sm text-neutral mt-1">Ngân sách train: {summary.trainingEpisodes}</p></section>
    <section className="summary-cards" aria-label="Chỉ số chính">{cards.map(([label,value,note]) => <article key={label}><small>{label}</small><strong className="te-big">{value}</strong>{note && <p className="text-xs text-neutral mt-1">{note}</p>}</article>)}</section>
    <ConfirmedAdvantages/>
    <section className="detail-card"><h2 className="font-semibold">Kết luận đã chốt</h2><ul className="te-conclusions" lang="en">{summary.conclusions.map(line => <li key={line}>{line}</li>)}</ul></section>
  </div>
}

function StrengthsView({report}:{report:Report}) {
  const data = useSection(getHoldout,report)
  if (!data) return <Loading/>
  return <div className="space-y-5">
    <ConfirmedAdvantages/>
    <section className="detail-card"><h2 className="font-semibold">Có lợi thế so với đối thủ biết xác suất (bổ sung)</h2><p className="te-note mt-1">Các đối thủ này đọc mô hình xác suất chính xác của simulator, không phải baseline truyền thống.</p><div className="mt-3"><MetricTable rows={data.supplementary.filter(r => r.decision === 'Q_ADVANTAGE')} label="Có lợi thế so với đối thủ biết xác suất"/></div></section>
  </div>
}

function MetricTable({rows,label}:{rows:MetricRow[];label:string}) {
  return <Table label={label} head={['Metric','Hướng tốt','Q C5','Đối thủ','Giá trị đối thủ','Q hơn','KTC 95% ghép cặp','Nhóm T/H/B','Kết luận']} rows={rows.map(r => [
    metricName(r.metric),r.direction === 'higher' ? 'Cao hơn' : 'Thấp hơn',metricText(r.metric,r.q_learning_c5),r.comparator,metricText(r.metric,r.comparator_value),metricText(r.metric,r.difference_favoring_q,true),
    typeof r.ci95_low === 'number' ? `[${metricText(r.metric,r.ci95_low)}; ${metricText(r.metric,r.ci95_high)}]` : r.ci95_low,wtl(r.groups_wtl),<Status key="d" value={decisionText(r.decision)}/>,
  ])}/>
}

function Config({report}:{report:Report}) {
  const data = useSection(getHyperparameters,report)
  const [search,setSearch] = useState('')
  if (!data) return <Loading/>
  const match = (r:HyperRow) => `${r.parameter} ${r.final_value} ${r.source_file}`.toLowerCase().includes(search.toLowerCase())
  const rows = data.rows.filter(match)
  const table = (items:HyperRow[],label:string) => <Table label={label} head={['Tham số','Giá trị cuối','File nguồn','Vị trí','Phân loại']} rows={items.map(r => [r.parameter,r.final_value,<Path key="p" value={r.source_file}/>,r.code_or_config_location,<Status key="c" value={r.classification}/>])}/>
  return <div className="space-y-5">
    <Scope kind="config">Cấu hình cuối đã khóa. Giá trị đo được (MEASURED_RESULT) nằm ở bảng riêng, không phải hyperparameter huấn luyện. DP oracle và exact evaluator là công cụ đo, không phải phương pháp train hay agent.</Scope>
    <label className="te-field">Tìm tham số<input type="search" value={search} onChange={e => setSearch(e.target.value)} aria-label="Tìm tham số"/></label>
    <section className="detail-card"><h2 className="font-semibold">A. Final Training Configuration</h2><div className="mt-3">{table(rows.filter(r => r.classification !== 'MEASURED_RESULT'),'Cấu hình huấn luyện cuối')}</div></section>
    <section className="detail-card"><h2 className="font-semibold">Giá trị đo được (không phải hyperparameter)</h2><div className="mt-3">{table(rows.filter(r => r.classification === 'MEASURED_RESULT'),'Giá trị đo được')}</div></section>
  </div>
}

function Phases({report}:{report:Report}) {
  const data = useSection(getPhases,report)
  const [kind,setKind] = useState('')
  if (!data) return <Loading/>
  const kinds = [...new Set(data.rows.map(r => r.change_type))]
  const rows = data.rows.filter((r:PhaseRow) => !kind || r.change_type === kind)
  return <div className="space-y-4">
    <Scope kind="development">{data.rows.length} phase theo đúng thứ tự thực tế, không gộp. Kết quả âm là bằng chứng nghiên cứu.</Scope>
    <label className="te-field">Loại thay đổi<select value={kind} onChange={e => setKind(e.target.value)} aria-label="Loại thay đổi"><option value="">Tất cả</option>{kinds.map(k => <option key={k} value={k}>{k}</option>)}</select></label>
    <Table dense label="Lịch sử phát triển" head={['#','Phase','Thời điểm','Mục đích','Case / run','Cấu hình','Gate','Kết quả','Chấp nhận?','Lý do','Loại thay đổi']} rows={rows.map(r => [r.order,r.phase,r.date_time,r.purpose,r.cases_or_runs,r.configuration,r.gate,r.result,r.accepted,r.reason,r.change_type])}/>
  </div>
}

function Variants({report}:{report:Report}) {
  const data = useSection(getVariants,report)
  if (!data) return <Loading/>
  const control = data.executed.find(v => v.label_in_artifact === 'C0')
  const bars = data.executed.filter((v:VariantRow) => v.cases === 6 && typeof v.mean_dp_minus_q === 'number' && !v.variant.startsWith('Advantage')).map(v => ({label:v.variant,value:v.mean_dp_minus_q as number,color:v === control ? SERIES.q : SERIES.dp}))
  const n = (value:unknown,digits:number) => typeof value === 'number' ? fixed(value,digits) : String(value)
  return <div className="space-y-5">
    <Scope kind="development">Dữ liệu development. Không biến thể bị loại nào được đưa vào holdout. {data.counts.rejected} biến thể đã chạy bị loại, {data.counts.notRun} hướng chỉ được cân nhắc.</Scope>
    <section className="detail-card"><Bars title="Mean DP − Q trên 6 case development (thấp hơn là tốt hơn)" rows={bars} format={v => fixed(v,2)} reference={control?.mean_dp_minus_q as number|undefined} referenceLabel={`C0, cấu hình C5 cuối: ${n(control?.mean_dp_minus_q,2)}`}/></section>
    <section className="detail-card"><h2 className="font-semibold">Biến thể đã chạy</h2><div className="mt-3"><Table dense label="Biến thể đã chạy" head={['Biến thể','Quyết định','Loại thay đổi','Case','Episode','Alpha','Epsilon','Replay / planning','Coverage','Mean DP−Q','Return','P(goal)','P(detected)','Actions','Case cải thiện','Gate']} rows={data.executed.map(v => [v.variant,<Status key="d" value={v.final_disposition}/>,v.change_type,String(v.cases),typeof v.episodes === 'number' ? v.episodes.toLocaleString('en-US') : v.episodes,v.alpha,v.epsilon,v.replay_or_planning,v.coverage_rule,n(v.mean_dp_minus_q,2),n(v.return,2),n(v.p_goal,3),n(v.p_detected,3),n(v.actions,2),v.improved_cases,v.gate_result])}/></div></section>
    <section className="detail-card"><h2 className="font-semibold">Hướng được cân nhắc nhưng không chạy</h2><div className="mt-3"><Table label="Hướng không chạy" head={['Hướng','Lý do đã ghi']} rows={data.notRun.map(v => [v.variant,v.gate_result.replace('NOT_RUN: ','')])}/></div><p className="te-note mt-2">Không có metric cho các hướng này.</p></section>
  </div>
}

const seriesOf = (rows:CurveRow[]) => rows.slice().sort((a,b) => a.episodes - b.episodes).map(r => ({x:r.episodes,y:r.value}))

function Curve({report}:{report:Report}) {
  const data = useSection(getLearningCurve,report)
  const [scope,setScope] = useState<'manifest'|'seed'|'group'>('manifest')
  const prepared = useMemo(() => {
    if (!data) return null
    const pick = (name:string) => data.rows.filter(r => r.scope === name && r.metric === 'exact_expected_return')
    const main:Series[] = [{label:'Q-learning C5',color:SERIES.q,points:seriesOf(pick('holdout_aggregate'))},
      {label:'Fewest-hop Dijkstra (không train)',color:SERIES.dijkstra,dashed:true,points:seriesOf(data.rows.filter(r => r.metric === 'fewest_hop_dijkstra_final'))},
      {label:'Topology Greedy (không train)',color:SERIES.greedy,dashed:true,points:seriesOf(data.rows.filter(r => r.metric === 'topology_greedy_final'))}]
    return {main,pick}
  },[data])
  if (!data || !prepared) return <Loading/>
  const rows = prepared.pick(`holdout_${scope}`)
  const keys = [...new Set(rows.map(r => r[scope]))]
  const all = rows.map(r => r.value)
  const domain:[number,number] = [Math.floor(Math.min(...all) / 5) * 5,Math.ceil(Math.max(...all) / 5) * 5]
  const episodes = prepared.main[0].points.map(p => p.x)
  return <div className="space-y-5">
    <Scope kind="holdout">{data.quantity}</Scope>
    <section className="detail-card"><CurveChart title="Exact return của policy trích ra, holdout" yLabel="Exact expected return" series={prepared.main}/><p className="te-note mt-2" lang="en">{data.statement}</p>
      <div className="mt-3"><Table label="Giá trị learning curve holdout" head={['Chuỗi',...episodes.map(e => e.toLocaleString('en-US'))]} rows={prepared.main.map(s => [s.label,...s.points.map(p => fixed(p.y,2))])}/></div></section>
    <section className="detail-card">
      <div className="te-toolbar"><h2 className="font-semibold">Theo từng phần của holdout</h2>
        <label className="te-field">Chia theo<select value={scope} onChange={e => setScope(e.target.value as typeof scope)} aria-label="Chia learning curve theo"><option value="manifest">Manifest</option><option value="seed">Seed</option><option value="group">Nhóm</option></select></label></div>
      <div className="te-multiples">{keys.map(key => <CurveChart key={key} compact height={190} domain={domain} title={`${scope === 'manifest' ? 'Manifest' : scope === 'seed' ? 'Seed' : 'Nhóm'} ${key}`} series={[{label:'Q-learning C5',color:SERIES.q,points:seriesOf(rows.filter(r => r[scope] === key))}]}/>)}</div>
    </section>
  </div>
}

function DevelopmentView({report}:{report:Report}) {
  const data = useSection(getDevelopment,report)
  const curves = useSection(getLearningCurve,report)
  if (!data) return <Loading/>
  const colors:Record<string,string> = {trained:SERIES.q,probability_aware:SERIES.probability,oracle:SERIES.dp}
  const roles:Record<string,string> = {trained:'Đã train',probability_aware:'Đọc mô hình xác suất, không train',oracle:'Cận trên để đo, không train'}
  const t = data.telemetry
  const cases = curves ? [...new Set(curves.rows.filter(r => r.scope === 'telemetry_development').map(r => `${r.manifest}:${r.entry}`))] : []
  const statuses = [...t.lossShares.map(s => [s.label,percent(s.share),'MEASURED','telemetry_v1/run_summary.csv']),...t.qualitative.map(q => [q.finding,'',q.status,q.source.split('/').slice(-2).join('/')])]
  return <div className="space-y-5">
    <Scope kind="development">Dữ liệu development, không phải holdout: {data.tasks} task, {data.groups} nhóm, {data.manifests.length} manifest, {data.seeds.length} seed, {data.qRuns} run Q. Các đối thủ ở đây đọc mô hình xác suất, không được trộn với baseline truyền thống.</Scope>
    <section className="detail-card"><Bars title="Expected return trên development" rows={data.methods.map(m => ({label:m.label,value:m.return,color:colors[m.role]}))} format={v => fixed(v,2)}/>
      <div className="mt-3"><Table label="Kết quả development" head={['Phương pháp','Vai trò','Return','P(goal)','P(detected)','Actions']} rows={data.methods.map(m => [m.label,roles[m.role],fixed(m.return,2),fixed(m.pGoal,3),fixed(m.pDetected,3),fixed(m.expectedActions,2)])}/></div>
      <p className="te-note mt-2">Kết quả pilot: {data.decision.outcome} (Q {fixed(data.decision.returnDifferenceAgainstStaticAbort,2)} so với static abort; {data.decision.groupWins}/{data.groups} nhóm).</p></section>
    <section className="detail-card"><h2 className="font-semibold">Telemetry: Q mất giá trị ở đâu ({t.cases} case)</h2>
      <p className="text-sm mt-2">Mean DP − Q {fixed(t.meanDpMinusQ,2)}; tổng {fixed(t.totalDpMinusQ,2)}.</p>
      <div className="te-two mt-3">
        <Bars title="Theo nguyên nhân" rows={t.lossShares.map(s => ({label:s.label,value:s.share * 100,color:SERIES.q}))} format={v => `${fixed(v,1)}%`}/>
        <Bars title="Theo số bước còn lại khi quyết định" rows={t.lossByRemainingSteps.map(s => ({label:`Còn ${s.remainingSteps} bước`,value:s.share * 100,color:SERIES.q}))} format={v => `${fixed(v,1)}%`}/>
      </div>
      <div className="mt-3"><Table label="Phân loại phát hiện" head={['Phát hiện','Giá trị','Trạng thái','Nguồn']} rows={statuses.map(([a,b,c,d]) => [a,b || 'NOT_RECORDED',<Status key="s" value={c}/>,<Path key="p" value={d}/>])}/></div></section>
    {curves && <section className="detail-card"><h2 className="font-semibold">Learning curve của 6 case telemetry (seed 1)</h2><p className="te-note mt-1">Trung bình episode lúc train là một đại lượng khác, không dùng để đánh giá chất lượng policy.</p>
      <div className="te-multiples mt-3">{cases.map(key => {const [manifest,entry] = key.split(':');const of = (metric:string) => seriesOf(curves.rows.filter(r => r.scope === 'telemetry_development' && r.manifest === manifest && r.entry === entry && r.metric === metric))
        return <CurveChart key={key} compact height={200} labelLast={false} title={`Manifest ${manifest}, entry ${entry}`} series={[{label:'Exact return',color:SERIES.q,points:of('exact_expected_return')},{label:'TB episode lúc train',color:SERIES.dp,dashed:true,points:of('training_mean_episode_return')}]}/>})}</div></section>}
  </div>
}

function Levels({rows,first,label}:{rows:LevelRow[];first:(r:LevelRow) => string;label:string}) {
  return <Table label={label} head={[label,'Task','Run','Return','P(goal)','P(detected)','Actions','Train (s)']} rows={rows.map(r => [first(r),r.tasks,r.runs,fixed(r.expected_return,2),fixed(r.p_goal,3),fixed(r.p_detected,3),fixed(r.expected_actions,2),fixed(r.train_seconds,2)])}/>
}

function HoldoutView({report}:{report:Report}) {
  const data = useSection(getHoldout,report)
  if (!data) return <Loading/>
  return <div className="space-y-5">
    <p className="te-note" data-testid="holdout-measure-note">Đây là bản đã đăng ký. Độ trễ và RAM ở tab này đo theo cách cũ, nên không dùng làm điểm mạnh; bảng điểm mạnh dùng giao thức đo mới của đợt tái lập.</p>
    <Scope kind="holdout">Holdout chỉ chạy sau khi đã chốt phương pháp. Luật thắng: {data.winRule}</Scope>
    <section className="detail-card"><h2 className="font-semibold">Final Policy Evaluation: toàn bộ so với baseline truyền thống</h2><div className="mt-3"><MetricTable rows={data.traditional} label="Holdout so với baseline truyền thống"/></div></section>
    <section className="detail-card"><h2 className="font-semibold">Đối thủ biết xác suất (bổ sung)</h2><p className="te-note mt-1">Các đối thủ này đọc mô hình xác suất chính xác của simulator, không phải baseline truyền thống. Q không vượt trội mọi planner có mô hình chính xác.</p><div className="mt-3"><MetricTable rows={data.supplementary} label="Holdout so với đối thủ biết xác suất"/></div></section>
    <section className="detail-card"><h2 className="font-semibold">DP oracle (chỉ tham chiếu, không train)</h2><div className="mt-3"><Table label="DP oracle" head={['Metric','Q C5','DP oracle']} rows={data.oracle.map(r => [r.metric,metricText(r.metric,r.q_learning_c5),metricText(r.metric,r.comparator_value)])}/></div></section>
    <section className="detail-card"><h2 className="font-semibold">Theo manifest</h2><div className="mt-3"><Levels label="Manifest" rows={data.manifests} first={r => String(r.manifest)}/></div></section>
    <section className="detail-card"><h2 className="font-semibold">Theo seed</h2><div className="mt-3"><Levels label="Seed" rows={data.seeds} first={r => String(r.seed)}/></div></section>
    <section className="detail-card"><h2 className="font-semibold">Theo nhóm cấu trúc</h2><div className="mt-3"><Levels label="Nhóm" rows={data.groups} first={r => String(r.group)}/></div></section>
    <section className="detail-card"><h2 className="font-semibold">Theo task</h2><p className="te-note mt-1">{data.taskRowsNote}</p><div className="mt-3"><Table dense label="Holdout theo task" head={['Task','Nhóm','Run','Return','P(goal)','P(detected)','Actions','Train (s)']} rows={data.tasks.map(r => [r.entry,r.group,r.runs,fixed(r.expected_return,2),fixed(r.p_goal,3),fixed(r.p_detected,3),fixed(r.expected_actions,2),fixed(r.train_seconds,2)])}/></div></section>
  </div>
}

const SORTS:[string,string][] = [['manifest','Manifest'],['group','Nhóm'],['entry','Task'],['seed','Seed'],['expected_return','Return'],['p_goal','P(goal)'],['p_detected','P(detected)'],['expected_actions','Actions'],['train_seconds','Train (s)'],['q_bytes','Q-table']]

function Runs({report}:{report:Report}) {
  const [query,setQuery] = useState<RunsQuery>({page:1,pageSize:50,sortBy:'manifest',sortDirection:'asc'})
  const [text,setText] = useState('')
  const [data,setData] = useState<RunsPage|null>(null)
  useEffect(() => {const timer = window.setTimeout(() => setQuery(q => q.search === (text || undefined) ? q : {...q,search:text || undefined,page:1}),250);return () => window.clearTimeout(timer)},[text])
  useEffect(() => {
    let live = true
    getRuns(query).then(value => {if (live) setData(value)}).catch(error => {if (live) report(error)})
    return () => {live = false}
  },[query,report])
  if (!data) return <Loading/>
  const filter = (key:'manifest'|'group'|'seed'|'task',label:string,values:(string|number)[]) => <label className="te-field">{label}<select aria-label={label} value={query[key] ?? ''} onChange={e => setQuery(q => ({...q,[key]:e.target.value || undefined,page:1}))}><option value="">Tất cả</option>{values.map(v => <option key={v} value={v}>{v}</option>)}</select></label>
  const sort = (key:string) => setQuery(q => ({...q,sortBy:key,sortDirection:q.sortBy === key && q.sortDirection === 'asc' ? 'desc' : 'asc',page:1}))
  const head = SORTS.map(([key,label]) => ({key,label}))
  return <div className="space-y-4">
    <Scope kind="holdout">Từng run Q của holdout, đọc theo trang từ MANIFEST_GROUP_SEED_SUMMARY.csv và đã đối chiếu với final_runs.jsonl.gz.</Scope>
    <div className="te-toolbar te-filters">
      {filter('manifest','Manifest',data.facets.manifests)}{filter('group','Nhóm',data.facets.groups)}{filter('task','Task',data.facets.tasks)}{filter('seed','Seed',data.facets.seeds)}
      <label className="te-field">Tìm (task, SHA…)<input type="search" value={text} maxLength={100} onChange={e => setText(e.target.value)} aria-label="Tìm run"/></label>
      <label className="te-field">Mỗi trang<select aria-label="Số dòng mỗi trang" value={query.pageSize} onChange={e => setQuery(q => ({...q,pageSize:Number(e.target.value),page:1}))}>{[25,50,100,200].map(n => <option key={n}>{n}</option>)}</select></label>
    </div>
    <div className="comparison-table-wrap"><table className="evidence-table te-table te-dense" aria-label="Các run holdout">
      <thead><tr>{head.map(c => <th key={c.key} scope="col" aria-sort={query.sortBy === c.key ? (query.sortDirection === 'asc' ? 'ascending' : 'descending') : 'none'}><button type="button" className="te-sort" onClick={() => sort(c.key)}>{c.label}{query.sortBy === c.key ? (query.sortDirection === 'asc' ? ' ↑' : ' ↓') : ''}</button></th>)}<th scope="col">Q-table SHA-256</th><th scope="col">Invariant</th></tr></thead>
      <tbody>{data.rows.map(r => <tr key={`${r.manifest}-${r.entry}-${r.seed}`}><td>{r.manifest}</td><td>{r.group}</td><td>{r.entry}</td><td>{r.seed}</td><td>{fixed(r.expected_return,2)}</td><td>{fixed(r.p_goal,3)}</td><td>{fixed(r.p_detected,3)}</td><td>{fixed(r.expected_actions,2)}</td><td>{fixed(r.train_seconds,2)}</td><td>{miB(r.q_bytes)}</td><td><code className="te-path" title={r.q_sha256}>{r.q_sha256.slice(0,12)}…</code></td><td>{r.invariant_status}</td></tr>)}
        {!data.rows.length && <tr><td colSpan={12}>Không có run nào khớp bộ lọc.</td></tr>}</tbody></table></div>
    <div className="te-toolbar"><p className="text-sm" role="status">{data.total} run · trang {data.total ? data.page : 0}/{data.pages}</p><div className="te-pager">
      <button type="button" className="secondary-button" disabled={data.page <= 1} onClick={() => setQuery(q => ({...q,page:q.page - 1}))}><ChevronLeft size={15}/>Trước</button>
      <button type="button" className="secondary-button" disabled={data.page >= data.pages} onClick={() => setQuery(q => ({...q,page:q.page + 1}))}>Sau<ChevronRight size={15}/></button></div></div>
  </div>
}

function ReproView({report}:{report:Report}) {
  const data = useSection<Repro>(getReproducibility,report)
  if (!data) return <Loading/>
  const r = data.resources
  const rows:[string,string,string][] = [
    ['Thời gian train trung bình mỗi task và seed (tổng hợp đã khóa)',`${fixed(r.trainSecondsAggregated,2)} s`,'MEASURED'],['Trung bình không trọng số trên các run',`${fixed(r.trainSecondsUnweightedMean,2)} s`,'MEASURED'],
    ['Khoảng thời gian train',`${fixed(r.trainSecondsMin,1)} s đến ${fixed(r.trainSecondsMax,1)} s`,'MEASURED'],['Tổng thời gian train',`${fixed(r.trainHoursSum,2)} giờ`,'DERIVED_VALUE'],
    [`Tổng thời gian ${r.jobs} job của worker, gồm DP và baseline`,`${fixed(r.workerJobHoursSum,2)} giờ`,'DERIVED_VALUE'],['Số worker',r.workers,'MEASURED'],['Tổng thời gian thực',r.wallTime,'NOT_RECORDED'],['Phần cứng huấn luyện',r.hardware,'NOT_RECORDED'],
    ['RAM đỉnh khi train, mỗi run',`${fixed(r.trainingPeakMiB,1)} MiB`,'MEASURED'],['RAM đỉnh mỗi worker, gồm DP',`${fixed(r.workerPeakMiB,1)} MiB`,'MEASURED'],['RAM phục vụ khi khởi động lạnh (tổng hợp đã khóa)',`${fixed(r.servingRamBytes / 1048576,3)} MiB`,'MEASURED'],
    ['Độ trễ khởi động lạnh',`${fixed(r.coldLatencySeconds,4)} s`,'MEASURED'],['Độ trễ warm mỗi quyết định',`${fixed(r.warmLatencySeconds * 1e6,0)} µs`,'MEASURED'],['Q-table, trung bình theo tổng hợp đã khóa',miB(r.qBytesMean),'MEASURED'],['Q-table, trung bình không trọng số trên các run',miB(r.qBytesUnweightedMean),'MEASURED'],['Q-table, lớn nhất',miB(r.qBytesMax),'MEASURED'],
    ['Số SHA-256 Q-table khác nhau',String(r.uniqueQSha256),'MEASURED'],['Tốc độ train tại trung bình tổng hợp',`${fixed(r.episodesPerSecond,0)} episode/s`,'DERIVED_VALUE'],
  ]
  return <div className="space-y-5">
    <section className="detail-card"><h2 className="font-semibold">Runtime và tài nguyên (holdout)</h2><p className="te-note mt-1">Các run chạy chung máy với worker khác, nên tải máy ảnh hưởng đến thời gian đo.</p><div className="mt-3"><Table label="Runtime và tài nguyên" head={['Đại lượng','Giá trị','Trạng thái']} rows={rows.map(([a,b,c]) => [a,b,<Status key="s" value={c}/>])}/></div></section>
    <section className="detail-card"><h2 className="font-semibold">Kiểm soát tái lập và toàn vẹn</h2><p className="te-note mt-1">Lỗi audit: {data.auditErrors}. NOT_RECORDED và NOT_RUN được giữ nguyên, không suy đoán.</p><div className="mt-3"><Table label="Kiểm soát tái lập" head={['Kiểm soát','Bằng chứng','Kết quả','File nguồn']} rows={data.controls.map(c => [c.reproducibility_control,c.evidence,<Status key="s" value={c.result}/>,<Path key="p" value={c.source_file}/>])}/></div></section>
  </div>
}

function SourcesView({report}:{report:Report}) {
  const data = useSection<Sources>(getSources,report)
  const [search,setSearch] = useState('')
  if (!data) return <Loading/>
  const needle = search.toLowerCase()
  return <div className="space-y-5">
    <label className="te-field">Tìm file<input type="search" value={search} onChange={e => setSearch(e.target.value)} aria-label="Tìm file nguồn"/></label>
    <section className="detail-card"><h2 className="font-semibold">File dashboard kiểm tra ở mỗi request ({data.dashboardFiles.length})</h2><div className="mt-3"><Table dense label="File đã kiểm tra" head={['File','Nguồn gốc','Loại','Byte','SHA-256']} rows={data.dashboardFiles.filter(f => `${f.path} ${f.origin}`.toLowerCase().includes(needle)).map(f => [<Path key="p" value={f.path}/>,f.origin,f.kind,f.bytes.toLocaleString('en-US'),<code key="s" className="te-path" title={f.sha256}>{f.sha256.slice(0,16)}…</code>])}/></div></section>
    <section className="detail-card"><h2 className="font-semibold">Truy nguồn của gói bằng chứng ({data.traceability.length})</h2><div className="mt-3"><Table dense label="Truy nguồn" head={['Mảng','File','Tồn tại','Dùng cho']} rows={data.traceability.filter(f => `${f.source_file} ${f.evidence_area} ${f.used_for}`.toLowerCase().includes(needle)).map(f => [f.evidence_area,<Path key="p" value={f.source_file}/>,f.exists,f.used_for])}/></div></section>
  </div>
}

function Section({tab,summary,report}:{tab:TabKey;summary:Summary;report:Report}) {
  switch (tab) {
    case 'overview': return <Overview summary={summary}/>
    case 'strengths': return <StrengthsView report={report}/>
    case 'config': return <Config report={report}/>
    case 'phases': return <Phases report={report}/>
    case 'variants': return <Variants report={report}/>
    case 'curve': return <Curve report={report}/>
    case 'development': return <DevelopmentView report={report}/>
    case 'holdout': return <HoldoutView report={report}/>
    case 'runs': return <Runs report={report}/>
    case 'repro': return <ReproView report={report}/>
    case 'sources': return <SourcesView report={report}/>
  }
}

function IntegrityFailure({error}:{error:EvidenceIntegrityError}) {
  return <div className="workspace"><div className="run-error te-failure" role="alert" data-testid="integrity-failure"><h1 className="text-xl font-bold"><ShieldAlert size={20} className="inline mr-2"/>{INTEGRITY_TITLE}</h1>
    <p className="mt-2">Trang không hiển thị số liệu vì bằng chứng không qua kiểm tra toàn vẹn.</p>
    <dl className="te-failure-list"><dt>Mã lỗi</dt><dd><code>{error.code}</code></dd><dt>Chi tiết</dt><dd lang="en">{error.message}</dd>
      {error.file && <><dt>File</dt><dd><code>{error.file}</code></dd></>}{error.expectedSha256 && <><dt>SHA-256 mong đợi</dt><dd><code>{error.expectedSha256}</code></dd></>}{error.actualSha256 && <><dt>SHA-256 thực tế</dt><dd><code>{error.actualSha256}</code></dd></>}</dl>
  </div></div>
}

function Presentation({summary,report,onExit,first}:{summary:Summary;report:Report;onExit:() => void;first:number}) {
  const [index,setIndex] = useState(() => Math.min(SLIDES.length - 1,Math.max(0,first - 1)))
  const shell = useRef<HTMLDivElement>(null)
  const go = useCallback((delta:number) => setIndex(i => Math.min(SLIDES.length - 1,Math.max(0,i + delta))),[])
  useEffect(() => {
    shell.current?.focus()
    const key = (event:KeyboardEvent) => {
      if ((event.target as HTMLElement | null)?.closest?.('input,select,textarea')) return
      if (event.key === 'ArrowRight' || event.key === 'PageDown') go(1)
      if (event.key === 'ArrowLeft' || event.key === 'PageUp') go(-1)
      if (event.key === 'Escape') onExit()
    }
    window.addEventListener('keydown',key)
    return () => window.removeEventListener('keydown',key)
  },[go,onExit])
  useEffect(() => {shell.current?.querySelector('.te-slide')?.scrollTo?.(0,0)},[index])
  const tab = SLIDES[index]
  return <div className="te-present" role="dialog" aria-modal="true" aria-label="Trình chiếu bằng chứng huấn luyện" tabIndex={-1} ref={shell} data-testid="presentation">
    <header className="te-present-bar"><strong>{TABS.find(t => t.key === tab)?.label}</strong><span className="te-verified"><ShieldCheck size={15}/>Đã kiểm SHA-256 · {summary.evidence.fileCount} file</span>
      <div className="te-pager"><button type="button" className="secondary-button" disabled={index === 0} onClick={() => go(-1)} aria-label="Slide trước"><ChevronLeft size={18}/></button><span role="status">{index + 1} / {SLIDES.length}</span>
        <button type="button" className="secondary-button" disabled={index === SLIDES.length - 1} onClick={() => go(1)} aria-label="Slide sau"><ChevronRight size={18}/></button><button type="button" className="secondary-button" onClick={onExit} aria-label="Thoát trình chiếu"><X size={18}/></button></div></header>
    <div className="te-slide"><Section tab={tab} summary={summary} report={report}/></div>
  </div>
}

export default function RlTrainingEvidencePage() {
  const [params,setParams] = useSearchParams()
  const [summary,setSummary] = useState<Summary|null>(null)
  const [integrity,setIntegrity] = useState<EvidenceIntegrityError|null>(null)
  const [failure,setFailure] = useState('')
  const [attempt,setAttempt] = useState(0)
  const report = useCallback<Report>(error => {
    if (error instanceof EvidenceIntegrityError) setIntegrity(error)
    else setFailure(error instanceof Error ? error.message : 'Lỗi không xác định')
  },[])
  useEffect(() => {
    let live = true
    getSummary().then(value => {if (live) setSummary(value)}).catch(error => {if (live) report(error)})
    return () => {live = false}
  },[report,attempt])
  const raw = params.get('tab')
  const tab:TabKey = isTab(raw) ? raw : 'overview'
  const presenting = params.get('present') === '1'
  const change = (next:Record<string,string|null>) => setParams(current => {
    const out = new URLSearchParams(current)
    for (const [key,value] of Object.entries(next)) {if (value === null) out.delete(key);else out.set(key,value)}
    return out
  },{replace:true})
  const startPresenting = () => {
    change({present:'1'})
    document.documentElement.requestFullscreen?.().catch(() => undefined)
  }
  const stopPresenting = useCallback(() => {
    setParams(current => {const out = new URLSearchParams(current);out.delete('present');out.delete('slide');return out},{replace:true})
    if (document.fullscreenElement) document.exitFullscreen?.().catch(() => undefined)
  },[setParams])

  if (integrity) return <IntegrityFailure error={integrity}/>
  if (failure) return <div className="workspace"><div className="run-error" role="alert"><p>Không tải được bằng chứng ({failure}). Trang không hiển thị số liệu thay thế.</p><button type="button" className="secondary-button mt-3" onClick={() => {setFailure('');setAttempt(n => n + 1)}}>Thử lại</button></div></div>
  if (!summary) return <div className="workspace"><Loading/></div>
  if (presenting) return <Presentation summary={summary} report={report} onExit={stopPresenting} first={Number(params.get('slide')) || 1}/>
  const exportSection = TABS.find(t => t.key === tab)?.exportSection ?? 'summary'
  return <div className="workspace space-y-5" data-testid="rl-training-evidence">
    <header className="page-heading"><div>
      <p className="eyebrow">BẰNG CHỨNG ĐÃ KHÓA · CHỈ ĐỌC</p>
      <h1 className="text-2xl font-bold mt-2">RL Training Evidence Dashboard</h1>
      <p className="te-verified mt-2" data-testid="evidence-verified"><ShieldCheck size={15}/>Đã kiểm SHA-256 {summary.evidence.fileCount} file ở mỗi lần đọc · manifest <code title={summary.evidence.manifestSha256}>{summary.evidence.manifestSha256.slice(0,12)}…</code></p>
      <p className="text-sm text-neutral mt-1">Trang này không train, không chạy episode và không đổi số liệu.</p>
    </div><div className="te-actions">
      <button type="button" className="primary-button" onClick={startPresenting}><Maximize2 size={15}/>Trình chiếu</button>
      <div className="te-export" role="group" aria-label={`Xuất ${exportSection}`}><Download size={14}/>{(['json','csv','md'] as const).map(f => <a key={f} className="secondary-button" href={exportUrl(exportSection,f)} download>{f.toUpperCase()}</a>)}</div>
    </div></header>
    <nav className="te-tabs" role="tablist" aria-label="Các phần của bằng chứng">{TABS.map(t => <button key={t.key} type="button" role="tab" aria-selected={t.key === tab} className={t.key === tab ? 'active' : ''} onClick={() => change({tab:t.key})}>{t.key === 'runs' ? `${summary.holdout.qRuns} run` : t.label}</button>)}</nav>
    <div role="tabpanel" aria-label={TABS.find(t => t.key === tab)?.label}><Section key={tab} tab={tab} summary={summary} report={report}/></div>
  </div>
}
