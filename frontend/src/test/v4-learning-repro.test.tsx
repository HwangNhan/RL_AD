import {expect,it,vi,afterEach} from 'vitest'
import {fireEvent,render,screen,waitFor,within} from '@testing-library/react'
import {MemoryRouter} from 'react-router-dom'
import ResearchV4ResultsPage from '@/pages/ResearchV4ResultsPage'
import FIXTURE from './fixtures/v4-final-results.json'
import LEARNING from './fixtures/v4-learning-repro.json'
import {VERDICT_WORDS} from './verdict-words'
import type {FinalResultsV4,LearningRepro} from '@/services/rl-final-v4'

// Both fixtures are verbatim dumps of the real API responses (served correction-1 + supplementary 15-run set).
const SPECULATIVE=/converge|optimal|absolutely stable|estimated|probably|certainly|615\/615 reproduced/i
const clone=<T,>(x:T):T=>JSON.parse(JSON.stringify(x))

function mockFetch(results:unknown,learning:{status:number;body:unknown}){
  vi.stubGlobal('fetch',vi.fn(async(url:string)=>{
    const {status,body}=String(url).includes('learning-repro')?learning:{status:200,body:results}
    return {ok:status>=200&&status<300,status,json:async()=>body} as Response
  }))
}
afterEach(()=>vi.unstubAllGlobals())

it('descriptive table shows task/job/run counts and four-number summaries taken from the response',async()=>{
  const custom=clone(FIXTURE) as unknown as FinalResultsV4
  custom.descriptiveTable.profiles.GPO_PROFILE.return.dijkstra.median=12.345
  custom.descriptiveTable.profiles.ACL_PROFILE.differences.q_minus_greedy.tasks_zero=7
  mockFetch(custom,{status:200,body:LEARNING})
  render(<MemoryRouter><ResearchV4ResultsPage/></MemoryRouter>)
  await waitFor(()=>expect(screen.getByTestId('descriptive-table')).toBeInTheDocument())
  const table=screen.getByTestId('descriptive-table')
  for(const p of ['ACL','KERBEROS','GPO','MIXED','FULL']) expect(within(table).getByText(p)).toBeInTheDocument()
  expect(table.querySelector('[data-profile="GPO_PROFILE"]')!.textContent).toContain('12.345')
  const acl=[...table.querySelector('[data-profile="ACL_PROFILE"]')!.querySelectorAll('td')].map(c=>c.textContent)
  expect(acl.slice(1,4)).toEqual(['10','30','150'])  // task, job, runs
  expect(screen.getByTestId('descriptive-diff-table').querySelector('[data-profile="ACL_PROFILE"]')!.textContent).toContain('/7/')
  const section=screen.getByTestId('descriptive-section').textContent ?? ''
  expect(section).toMatch(/Results on the simulation model/)
  expect(section).toMatch(/reward points/)
  expect(section).toContain(String(custom.descriptiveTable.zero_tolerance))
})

it('supplementary section: label, computed reproduction summary, identities and four traceable charts',async()=>{
  mockFetch(FIXTURE,{status:200,body:LEARNING})
  const {container}=render(<MemoryRouter><ResearchV4ResultsPage/></MemoryRouter>)
  await waitFor(()=>expect(screen.getByTestId('learning-section')).toBeInTheDocument())
  expect(screen.getByTestId('learning-label').textContent).toBe('Chẩn đoán học bổ sung — 15 lượt, không thuộc bộ 615 lượt gốc.')
  const s=(LEARNING as unknown as LearningRepro).summary
  expect(screen.getByTestId('repro-summary').textContent).toContain(`${s.qShaMatch}/${s.runs} runs match the Q SHA`)
  expect(screen.getByTestId('repro-table').querySelectorAll('tbody tr')).toHaveLength(15)
  for(const id of ['chart-train-reward','chart-expected-return','chart-p-goal','chart-dp-gap']){
    const fig=screen.getByTestId(id)
    expect(fig.querySelectorAll('g[data-series]')).toHaveLength(4)  // 3 manifests + labelled mean
    const titles=[...fig.querySelectorAll('circle title')].map(t=>t.textContent ?? '')
    expect(titles.length).toBeGreaterThan(0)
    expect(titles.every(t=>/runs\/task\d+_m\d+_q\d+\/checkpoints\/ep_\d{5}\.pkl\.gz/.test(t))).toBe(true)
  }
  expect(screen.getByTestId('chart-train-reward').textContent).toMatch(/exploring/)
  expect(container.textContent).toMatch(/not variation across Q seeds/)
  expect(container.textContent).not.toMatch(VERDICT_WORDS)
  expect(container.textContent).not.toMatch(SPECULATIVE)
  fireEvent.click(screen.getByRole('button',{name:'FULL'}))
  const titles=[...screen.getByTestId('chart-expected-return').querySelectorAll('circle title')].map(t=>t.textContent ?? '')
  expect(titles.every(t=>t.startsWith('task40_'))).toBe(true)
})

it('a mismatch is shown as it is, not as 15/15',async()=>{
  const custom=clone(LEARNING) as unknown as LearningRepro
  custom.comparison[4].qShaMatch=false
  custom.summary.qShaMatch=14
  mockFetch(FIXTURE,{status:200,body:custom})
  render(<MemoryRouter><ResearchV4ResultsPage/></MemoryRouter>)
  await waitFor(()=>expect(screen.getByTestId('repro-summary')).toBeInTheDocument())
  expect(screen.getByTestId('repro-summary').textContent).toContain('14/15 runs match the Q SHA')
  expect(screen.getByTestId('repro-table').querySelector(`[data-run="${custom.comparison[4].runId}"]`)!.textContent).toContain('Mismatch')
})

it('supplement unavailable: research numbers still shown, supplement says "No Data" with the reason',async()=>{
  mockFetch(FIXTURE,{status:503,body:{detail:{code:'learning_repro_integrity_failed',reason:'manifest:missing'}}})
  render(<MemoryRouter><ResearchV4ResultsPage/></MemoryRouter>)
  await waitFor(()=>expect(screen.getByTestId('learning-unavailable')).toBeInTheDocument())
  expect(screen.getByTestId('learning-unavailable').textContent).toMatch(/No Data \(learning_repro_integrity_failed · manifest:missing\)/)
  expect(screen.getByTestId('return-table')).toBeInTheDocument()
  expect(screen.getByTestId('descriptive-table')).toBeInTheDocument()
})

it('reproduction wording: Q SHA and row JSON reported separately; 765 checkpoints belong to the 15 supplementary runs',async()=>{
  mockFetch(FIXTURE,{status:200,body:LEARNING})
  const {container}=render(<MemoryRouter><ResearchV4ResultsPage/></MemoryRouter>)
  await waitFor(()=>expect(screen.getByTestId('learning-section')).toBeInTheDocument())
  const summary=screen.getByTestId('repro-summary').textContent ?? ''
  expect(summary).toMatch(/runs match the Q SHA/)
  expect(summary).toMatch(/result-row JSON equal to the original \(normalised JSON comparison; files are not compared byte by byte\)/)
  expect(container.textContent).not.toMatch(/identical files|byte-identical/i)
  expect(within(screen.getByTestId('repro-table')).getByRole('columnheader',{name:'Result Row (JSON)'})).toBeInTheDocument()
  expect(screen.getByTestId('learning-heading').textContent).toMatch(/765 checkpoints = 15 runs × 51; not the checkpoint history of the original 615 runs/)
})
