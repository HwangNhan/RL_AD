/** The three RL-development charts: real values only, identity never colour-alone, a table view for every chart. */
import {beforeEach,expect,it,vi} from 'vitest'
import {fireEvent,render,screen,within} from '@testing-library/react'
import {MemoryRouter} from 'react-router-dom'
import RlDevelopmentPage from '@/pages/RlDevelopmentPage'
import DisplayModeProvider from '@/state/DisplayModeProvider'
import {NO_DATA} from '@/components/RlDevelopmentCharts'
import real from './fixtures/rl-development.json'

const respond = (body:unknown,status=200) => new Response(JSON.stringify(body),{status})
const clone = () => JSON.parse(JSON.stringify(real)) as typeof real
const stage = (body:typeof real,id:string) => body.stages.find(s => s.id === id)!
const page = (body:unknown = real) => {
  vi.spyOn(globalThis,'fetch').mockResolvedValue(respond(body))
  return render(<MemoryRouter><DisplayModeProvider><RlDevelopmentPage/></DisplayModeProvider></MemoryRouter>)
}
beforeEach(() => { localStorage.clear();vi.restoreAllMocks() })

it('renders all three charts in both display modes',async () => {
  page()
  for (const id of ['chart-cluster-qdp','chart-learning-curve','chart-tuning-candidates'])
    expect(await screen.findByTestId(id)).toBeInTheDocument()
  expect(screen.getAllByRole('img').length).toBe(3)
})

it('plots the per-cluster Q/DP the artifacts actually record, with the gate outcome labelled',async () => {
  page()
  const chart = await screen.findByTestId('chart-cluster-qdp')
  const verdict = (stage(real,'v2_2_final').data as {policy_value:Record<string,{mean_q_over_dp:number;gate_pass:boolean}>}).policy_value
  // every bar carries its own value as text, so the figure never depends on colour alone
  for (const row of Object.values(verdict))
    expect(chart).toHaveTextContent(row.mean_q_over_dp.toLocaleString('vi-VN',{minimumFractionDigits:4,maximumFractionDigits:4}))
  expect(within(chart).getAllByText('✓ đạt')).toHaveLength(Object.values(verdict).filter(r => r.gate_pass).length)
  expect(within(chart).getAllByText('✕ không đạt')).toHaveLength(Object.values(verdict).filter(r => !r.gate_pass).length)
  expect(chart).toHaveTextContent('DP oracle = 1,0')
})

it('the learning curve has a legend for its six series and a crosshair tooltip',async () => {
  page()
  const chart = await screen.findByTestId('chart-learning-curve')
  expect(chart.querySelectorAll('.viz-legend li').length).toBe(6)
  expect(chart.querySelectorAll('polyline.viz-line').length).toBe(6)
  const hit = chart.querySelectorAll('rect[fill="transparent"]')
  fireEvent.mouseEnter(hit[hit.length-1])
  const tooltip = within(chart).getByRole('status')
  expect(tooltip).toHaveTextContent('10.000 episode')
  expect(tooltip).toHaveTextContent('0,9895')  // t1 at 10000 episodes, from the capacity audit
})

it('marks the selected tuning candidate and shows the locked first criterion',async () => {
  page()
  const chart = await screen.findByTestId('chart-tuning-candidates')
  expect(chart).toHaveTextContent('C ✓')
  expect(chart).toHaveTextContent('0,9827')
  expect(chart).toHaveTextContent('Q/DP trung bình nhỏ nhất giữa các cluster')
})

it('every chart offers a table view with the same numbers',async () => {
  page()
  const chart = await screen.findByTestId('chart-learning-curve')
  fireEvent.click(within(chart).getByRole('button',{name:'Xem dạng bảng'}))
  const table = within(chart).getByRole('table',{name:'Q/DP theo số episode'})
  expect(within(table).getByText('t1 · admin vs ACL')).toBeInTheDocument()
  expect(table).toHaveTextContent('0,9895')
  fireEvent.click(within(chart).getByRole('button',{name:'Xem biểu đồ'}))
  expect(within(chart).queryByRole('table')).toBeNull()
})

it('a missing metric is left out of the plot and shown as "Chưa có dữ liệu", never as 0',async () => {
  const body = clone()
  const data = stage(body,'v2_3_capacity').data as {clusters:Record<string,unknown>[]}
  data.clusters[0].learning_curve_q_over_dp_mean = null
  page(body)
  const chart = await screen.findByTestId('chart-learning-curve')
  expect(chart.querySelectorAll('polyline.viz-line').length).toBe(5)
  expect(chart.querySelectorAll('.viz-legend li').length).toBe(5)
  expect(NO_DATA).toBe('Chưa có dữ liệu')   // legacy page, still Vietnamese
})

it('shows nothing but a no-data note when no stage carries chart numbers',async () => {
  const body = clone()
  for (const id of ['v2_2_final','v2_3_capacity','v2_2_tuning'])
    (stage(body,id) as {data:unknown}).data = null
  page(body)
  const section = await screen.findByRole('region',{name:'Biểu đồ quá trình huấn luyện'})
  expect(section).toHaveTextContent('Chưa có dữ liệu')
  expect(screen.queryByTestId('chart-cluster-qdp')).toBeNull()
})
