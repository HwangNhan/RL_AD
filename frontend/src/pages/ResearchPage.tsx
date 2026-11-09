import {reachability} from '@/utils/evidence'
import RemediationEvidence from '@/components/RemediationEvidence'
import ResultContext from '@/components/ResultContext'
import {useEffect,useState} from 'react'
import {Link,useSearchParams} from 'react-router-dom'
import {useAnalysis} from '@/state/analysis-context'
import {useResearch,type RewardProfile} from '@/state/research-session'
import {useLiveSession} from '@/state/live-context'
import {dataProvider} from '@/services/artifact-data-provider'
import type {ResearchReport} from '@/services/research-report'
import type {GraphData} from '@/types'
import QualityNotice from '@/components/QualityNotice'
import RiskEvidence from '@/components/RiskEvidence'
import AlgorithmComparison from '@/components/AlgorithmComparison'
import TrainingHistoryChart from '@/components/TrainingHistoryChart'
import RunAnalysisForm from '@/components/RunAnalysisForm'
import {display,percent} from '@/utils/display'
import {fetchLiveGraph, fetchLiveJobReport} from '@/services/live-data'

const object = (value: unknown): Record<string, unknown> =>
  value && typeof value === 'object' && !Array.isArray(value) ? (value as Record<string, unknown>) : {}

export function Evidence({title,value}:{title:string;value:unknown}) {
  return (
    <details className="evidence">
      <summary>{title}</summary>
      <pre>{JSON.stringify(value,null,2)}</pre>
    </details>
  )
}

function download(name:string,value:string,mime:string) {
  const url = URL.createObjectURL(new Blob([value],{type:mime}))
  const a = document.createElement('a')
  a.href = url
  a.download = name
  a.click()
  window.setTimeout(() => URL.revokeObjectURL(url), 1000)
}

function exportCsv(report:ResearchReport) {
  const quote = (v:unknown) => '"' + String(v ?? '').replace(/"/g, '""') + '"'
  const rows = report.runs.map(r => {
    const t = object(r.trained)
    return [r.seed, r.status, r.evaluation_status, t.success, t.path_length, t.total_reward, t.termination_reason, r.error ? JSON.stringify(r.error) : ''].map(quote).join(',')
  })
  download('rl-adpath-evaluation.csv', '\ufeffseed,status,evaluation_status,success,path_length,total_reward,termination_reason,error\r\n' + rows.join('\r\n'), 'text/csv;charset=utf-8')
}

const descriptions: Record<string, string> = {
  'Huấn luyện RL': 'Chọn điểm bắt đầu, mục tiêu và số lượt học. Python sẽ tính toán và hiển thị kết quả bên dưới.',
  'So sánh thuật toán': 'Đối chiếu Dijkstra và Q-learning trên cùng bài toán; đọc đúng mục tiêu tối ưu của từng phương pháp.',
  'Ứng viên nút thắt': 'Tìm đối tượng và hành động ảnh hưởng đến nhiều đường đã lấy mẫu.',
  'Mô phỏng khắc phục': 'So sánh trước–sau trên bản sao đồ thị, không áp dụng thay đổi lên AD Lab.',
  'Báo cáo thực nghiệm': 'Xem nguồn gốc, mọi seed đã ghi nhận và tải bằng chứng của kết quả đang xem.',
}

// App.tsx passes English route labels; the page's own logic is keyed by its original (Vietnamese) section names.
// Without this mapping /rl-training, /choke-points, /remediation and /reports silently lost their sections.
const FOCUS_KEY: Record<string, string> = {
  'RL Training': 'Huấn luyện RL', 'Choke-Point Candidates': 'Ứng viên nút thắt',
  'Remediation Simulation': 'Mô phỏng khắc phục', 'Experimental Reports': 'Báo cáo thực nghiệm',
}

export default function ResearchPage({focus: label = 'So sánh thuật toán'}: {focus?: string}) {
  const focus = FOCUS_KEY[label] ?? label
  const {selection} = useAnalysis()
  const {profile,setProfile} = useResearch()
  const live = useLiveSession()
  const [params] = useSearchParams()

  const isLive = live?.sourceMode === 'live'
  const activeDatasetId = isLive ? (live?.selection.datasetId || '') : selection.datasetId
  const activeRunId = isLive ? (live?.selection.runId || '') : ''

  return (
    <div className="workspace research-page space-y-5">
      <header className="page-heading">
        <div>
          <p className="eyebrow">THỰC NGHIỆM VÀ BẰNG CHỨNG</p>
          <h1 className="text-2xl font-bold mt-2">{label}</h1>
          <p className="text-neutral text-sm mt-2">{descriptions[focus]}</p>
        </div>
        <label className="profile-picker">
          Hồ sơ đánh giá
          <select aria-label="Hồ sơ đánh giá" value={profile} onChange={e => setProfile(e.target.value as RewardProfile)}>
            <option value="R1">R1 · Kiểm chứng chức năng</option>
            <option value="RISK_UTILITY_V1">Giá trị đường đi có xét rủi ro</option>
          </select>
        </label>
        {focus==='Huấn luyện RL'&&<Link to="/benchmark">So sánh thuật toán</Link>}
      </header>

      {activeDatasetId ? (
        <ResearchContent
          key={activeDatasetId + ':' + (isLive ? activeRunId : 'saved') + ':' + profile + ':' + focus + (params.get('candidate') ?? '')}
          focus={focus}
          isLive={isLive}
          activeDatasetId={activeDatasetId}
          activeRunId={activeRunId}
        />
      ) : (
        <p className="empty-state">
          {isLive ? 'Chưa chọn bộ dữ liệu Live API. Hãy vào trang Nguồn dữ liệu để upload hoặc chọn dataset.' : 'Chọn bộ dữ liệu để xem kết quả.'}
        </p>
      )}
    </div>
  )
}

function ResearchContent({
  focus,
  isLive,
  activeDatasetId,
  activeRunId,
}: {
  focus: string
  isLive: boolean
  activeDatasetId: string
  activeRunId: string
}) {
  const {dataset} = useAnalysis()
  const {profile,session,resume} = useResearch()
  const [saved,setSaved] = useState<ResearchReport|null>(null)
  const [liveReport,setLiveReport] = useState<ResearchReport|null>(null)
  const [liveArtifacts,setLiveArtifacts] = useState<Record<string, unknown>|null>(null)
  const [loading,setLoading] = useState(Boolean(!isLive || activeRunId))
  const [error,setError] = useState('')
  const [graph,setGraph] = useState<GraphData|null>(null)
  const [query] = useSearchParams()
  const [candidate,setCandidate] = useState(query.get('candidate') ?? '')

  useEffect(() => {
    let active = true

    if (isLive) {
      if (!activeDatasetId) {
        return
      }
      const abort = new AbortController()
      fetchLiveGraph(activeDatasetId, abort.signal)
        .then(g => { if (active) setGraph(g) })
        .catch(() => { /* graph details optional */ })

      if (activeRunId) {
        fetchLiveJobReport(activeRunId, abort.signal)
          .then(({report, artifacts}) => {
            if (active) {
              setLiveReport(report)
              setLiveArtifacts(artifacts)
            }
          })
          .catch(e => {
            if (active && !abort.signal.aborted) {
              setError(`Không thể tải kết quả lượt chạy Live: ${e instanceof Error ? e.message : String(e)}`)
            }
          })
          .finally(() => {
            if (active) setLoading(false)
          })
      }
      return () => { active = false; abort.abort() }
    } else {
      const request = profile === 'R1'
        ? dataProvider.getResearchReport(activeDatasetId)
        : dataProvider.getRiskResearchReport(activeDatasetId)

      request
        .then(r => { if (active) setSaved(r) })
        .catch(e => { if (active) setError(String(e)) })
        .finally(() => { if (active) setLoading(false) })

      dataProvider.getGraph(activeDatasetId)
        .then(g => { if (active) setGraph(g) })
        .catch(() => { /* IDs remain available */ })

      return () => { active = false }
    }
  }, [activeDatasetId, activeRunId, isLive, profile])

  const report = isLive ? (liveReport ?? session.report ?? null) : (session.report ?? saved)
  const currentArtifacts = isLive ? (liveArtifacts ?? session.artifacts) : session.artifacts
  const mode = isLive
    ? (activeRunId ? `Lượt chạy Live API ${activeRunId}` : 'Chưa có lượt chạy Live')
    : (session.report ? 'Lượt chạy ' + session.job?.run_id : 'Kết quả đã lưu')

  const label = (id: unknown) => graph?.nodes.find(n => n.id === id)?.name ?? String(id ?? 'Chưa có')
  function candidateLabel(value: unknown) {
    const c = object(value)
    const action = object(c.action)
    if (typeof action.source === 'string' && typeof action.target === 'string') {
      return label(action.source) + ' → ' + label(action.target)
    }
    return label(c.node ?? c.id)
  }

  const remed = report?.remediation.find(r => object(r.candidate).id === candidate) ?? report?.remediation[0]
  const liveAnalysisAction = (
    <section className="detail-card">
      <h2 className="font-semibold">Chạy phân tích trên dataset Live</h2>
      <p className="text-sm text-neutral mt-2">Tạo task từ chính dataset đang chọn để giữ đúng entry, target, goal và run context.</p>
      <Link className="primary-button mt-4" to="/analysis">Mở cấu hình phân tích Live</Link>
    </section>
  )

  return (
    <>
      <div className="report-source">
        <span className="status-dot"/>
        <p>Nguồn kết quả: <strong>{mode}</strong></p>
        {isLive && activeRunId && <span> · Lượt chạy trực tiếp từ backend</span>}
      </div>

      {!isLive && dataset && <QualityNotice dataset={dataset}/>}

      {focus === 'Huấn luyện RL' ? (
        <div className="training-layout">
          {isLive ? liveAnalysisAction : <RunAnalysisForm/>}
          <section className="detail-card training-preview">
            <p className="eyebrow">KẾT QUẢ ĐANG XEM</p>
            <h2 className="text-xl font-semibold mt-2">Học cách lựa chọn đường đi</h2>
            <p className="text-sm text-neutral mt-3">
              Huấn luyện tích lũy giá trị Q. Đánh giá sau học chọn hành động tham lam, giữ nguyên bảng Q và ghi nhận cả lượt thất bại.
            </p>
            {report?.risk_model ? (
              <RiskEvidence report={report} compact/>
            ) : (
              <>
                {!isLive && !session.report && <TrainingHistoryChart datasetId={activeDatasetId}/>}
                <div className="learning-flow">
                  <span>Trạng thái</span><i>→</i><span>Hành động hợp lệ</span><i>→</i><span>Phần thưởng</span><i>→</i><span>Cập nhật Q</span>
                </div>
                <p className="text-neutral text-sm">
                  Chọn hồ sơ có xét rủi ro để xem các mốc đánh giá nếu dữ liệu đã có bằng chứng tương ứng. R1 được giữ nguyên để kiểm chứng chức năng.
                </p>
                {report && (
                  <div className="report-metrics">
                    <div><small>Seed đã ghi nhận</small><strong>{report.runs.length}</strong></div>
                    <div><small>Giới hạn mỗi lượt</small><strong>{report.max_steps} bước</strong></div>
                    <div><small>Hành động ban đầu</small><strong>{display(report.trainability.initial_valid_actions)}</strong></div>
                  </div>
                )}
              </>
            )}
          </section>
        </div>
      ) : (
        isLive ? liveAnalysisAction : (
          <details className="detail-card">
            <summary>Chạy phân tích mới với bộ dữ liệu này</summary>
            <div className="mt-5"><RunAnalysisForm/></div>
          </details>
        )
      )}

      {session.job && (
        <section className="job-notice" role="status">
          <strong>Lượt chạy: {display(session.job.status)}</strong>
          <span className="text-xs break-all">Mã: {session.job.run_id}</span>
          {['running','queued'].includes(session.job.status) && <p>Bạn có thể chuyển trang; ứng dụng tiếp tục theo dõi lượt chạy này.</p>}
          {session.job.status === 'poll_error' && <button onClick={resume}>Lấy lại trạng thái lượt chạy</button>}
        </section>
      )}

      {loading && <p role="status">Đang tải báo cáo…</p>}
      {(error || session.error) && <div className="run-error" role="alert">{session.error || error}</div>}

      {!report && !loading && !error && (
        <div className="empty-state">
          <h2>Chưa có báo cáo cho lựa chọn này</h2>
          <p className="mt-3">
            {isLive ? 'Hãy tạo task và chạy phân tích ở trang Nguồn dữ liệu hoặc Huấn luyện RL.' : 'Bạn có thể chọn hồ sơ khác, chọn bộ dữ liệu mô phỏng hoặc chạy phân tích ở phía trên.'}
          </p>
        </div>
      )}

      {report && (
        <>
          <ResultContext
            label={label}
            report={report}
            origin={isLive ? (activeRunId || 'live') : (session.report ? session.job?.run_id : undefined)}
            scenario={session.report ? session.parameters?.scenarioId : undefined}
          />

          {['So sánh thuật toán','Huấn luyện RL','Báo cáo thực nghiệm'].includes(focus) && (
            <AlgorithmComparison report={report} graph={graph}/>
          )}

          {focus === 'Báo cáo thực nghiệm' && (
            <>
              <div className="report-downloads">
                <article className="detail-card">
                  <h2 className="font-semibold">Đánh giá theo seed</h2>
                  <p className="text-sm text-neutral mt-2">Xuất đúng các bản ghi đang xem, bao gồm thất bại.</p>
                  <button className="secondary-button mt-4" onClick={() => exportCsv(report)}>Tải đánh giá CSV</button>
                </article>
                <article className="detail-card">
                  <h2 className="font-semibold">Báo cáo nguồn</h2>
                  <p className="text-sm text-neutral mt-2">Giữ nguyên trường kỹ thuật và thông tin giới hạn.</p>
                  <button className="secondary-button mt-4" onClick={() => download('rl-adpath-analysis.json', JSON.stringify(report,null,2), 'application/json')}>
                    Tải báo cáo JSON
                  </button>
                </article>
                {(session.job?.status === 'completed' || (isLive && activeRunId)) && (
                  <article className="detail-card">
                    <h2 className="font-semibold">Báo cáo lượt chạy</h2>
                    <div className="flex flex-col gap-3 mt-4">
                      <a className="text-accent" href={`/api/jobs/${session.job?.run_id || activeRunId}/artifacts/benchmark.csv`} download>
                        Tải bảng so sánh CSV
                      </a>
                      <a className="text-accent" href={`/api/jobs/${session.job?.run_id || activeRunId}/artifacts/research_report.html`} download>
                        Tải báo cáo HTML
                      </a>
                    </div>
                  </article>
                )}
              </div>
              <RiskEvidence report={report}/>
            </>
          )}

          {['So sánh thuật toán','Huấn luyện RL','Báo cáo thực nghiệm'].includes(focus) && (
            <details open className="detail-card">
              <summary className="text-xl font-semibold cursor-pointer flex items-center justify-between">
                <span>Đánh giá độc lập theo từng seed ({report.runs.length} hạt giống)</span>
                <span className="text-xs text-neutral font-normal">Nhấn để thu gọn/mở rộng</span>
              </summary>
              <p className="text-sm text-neutral my-3">
                Mỗi seed được giữ lại, kể cả không đạt đích hoặc có lỗi. Không suy ra hội tụ từ một lần thành công.
              </p>
              <div className="overflow-auto">
                <table>
                  <thead>
                    <tr>
                      {['Seed','Trạng thái','Đánh giá','Số lượt đã ghi / cấu hình','Đạt mục tiêu','Số hành động','Phần thưởng','Lý do kết thúc / lỗi'].map(s => <th key={s}>{s}</th>)}
                    </tr>
                  </thead>
                  <tbody>
                    {report.runs.map((r,i) => {
                      const t = object(r.trained)
                      return (
                        <tr key={i}>
                          {[r.seed, r.status, r.evaluation_status, r.recorded_episodes ?? r.configured_episodes, t.success, t.path_length, t.total_reward, t.termination_reason ?? r.error].map((v,j) => (
                            <td key={j}>{display(v)}</td>
                          ))}
                        </tr>
                      )
                    })}
                  </tbody>
                </table>
              </div>
            </details>
          )}

          {focus === 'Ứng viên nút thắt' && (
            <>
              <div className="report-metrics">
                <div><small>Đường hợp lệ duy nhất</small><strong>{display(report.security_choke_points.unique_paths)}</strong></div>
                <div><small>Phạm vi</small><strong>Một cặp nguồn–đích</strong></div>
                <div><small>Cách hiểu độ bao phủ</small><strong>Tần suất trên mẫu</strong></div>
              </div>
              <section className="detail-card">
                <h2 className="text-xl font-semibold">Điểm xuất hiện trên nhiều đường</h2>
                <p className="text-sm text-neutral my-3">
                  Xếp hạng theo tập đường đã lấy mẫu, chưa chứng minh nút thắt toàn cục. Khảo sát: {display(report.trainability.status)}. Cắt bớt mẫu: {display(object(report.security_choke_points.sampling).truncated)}. Giới hạn số đường: {display(object(report.security_choke_points.sampling).max_unique_paths)}.
                </p>
                <div className="overflow-auto">
                  <table>
                    <thead>
                      <tr>
                        <th>Ứng viên</th>
                        <th>Loại</th>
                        <th>Đường có chứa ứng viên</th>
                        <th>Độ bao phủ</th>
                        <th>Khắc phục</th>
                      </tr>
                    </thead>
                    <tbody>
                      {(report.security_choke_points.ranking as Record<string,unknown>[]|undefined)?.map(c => (
                        <tr key={String(c.id)}>
                          <td>{candidateLabel(c)}</td>
                          <td>{display(c.kind)}</td>
                          <td>{display(c.paths_affected)} / {display(c.unique_path_denominator)}</td>
                          <td>{percent(c.path_coverage)}<div className="coverage-bar"><i style={{width:percent(c.path_coverage)}}/></div></td>
                          <td>
                            {report.remediation.some(r => object(r.candidate).id === c.id) ? (
                              <Link className="text-accent" to={'/remediation?candidate=' + encodeURIComponent(String(c.id))}>
                                Đã mô phỏng · Xem tác động →
                              </Link>
                            ) : (
                              <span className="text-neutral">Chưa có mô phỏng</span>
                            )}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </section>
            </>
          )}

          {focus === 'Mô phỏng khắc phục' && (
            <>
              <p className="notice">
                Chỉ dùng bản sao đồ thị và xây lại tập hành động. Chính sách cũ được đánh giá với hành động hợp lệ, chưa huấn luyện lại.
              </p>
              {remed ? (
                <>
                  <label className="profile-picker">
                    Ứng viên khắc phục
                    <select aria-label="Ứng viên khắc phục" value={String(object(remed.candidate).id)} onChange={e => setCandidate(e.target.value)}>
                      {report.remediation.map(r => (
                        <option key={String(object(r.candidate).id)} value={String(object(r.candidate).id)}>
                          {candidateLabel(r.candidate)}
                        </option>
                      ))}
                    </select>
                  </label>
                  <RemediationEvidence remediation={remed} before={object(remed.before_dijkstra ?? report.dijkstra)} risk={!!report.risk_model}/>
                  {report.risk_model && <RiskEvidence report={report}/>}
                </>
              ) : (
                <p className="empty-state">Báo cáo này chưa có ứng viên khắc phục đã mô phỏng.</p>
              )}
              <section className="detail-card">
                <h2 className="text-xl font-semibold">Bằng chứng trước–sau</h2>
                <div className="overflow-auto mt-4">
                  <table>
                    <thead>
                      <tr>
                        <th>Ứng viên</th>
                        <th>Tìm đường sau thay đổi</th>
                        <th>Số bước thay thế</th>
                        <th>Chính sách cũ đạt đích</th>
                      </tr>
                    </thead>
                    <tbody>
                      {report.remediation.map((r,i) => (
                        <tr key={i}>
                          <td>{candidateLabel(r.candidate)}</td>
                          <td>{reachability(object(r.after_dijkstra))}</td>
                          <td>{display(object(r.after_dijkstra).path_length)}</td>
                          <td>{display(object(r.old_policy_evaluation).success)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </section>
            </>
          )}

          <details className="detail-card technical-evidence">
            <summary>Phạm vi và bằng chứng kỹ thuật gốc</summary>
            <p className="mt-3 break-all">Nguồn: {report.source_id} → Đích: {report.target_id}</p>
            <p className="text-sm text-neutral mt-2">{report.objective_note}</p>
            <p className="text-sm text-neutral mt-2">{report.limitations.join(' · ')}</p>
            <Evidence title="So sánh ngẫu nhiên / chưa học / đã học" value={report.summary}/>
            <Evidence title="Mốc Dijkstra" value={{dijkstra:report.dijkstra}}/>
            <Evidence title="Khả năng huấn luyện" value={report.trainability}/>
            <Evidence title="Điểm nghẽn và khắc phục" value={{chokes:report.security_choke_points, remediation:report.remediation}}/>
            <Evidence title="Tất cả seed, giá trị Q và hành động" value={report.runs}/>
          </details>
        </>
      )}

      {currentArtifacts && <Evidence title="Tệp kết quả lượt chạy" value={currentArtifacts}/>}
    </>
  )
}
