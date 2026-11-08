import {useRef,useState} from 'react'
import {fixed} from '@/services/rl-training-evidence'

export interface Series {label:string;color:string;dashed?:boolean;points:{x:number;y:number}[]}

/** Line chart on a logarithmic episode axis, one y-scale, recessive grid, hover crosshair. A table of the same values sits beside every use. */
export function CurveChart({series,title,yLabel,domain,height=280,compact=false,labelLast=true}:{series:Series[];title:string;yLabel?:string;domain?:[number,number];height?:number;compact?:boolean;labelLast?:boolean}) {
  const box = useRef<SVGSVGElement>(null)
  const [hover,setHover] = useState<number|null>(null)
  const width = compact ? 360 : 760
  const margin = {left:compact ? 38 : 56,right:compact ? 34 : 70,top:14,bottom:compact ? 26 : 44}
  const xs = [...new Set(series.flatMap(s => s.points.map(p => p.x)))].sort((a,b) => a - b)
  const ys = series.flatMap(s => s.points.map(p => p.y))
  const span = domain ?? [Math.floor(Math.min(...ys) / 5) * 5,Math.ceil(Math.max(...ys) / 5) * 5] as [number,number]
  const low = Math.log10(xs[0]),high = Math.log10(xs[xs.length - 1])
  const X = (x:number) => margin.left + (Math.log10(x) - low) / ((high - low) || 1) * (width - margin.left - margin.right)
  const Y = (y:number) => margin.top + (span[1] - y) / ((span[1] - span[0]) || 1) * (height - margin.top - margin.bottom)
  const step = (span[1] - span[0]) > 30 ? 10 : 5
  const ticks:number[] = []
  for (let t = Math.ceil(span[0] / step) * step; t <= span[1]; t += step) ticks.push(t)
  const move = (event:React.MouseEvent) => {
    const rect = box.current?.getBoundingClientRect()
    if (!rect || !rect.width) return
    const at = (event.clientX - rect.left) / rect.width * width
    setHover(xs.reduce((best,x) => Math.abs(X(x) - at) < Math.abs(X(best) - at) ? x : best,xs[0]))
  }
  const tipLeft = hover === null ? 0 : X(hover) / width * 100
  return <figure className="te-chart" aria-label={title}>
    <figcaption>{title}</figcaption>
    {series.length > 1 && <ul className="te-legend">{series.map(s => <li key={s.label}><i style={{borderTopColor:s.color,borderTopStyle:s.dashed ? 'dashed' : 'solid'}}/>{s.label}</li>)}</ul>}
    <div className="te-plot" onMouseMove={move} onMouseLeave={() => setHover(null)}>
      <svg ref={box} viewBox={`0 0 ${width} ${height}`} role="img" aria-label={`${title}. Giá trị có trong bảng đi kèm.`}>
        {ticks.map(t => <g key={t}><line x1={margin.left} x2={width - margin.right} y1={Y(t)} y2={Y(t)} className="te-grid"/><text x={margin.left - 7} y={Y(t) + 4} textAnchor="end" className="te-axis">{t}</text></g>)}
        {xs.map(x => <text key={x} x={X(x)} y={height - margin.bottom + 17} textAnchor="middle" className="te-axis">{x >= 1000 ? `${x / 1000}k` : x}</text>)}
        {!compact && <text x={(margin.left + width - margin.right) / 2} y={height - 6} textAnchor="middle" className="te-axis">Số episode huấn luyện (thang log)</text>}
        {yLabel && !compact && <text transform={`translate(13 ${(margin.top + height - margin.bottom) / 2}) rotate(-90)`} textAnchor="middle" className="te-axis">{yLabel}</text>}
        {hover !== null && <line x1={X(hover)} x2={X(hover)} y1={margin.top} y2={height - margin.bottom} className="te-cross"/>}
        {series.map(s => <g key={s.label}>
          <polyline fill="none" stroke={s.color} strokeWidth={2} strokeDasharray={s.dashed ? '6 4' : undefined} points={s.points.map(p => `${X(p.x)},${Y(p.y)}`).join(' ')}/>
          {!s.dashed && s.points.map(p => <circle key={p.x} cx={X(p.x)} cy={Y(p.y)} r={4} fill={s.color} stroke="var(--surface-panel)" strokeWidth={2}/>)}
          {labelLast && s.points.length > 0 && <text x={X(s.points[s.points.length - 1].x) + 7} y={Y(s.points[s.points.length - 1].y) + 4} className="te-label">{fixed(s.points[s.points.length - 1].y,2)}</text>}
        </g>)}
      </svg>
      {hover !== null && <div className="te-tip" style={{left:`${tipLeft}%`,transform:tipLeft > 60 ? 'translateX(-105%)' : 'translateX(8px)'}} role="status">
        <strong>{hover.toLocaleString('en-US')} episode</strong>
        {series.map(s => {const point = s.points.find(p => p.x === hover);return point ? <span key={s.label}><i style={{background:s.color}}/>{s.label}: {fixed(point.y,2)}</span> : null})}
      </div>}
    </div>
  </figure>
}

/** Horizontal magnitude bars with a direct label. `reference` draws one dashed line, for instance the control value. */
export function Bars({rows,title,format,reference,referenceLabel}:{rows:{label:string;value:number;color:string}[];title:string;format:(value:number) => string;reference?:number;referenceLabel?:string}) {
  const top = Math.max(...rows.map(r => r.value),reference ?? 0) || 1
  return <figure className="te-chart" aria-label={title}>
    <figcaption>{title}</figcaption>
    {reference !== undefined && <p className="te-note">Đường đứt nét: {referenceLabel}</p>}
    <div className="te-bars">
      {rows.map(r => <div key={r.label} className="te-bar-row" title={`${r.label}: ${format(r.value)}`}>
        <span className="te-bar-label">{r.label}</span>
        <span className="te-bar-track">
          <i style={{width:`${r.value / top * 100}%`,background:r.color}}/>
          {reference !== undefined && <b style={{left:`${reference / top * 100}%`}}/>}
        </span>
        <span className="te-bar-value">{format(r.value)}</span>
      </div>)}
    </div>
  </figure>
}
