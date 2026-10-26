import type {Dataset} from '@/types'
export default function TrainingMetrics({dataset}: {dataset?: Dataset}) {
  const m=dataset?.trainingMetrics
  if(!m)return <p className="text-neutral text-sm">Chưa có số liệu huấn luyện</p>
  return <section className="text-sm space-y-2" aria-label="Số liệu huấn luyện">
    <h3 className="font-bold">Số liệu huấn luyện đã lưu</h3>
    <p>Hạt giống ngẫu nhiên (seed): {m.seed??'Chưa có'} · Số lượt đã ghi: {m.recordedEpisodes} · Số lượt cấu hình: {m.configuredEpisodes??'Chưa có'}</p>
    <p>Lượt huấn luyện đạt mục tiêu: {(100*m.successRate).toFixed(1)}% · Phần thưởng trung bình: {m.meanReward.toFixed(2)} · Phần thưởng lượt cuối: {m.lastReward}</p>
    <p className="text-neutral">Số liệu này bao gồm hành động khám phá trong huấn luyện. Kết quả đánh giá chính sách tham lam và BFS được trình bày riêng. Chưa đo thời điểm hội tụ.</p>
  </section>
}
