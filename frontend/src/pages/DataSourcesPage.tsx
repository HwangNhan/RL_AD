import {useState} from 'react'
import {useAnalysis} from '@/state/analysis-context'
import {useLiveSession} from '@/state/live-context'
import type {Dataset} from '@/types'
import QualityNotice from '@/components/QualityNotice'
import TrainingMetrics from '@/components/TrainingMetrics'
import UploadWorkspace from '@/components/UploadWorkspace'
import {datasetName,display} from '@/utils/display'

export default function DataSourcesPage() {
  const {datasets,selectDataset} = useAnalysis()
  const live = useLiveSession()
  const isLive = live?.sourceMode === 'live'
  const [detail,setDetail] = useState<Dataset|null>(null)

  return (
    <div className="workspace space-y-6">
      <header>
        <p className="eyebrow">NGUỒN GỐC VÀ MỨC ĐỘ SẴN SÀNG</p>
        <h1 className="text-2xl font-bold mt-2">Nguồn dữ liệu</h1>
        <p className="text-neutral text-sm mt-2">
          Phân biệt bản trích xuất trực tiếp qua Live API với các snapshot A3 đã kiểm chứng lưu sẵn.
        </p>
      </header>

      {isLive ? (
        <section aria-label="Không gian làm việc trực tiếp">
          <UploadWorkspace />
        </section>
      ) : (
        <>
          <h2 className="text-lg font-semibold">Bản A3 đã export · kết quả kiểm chứng trước đó</h2>
          <div className="grid md:grid-cols-2 xl:grid-cols-3 gap-4">
            {datasets.map(ds => (
              <article key={ds.id} className="detail-card">
                <p className="eyebrow">{ds.isFixture ? 'KIỂM THỬ · DỮ LIỆU MÔ PHỎNG' : display(ds.type)}</p>
                <h2 className="text-lg font-semibold mt-2">{datasetName(ds)}</h2>
                <p className="text-xs text-neutral mt-2">
                  Vai trò: {display(ds.provenanceDetails?.role)} · Mã bộ dữ liệu: {ds.id} · Giai đoạn {display(ds.maturity)}
                </p>
                <p className="text-sm mt-4">
                  {display(ds.nodeCount)} node đồ thị · {display(ds.edgeCount)} quan hệ<br/>
                  {display(ds.actionCount)} action trong catalog · {ds.precomputedPathCount} kết quả đã lưu
                </p>
                <p className="text-sm text-neutral mt-3">
                  Toàn vẹn: {ds.integrityPassed === undefined ? 'Chưa kiểm tra' : ds.integrityPassed ? 'Đạt' : 'Không đạt'} · Chất lượng: {display(ds.validationStatus)}
                </p>
                <div className="flex flex-wrap gap-3 mt-4">
                  <button onClick={() => setDetail(ds)}>Xem chi tiết · {datasetName(ds)}</button>
                  <button className="text-accent" onClick={() => selectDataset(ds.id)}>Chọn bộ dữ liệu</button>
                </div>
              </article>
            ))}
            <details className="detail-card border-dashed">
              <summary>Mở rộng sau: ADSynth</summary>
              <p className="text-sm text-neutral mt-3">
                Chưa nạp. Chỉ mở rộng sau khi tích hợp AD Lab ổn định và xác định ngân sách tài nguyên.
              </p>
            </details>
          </div>

          {detail && (
            <section className="detail-card space-y-4" aria-label="Chi tiết bộ dữ liệu">
              <div className="flex justify-between gap-3">
                <h2 className="text-xl font-semibold">{datasetName(detail)} · Nguồn gốc dữ liệu</h2>
                <button onClick={() => setDetail(null)}>Đóng chi tiết</button>
              </div>
              <QualityNotice dataset={detail}/>
              <TrainingMetrics dataset={detail}/>
              <dl className="grid md:grid-cols-2 gap-4 text-sm">
                <div>
                  <dt className="text-neutral">Tài khoản thu thập</dt>
                  <dd>{display(detail.provenanceDetails?.collection?.collector_account)}</dd>
                </div>
                <div>
                  <dt className="text-neutral">Máy thu thập</dt>
                  <dd>{display(detail.provenanceDetails?.collection?.collector_host)}</dd>
                </div>
                <div>
                  <dt className="text-neutral">Thời gian thu thập (UTC)</dt>
                  <dd>{display(detail.provenanceDetails?.collection?.utc_started)} → {display(detail.provenanceDetails?.collection?.utc_completed)}</dd>
                </div>
                <div>
                  <dt className="text-neutral">Phiên bản SharpHound / mã thoát</dt>
                  <dd>{display(detail.provenanceDetails?.collection?.sharphound_version)} / {display(detail.provenanceDetails?.collection?.exit_code)}</dd>
                </div>
              </dl>
              <p className="text-xs text-neutral break-all">Thư mục kết quả: {detail.provenance}</p>
              <details className="text-sm">
                <summary>Siêu dữ liệu thu thập gốc</summary>
                <pre className="text-xs whitespace-pre-wrap break-all mt-3">
                  {JSON.stringify(detail.provenanceDetails, null, 2)}
                </pre>
              </details>
              <details>
                <summary>Cảnh báo, giới hạn và kết luận cho phép · bản gốc</summary>
                <pre className="text-xs whitespace-pre-wrap mt-3">
                  {JSON.stringify({
                    warnings: detail.warnings,
                    limitations: detail.knownLimitations,
                    allowedClaims: detail.allowedClaims,
                    disallowedClaims: detail.disallowedClaims
                  }, null, 2)}
                </pre>
              </details>
            </section>
          )}
        </>
      )}
    </div>
  )
}
