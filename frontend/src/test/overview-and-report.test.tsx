/** Overview tiles report the newest completed run (not just this session's selection), and the downloadable
 *  report is built from the result itself. */
import {beforeEach,expect,it,vi} from 'vitest'
import {render,screen} from '@testing-library/react'
import {MemoryRouter} from 'react-router-dom'
import OverviewPage from '@/pages/OverviewPage'
import LiveProvider from '@/state/LiveProvider'
import AnalysisProvider from '@/state/AnalysisProvider'
import DisplayModeProvider from '@/state/DisplayModeProvider'
import {buildAnalysisReport,reportFilename} from '@/utils/analysis-report'

const DATASET = 'UP_demo'
const RUN = 'a'.repeat(32)
const json = (body:unknown,status=200) => new Response(JSON.stringify(body),{status})
const dataset = {id:DATASET,sourceZipName:'v22_ext.zip',nodeCount:1147,edgeCount:5628,actionCount:22848,
  validationStatus:'validated_pending_review',importTimestamp:'2026-10-26T08:05:26+00:00',sha256:'c'.repeat(64)}
const historyRow = {runId:RUN,datasetId:DATASET,status:'completed',analysisLevel:'adaptive_comparison',
  comparisonStatus:'eligible',chokePointCount:7,qOverDp:0.989531,finishedAt:'2026-10-26T08:09:24+00:00'}

function mock(runs:unknown[]) {
  vi.spyOn(globalThis,'fetch').mockImplementation(async input => {
    const url = String(input)
    if (url === `/api/datasets/${DATASET}`) return json(dataset)
    if (url === '/api/datasets') return json([dataset])
    if (url === '/api/analysis/history') return json({runs})
    return json({detail:'unexpected '+url},404)
  })
}
function page() {
  localStorage.setItem('rladpath-live-selection-v2',
    JSON.stringify({datasetId:DATASET,taskId:'',runId:'',artifactStatus:'empty'}))
  return render(<MemoryRouter><DisplayModeProvider><LiveProvider><AnalysisProvider>
    <OverviewPage/></AnalysisProvider></LiveProvider></DisplayModeProvider></MemoryRouter>)
}
beforeEach(() => { localStorage.clear();vi.restoreAllMocks() })

it('fills the tiles from the newest completed run even with no run selected in the session',async () => {
  mock([historyRow])
  page()
  expect(await screen.findByText('Completed')).toBeInTheDocument()
  expect(screen.getByText('Trained · Valid Replay')).toBeInTheDocument()
  expect(screen.getByText('Q/DP 0,9895')).toBeInTheDocument()
  expect(screen.getByText('7 Candidates')).toBeInTheDocument()
  expect(screen.getByRole('link',{name:'View Latest Result'})).toHaveAttribute('href',`/results/${RUN}`)
  expect(screen.queryByText('Chưa có')).toBeNull()
})

it('says plainly that nothing has run yet, instead of a bare "Chưa có"',async () => {
  mock([])
  page()
  expect(await screen.findAllByText('Not Run')).toHaveLength(3)
  expect(screen.queryByRole('link',{name:'View Latest Result'})).toBeNull()
})

it('sends the main action to the Goal A v4 Data & Analysis flow, never to the legacy /analysis workspace',async () => {
  mock([])
  page()
  const cta = await screen.findByRole('link',{name:/Start Analysis|Select Dataset/})
  expect(cta).toHaveAttribute('href','/data')
})

it('has no Rollback A3 tile and no hardcoded result claim',async () => {
  mock([historyRow])
  page()
  await screen.findByText('Completed')
  expect(screen.queryByText('Rollback A3')).toBeNull()
  expect(document.body.textContent).not.toMatch(/93\.0000|0\/30\/0/)
})

// ------------------------------------------------------------------ report generator

const result = {
  contract_version:'RL_ADPATH_V2_2_UNIFIED',run_id:RUN,analysis_level:'adaptive_comparison',
  ground_truth_status:'complete',
  dataset:{dataset_id:DATASET,entry_name:'EX01U2',target_name:'EX01HVCOMPUTER',goal_mode:'OBJECT_CONTROL',horizon:8},
  integrity:{risk_frozen:true,q_frozen:true,risk_freeze_sha256:'2b'.repeat(32),q_freeze_sha256:'56'.repeat(32)},
  graph_summary:{nodes:1147,edges:5628,actions:22848},
  graph_provenance:{graph_sha256:'9b'.repeat(32),neo4j_execution:'bundle_ready_not_connected',bridge_roundtrip_verified:true},
  workflow:{started_at:'2026-10-26T08:05:00+00:00',source_filename:'v22_ext.zip',source_zip_sha256:'c3'.repeat(32)},
  adaptive_gate:{pass:true,reasons:[]},
  methods:{q_learning:{role:'learner',expected_return:66.225926,goal_probability:0.927279,blockedProbability:0.05739,
    expectedSteps:5.709037,replay_valid:true,qOverDp:0.989531},
    exact_dp:{role:'oracle',expected_return:66.92657,goal_probability:0.931807,replay_valid:true}},
  win_tie_loss:{dijkstra:{win:5,tie:0,loss:0,seeds:5}},
  choke_points:[{identity:{source_name:'A',target_name:'B',capability:'GenericAll'},
    label:'hard_internal_choke_point',ground_truth_status:'complete'},
    {identity:{source_name:'C',target_name:'D'},label:'not_choke_point',ground_truth_status:'complete'}],
  training_summary:{trained:true,candidate:'C',episodes_per_seed:10000,exploration:'epsilon_greedy',
    seeds:[21,22,23,24,25],completed_seeds:5},
  task_selection:{selector_version:'auto-task-selection-v2-stratified',selected:{target_security_class:'source_highvalue_object'}},
  limitations:['Exact DP là oracle (cận trên).'],
}

it('builds a report that carries the run\'s real numbers and claims nothing extra',() => {
  const report = buildAnalysisReport(result)
  expect(report).toContain('EX01U2')
  expect(report).toContain('0,9895')                       // Q/DP
  expect(report).toContain('| dijkstra | 5 | 0 | 0 | 5 |')      // W/T/L straight from the table
  expect(report).toContain('**1**')                        // one verified hard choke point out of two candidates
  expect(report).toContain('candidate C')
  expect(report).toContain('2b2b2b')                       // integrity hashes
  expect(report).toContain('Exact DP là oracle')
  expect(report).not.toMatch(/undefined|NaN|\[object Object\]/)
  expect(reportFilename(result)).toBe(`bao-cao-phan-tich_${DATASET}_${RUN.slice(0,12)}.md`)
})

it('a result without training or a win table says so rather than inventing numbers',() => {
  const report = buildAnalysisReport({...result,analysis_level:'path_and_choke_point',methods:{},
    win_tie_loss:{},training_summary:{trained:false,not_trained_reason:'adaptive_gate_not_passed'}})
  expect(report).toContain('**Không huấn luyện.** Lý do: adaptive_gate_not_passed')
  expect(report).not.toContain('Win / Tie / Loss')
  expect(report).not.toContain('So sánh phương pháp')
})

it('missing fields become "Chưa có dữ liệu" (legacy Vietnamese export), never 0',() => {
  const report = buildAnalysisReport({run_id:RUN,dataset:{dataset_id:DATASET}})
  expect(report).toContain('Chưa có dữ liệu')
  expect(report).not.toMatch(/\| 0 \|/)
})
