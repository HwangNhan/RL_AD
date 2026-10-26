import {useEffect,useState} from 'react'
import {dataProvider} from '@/services/artifact-data-provider'
export default function TrainingHistoryChart({datasetId}:{datasetId:string}) {
  const [history,setHistory]=useState<{episode:number;episode_return:number}[]|null>(null)
  useEffect(()=>{let live=true;dataProvider.getTrainingHistory(datasetId).then(h=>{if(live)setHistory(h)}).catch(()=>{if(live)setHistory([])});return ()=>{live=false}},[datasetId])
  if(!history?.length)return <p className="text-sm text-neutral mt-5">{history?'Chưa có lịch sử huấn luyện R1 đã xuất.':'Đang tải lịch sử huấn luyện R1…'}</p>
  const low=Math.min(0,...history.map(p=>p.episode_return)),high=Math.max(1,...history.map(p=>p.episode_return)),maxEpisode=Math.max(1,...history.map(p=>p.episode))
  return <figure className="mt-5"><h3 className="text-sm font-semibold">Lịch sử huấn luyện R1 đã xuất</h3><svg viewBox="0 0 800 240" role="img" aria-label="Phần thưởng từng lượt huấn luyện R1" className="w-full"><path d="M55 20V200H750" fill="none" stroke="var(--muted)"/><text x="5" y="30" fill="var(--muted)" fontSize="11">{high.toFixed(1)}</text><text x="5" y="200" fill="var(--muted)" fontSize="11">{low.toFixed(1)}</text><polyline points={history.map(p=>`${55+p.episode/maxEpisode*690},${200-(p.episode_return-low)/(high-low)*170}`).join(' ')} fill="none" stroke="var(--chart)" strokeWidth="1.3"/><text x="55" y="225" fill="var(--muted)" fontSize="11">Lượt 0</text><text x="670" y="225" fill="var(--muted)" fontSize="11">{maxEpisode} lượt</text></svg><figcaption className="text-xs text-neutral leading-6">{history.length} lượt được ghi trong bản xuất R1. Bao gồm hành động khám phá; đây không phải đường đánh giá độc lập hoặc tiêu chí hội tụ.</figcaption></figure>
}
