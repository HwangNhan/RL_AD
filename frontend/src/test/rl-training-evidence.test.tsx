// RL Training Evidence Dashboard: the page shows what the API returned, loads sections on demand, and shows no number when evidence fails.
// The values below are deliberately not the research values: a number on screen can only have come from the mocked API response.
import {fireEvent,render,screen,waitFor,within} from '@testing-library/react'
import {MemoryRouter,useLocation} from 'react-router-dom'
import {beforeEach,expect,it,vi} from 'vitest'
import RlTrainingEvidencePage from '@/pages/RlTrainingEvidencePage'
import RlFinalResultsPage from '@/pages/RlFinalResultsPage'
import finalResults from './fixtures/rl_final_results.json'
import {fixed,metricText} from '@/services/rl-training-evidence'

const stamp = {schemaVersion:'v1',manifestSha256:'abcdef0123456789'.repeat(4),createdAt:'2026-11-05T00:00:00+00:00',fileCount:7,verified:true}
const metric = (name:string,comparator:string,decision:string) => ({comparison_scope:'traditional_baseline',metric:name,direction:'higher',q_learning_c5:'11.1111',comparator,comparator_value:'22.2222',difference_favoring_q:3.3333,ci95_low:1.1,ci95_high:5.5,groups_wtl:[7,1,2],tasks_wtl:[30,1,10],decision,source:'x.csv'})
const summary = {
  evidence:stamp,algorithm:'Mock algorithm name',trainingEpisodes:'123 per task and seed',
  holdout:{tasks:4,groups:2,manifests:[901],seeds:[7],qRuns:8,expectedReturn:77.125,pGoal:.2075,pDetected:.111,expectedActions:2.555},
  counts:{hyperparameters:9,hyperparametersNotRecorded:1,classifications:{},phases:6,rejected:5,notRun:4,executed:5,auditErrors:0,evidenceFiles:7},
  traditional:[metric('Expected return','Fewest-hop Dijkstra','Q_ADVANTAGE'),metric('Expected return','Topology Greedy','RULE_NOT_MET')],conclusions:['Mock conclusion.'],
}
const hyper = {evidence:stamp,classifications:{},rows:[
  {parameter:'Mock gamma',final_value:'0.25',source_file:'configs/x.yaml',code_or_config_location:'line 1',classification:'LOCKED_FINAL_CONFIGURATION'},
  {parameter:'Mock runtime',final_value:'NOT_RECORDED',source_file:'none',code_or_config_location:'none',classification:'MEASURED_RESULT'}]}
const curveRows = [1000,50000].flatMap(episodes => [
  {scope:'holdout_aggregate',manifest:'ALL',group:'ALL',entry:'ALL',seed:'ALL',episodes,metric:'exact_expected_return',value:episodes === 1000 ? 10.5 : 20.25,measured_by:'x',source:'x'},
  {scope:'holdout_manifest',manifest:'901',group:'ALL',entry:'ALL',seed:'ALL',episodes,metric:'exact_expected_return',value:episodes === 1000 ? 11 : 21,measured_by:'x',source:'x'},
  {scope:'reference_no_training',manifest:'ALL',group:'ALL',entry:'ALL',seed:'ALL',episodes,metric:'fewest_hop_dijkstra_final',value:5,measured_by:'x',source:'x'},
  {scope:'reference_no_training',manifest:'ALL',group:'ALL',entry:'ALL',seed:'ALL',episodes,metric:'topology_greedy_final',value:6,measured_by:'x',source:'x'}])
const curve = {evidence:stamp,quantity:'Mock quantity, not a loss value',statement:'Mock statement',rows:curveRows}
const run = {row_level:'run',manifest:901,group:1,entry:'55',seed:7,tasks:1,runs:1,expected_return:66.125,p_goal:.5,p_detected:.25,expected_actions:3,train_seconds:12,training_peak_mib:1,worker_peak_mib:1,cold_latency_s:1,warm_latency_s:1,serving_ram_bytes:1,q_bytes:1048576,q_sha256:'f'.repeat(64),cache_status:'x',invariant_status:'PASS'}
const runs = {evidence:stamp,total:120,page:1,pageSize:50,pages:3,sortBy:'manifest',sortDirection:'asc',facets:{manifests:[901,902],groups:[1],seeds:[7],tasks:['55']},rows:[run]}
const integrity = {code:'RL_TRAINING_EVIDENCE_INTEGRITY_MISMATCH',message:'An evidence file differs from its recorded SHA-256.',file:'outputs/review3/final_training_evidence_v1/LEARNING_CURVES.csv',expectedSha256:'a'.repeat(64),actualSha256:'b'.repeat(64)}

const completionRow = (metric_key:string,baseline:string,decision:string,q:number,other:number) => ({metric_key,metric:metric_key,family:'policy',direction:'higher',q_learning:q,baseline,baseline_value:other,difference_favoring_q:q-other,ci95_low:.5,ci95_high:1.5,groups_w_t_l:[9,0,1],tasks_w_t_l:[30,0,11],decision,scope:'mock scope',source:'mock source'})
const completion = {runKind:'REPRODUCTION',scope:'mock fixed set',winRule:'mock rule',run:{qRuns:615,baselineRows:123,sameQAsRegistered:615},source:'mock/FULL_COMPARISON.csv',verifiedFiles:9,
  wins:[completionRow('return','Dijkstra fewest hop','Q_ADVANTAGE',50.5,37.5)],
  comparison:[completionRow('return','Dijkstra fewest hop','Q_ADVANTAGE',50.5,37.5),completionRow('return','Topology Greedy','RULE_NOT_MET',50.5,42.5)]}
const json = (value:unknown,status=200) => Promise.resolve(new Response(JSON.stringify(value),{status,headers:{'Content-Type':'application/json'}}))
let calls:string[] = []
let responses:Record<string,() => Promise<Response>> = {}

beforeEach(() => {
  calls = []
  responses = {'/api/research/proposal-alignment':() => json(completion),'/api/research/rl-final-completion':() => json(completion),'/summary':() => json(summary),'/hyperparameters':() => json(hyper),'/learning-curve':() => json(curve),'/runs':() => json(runs)}
  vi.spyOn(globalThis,'fetch').mockImplementation(url => {
    const path = String(url).replace('/api/research/rl-training-evidence','')
    calls.push(path)
    const key = path.split('?')[0]
    return responses[key]?.() ?? json({},404)
  })
})
function Where() {const location = useLocation();return <output data-testid="where">{location.pathname + location.search}</output>}
const open = (path='/rl-training-evidence') => render(<MemoryRouter initialEntries={[path]}><RlTrainingEvidencePage/><Where/></MemoryRouter>)

it('rounds half up on the decimal text, like the thesis tables',() => {
  expect(fixed(.2075,3)).toBe('0.208')
  expect(fixed(50.5648,2)).toBe('50.56')
  expect(fixed(-6.143,2)).toBe('−6.14')
  expect(fixed('NOT_RECORDED',2)).toBe('NOT_RECORDED')
  expect(metricText('Peak serving RAM, cold (bytes)',2097152)).toBe('2.00 MiB')
  expect(metricText('Expected return','NOT_APPLICABLE')).toBe('NOT_APPLICABLE')
})

it('shows the API values, marks them verified, and loads only the summary on open',async() => {
  open()
  expect(await screen.findByText('Mock algorithm name')).toBeInTheDocument()
  expect(screen.getByText('77.13')).toBeInTheDocument()
  expect(screen.getByText('0.208')).toBeInTheDocument()
  expect(screen.getByTestId('evidence-verified')).toHaveTextContent('7 file')
  expect(screen.getByText('Mock conclusion.')).toBeInTheDocument()
  const wins = await screen.findByRole('table',{name:'Confirmed RL Advantages'})
  expect(within(wins).getByText('Fewest-hop Dijkstra')).toBeInTheDocument()
  expect(screen.queryByText(/Rule not met/i)).toBeNull()
  expect(screen.queryByText('Greedy topology')).toBeNull()
  expect(new Set(calls)).toEqual(new Set(['/summary','/api/research/rl-final-completion']))
  expect(screen.getByTestId('q-wins-goal')).toHaveTextContent('Goal B: Control the Domain Admins group object')
})

it('labels the page as historical Goal B evidence, never as the current Goal A V4 result',async() => {
  open()
  const banner = await screen.findByTestId('historical-banner')
  expect(banner).toHaveTextContent('Bằng chứng phát triển Goal B trước đây — không phải kết quả Goal A V4 hiện hành.')
  expect(within(banner).getByRole('link')).toHaveAttribute('href','/rl-final-results')
  expect(screen.getByRole('heading',{level:1})).toHaveTextContent('Historical Development Evidence (Goal B)')
  expect(calls).not.toContain('/api/research/proposal-alignment')
  fireEvent.click(screen.getByRole('button',{name:/Present/}))
  expect(await screen.findByTestId('historical-banner-present')).toHaveTextContent('không phải kết quả Goal A V4 hiện hành')
})

it('loads a section only when its tab opens, and keeps measured values out of the configuration table',async() => {
  open()
  await screen.findByText('Mock algorithm name')
  fireEvent.click(screen.getByRole('tab',{name:'Training Configuration'}))
  await screen.findByText('Mock gamma')
  expect(calls.filter(c => c.startsWith('/') && !c.startsWith('/api/'))).toEqual(['/summary','/hyperparameters'])
  expect(within(screen.getByRole('table',{name:'Final Training Configuration'})).queryByText('Mock runtime')).toBeNull()
  expect(within(screen.getByRole('table',{name:'Measured Values'})).getByText('NOT_RECORDED')).toBeInTheDocument()
  expect(screen.getByTestId('where')).toHaveTextContent('tab=config')
})

it('reads the runs page by page, with filters and sorting on the server',async() => {
  open('/rl-training-evidence?tab=runs')
  await screen.findByText('66.13')
  expect(screen.getByText('120 runs · page 1/3')).toBeInTheDocument()
  expect(calls.filter(c => c.startsWith('/runs'))[0]).toContain('pageSize=50')
  fireEvent.click(screen.getByRole('button',{name:'Next'}))
  await waitFor(() => expect(calls[calls.length - 1]).toContain('page=2'))
  fireEvent.change(screen.getByRole('combobox',{name:'Manifest'}),{target:{value:'902'}})
  await waitFor(() => expect(calls[calls.length - 1]).toContain('manifest=902'))
  expect(calls[calls.length - 1]).toContain('page=1')
  fireEvent.click(screen.getByRole('button',{name:'Return'}))
  await waitFor(() => expect(calls[calls.length - 1]).toContain('sortBy=expected_return'))
  fireEvent.change(screen.getByRole('searchbox',{name:'Search Runs'}),{target:{value:'ffff'}})
  await waitFor(() => expect(calls[calls.length - 1]).toContain('search=ffff'))
})

it('describes the learning curve as the exact return, with its table',async() => {
  open('/rl-training-evidence?tab=curve')
  expect(await screen.findByText('Mock quantity, not a loss value')).toBeInTheDocument()
  expect(screen.getByText('Mock statement')).toBeInTheDocument()
  const table = screen.getByRole('table',{name:'Holdout Learning Curve Values'})
  expect(within(table).getByText('20.25')).toBeInTheDocument()
  expect(within(table).getByText('50,000')).toBeInTheDocument()
  expect(document.body.textContent).not.toMatch(/loss curve|converge/i)
})

it('shows the integrity failure and no number when the summary is refused',async() => {
  responses['/summary'] = () => json(integrity,409)
  open()
  const alert = await screen.findByTestId('integrity-failure')
  expect(within(alert).getByRole('heading')).toHaveTextContent('Evidence integrity check failed')
  expect(alert).toHaveTextContent('RL_TRAINING_EVIDENCE_INTEGRITY_MISMATCH')
  expect(alert).toHaveTextContent('LEARNING_CURVES.csv')
  expect(alert).toHaveTextContent('a'.repeat(64))
  expect(alert).toHaveTextContent('b'.repeat(64))
  expect(screen.queryByRole('tab')).toBeNull()
  expect(document.body.textContent).not.toContain('50.56')
})

it('removes numbers already on screen when a later section is refused',async() => {
  responses['/hyperparameters'] = () => json(integrity,409)
  open()
  await screen.findByText('77.13')
  fireEvent.click(screen.getByRole('tab',{name:'Training Configuration'}))
  expect(await screen.findByText('Evidence integrity check failed')).toBeInTheDocument()
  expect(screen.queryByText('77.13')).toBeNull()
  expect(screen.queryByText('Mock algorithm name')).toBeNull()
})

it('shows no substitute number when the API cannot be reached, and can retry',async() => {
  responses['/summary'] = () => json({},500)
  open()
  const alert = await screen.findByRole('alert')
  expect(alert).toHaveTextContent('shows no substitute numbers')
  expect(document.body.textContent).not.toMatch(/\d\d\.\d\d/)
  responses['/summary'] = () => json(summary)
  fireEvent.click(screen.getByRole('button',{name:'Retry'}))
  expect(await screen.findByText('77.13')).toBeInTheDocument()
})

it('offers exports by section name only',async() => {
  open()
  await screen.findByText('Mock algorithm name')
  const group = screen.getByRole('group',{name:'Export summary'})
  expect(within(group).getByRole('link',{name:'CSV'})).toHaveAttribute('href','/api/research/rl-training-evidence/export?section=summary&format=csv')
  expect(within(group).getAllByRole('link').map(a => a.textContent)).toEqual(['JSON','CSV','MD'])
})

it('opens presentation mode from the button and from a direct link, steps with the keyboard, and exits with Escape',async() => {
  open()
  await screen.findByText('Mock algorithm name')
  fireEvent.click(screen.getByRole('button',{name:'Present'}))
  const dialog = await screen.findByTestId('presentation')
  expect(screen.getByTestId('where')).toHaveTextContent('present=1')
  expect(within(dialog).getByText('1 / 8')).toBeInTheDocument()
  responses['/holdout'] = () => json({traditional:[],supplementary:[]})
  fireEvent.keyDown(window,{key:'ArrowRight'})
  expect(await within(dialog).findByText('2 / 8')).toBeInTheDocument()
  fireEvent.keyDown(window,{key:'ArrowRight'})
  expect(await within(dialog).findByText('Mock gamma')).toBeInTheDocument()
  fireEvent.keyDown(window,{key:'ArrowLeft'})
  fireEvent.keyDown(window,{key:'ArrowLeft'})
  expect(await within(dialog).findByText('1 / 8')).toBeInTheDocument()
  fireEvent.keyDown(window,{key:'Escape'})
  await waitFor(() => expect(screen.queryByTestId('presentation')).toBeNull())
  expect(screen.getByTestId('where')).not.toHaveTextContent('present=1')
})

it('opens a chosen slide from a direct link',async() => {
  open('/rl-training-evidence?present=1&slide=3')
  expect(await screen.findByText('3 / 8')).toBeInTheDocument()
  expect(await screen.findByText('Mock gamma')).toBeInTheDocument()
})

it('clamps a slide number out of range',async() => {
  responses['/reproducibility'] = () => json({evidence:stamp,controls:[],auditErrors:0,packIntegrity:{},resources:{jobs:1,workers:'1',wallTime:'NOT_RECORDED',hardware:'NOT_RECORDED'}})
  open('/rl-training-evidence?present=1&slide=99')
  expect(await screen.findByText('8 / 8')).toBeInTheDocument()
})

it('opens presentation mode directly, and an integrity failure ends it',async() => {
  open('/rl-training-evidence?present=1')
  expect(await screen.findByTestId('presentation')).toBeInTheDocument()
  responses['/holdout'] = () => json(integrity,409)
  fireEvent.keyDown(window,{key:'ArrowRight'})
  expect(await screen.findByTestId('integrity-failure')).toBeInTheDocument()
  expect(screen.queryByTestId('presentation')).toBeNull()
})

it('shows no advantage figure when the checked results cannot be read, and does not fall back to older numbers',async() => {
  responses['/api/research/rl-final-completion'] = () => json({detail:{code:'rl_completion_results_changed',message:'File kết quả khác SHA đã ghi'}},503)
  open()
  const section = await screen.findByTestId('q-wins')
  expect(await within(section).findByRole('alert')).toHaveTextContent('rl_completion_results_changed')
  expect(within(section).queryByRole('table')).toBeNull()
})

it('titles the confirmed advantages as a selection on the final results page, and keeps the full table in the details',async() => {
  vi.mocked(globalThis.fetch).mockImplementation(url => ['/api/research/rl-final-completion','/api/research/proposal-alignment'].includes(String(url)) ? json(completion) : json(finalResults))
  render(<MemoryRouter><RlFinalResultsPage/></MemoryRouter>)
  const table = await screen.findByRole('table',{name:'Confirmed RL Advantages'})
  expect(within(table).getAllByRole('row').length - 1).toBe(completion.wins.length)
  expect(await screen.findByRole('table',{name:'All Goal A Comparisons'})).toHaveTextContent('Topology Greedy')
  expect(await screen.findByRole('table',{name:'All Goal B Comparisons (Reproduction)'})).toBeInTheDocument()
  expect(table.textContent).not.toMatch(/Q thua|Unverified/)
  expect(screen.getByTestId('q-wins')).toHaveTextContent('not the full results')
  const full = screen.getByTestId('full-comparison')
  expect(within(full).getByRole('table',{name:'Bảng chính holdout'})).toBeInTheDocument()
  expect(full.querySelector('img[alt="Goal B: Ma trận thắng / thua"]')).not.toBeNull()
  // capstone_finalization_goal_a_v1: every goal B figure sits in the details under the goal B label, none above it
  expect(screen.getByTestId('goal-b-section')).toHaveTextContent('historical/object-control comparison')
  expect(screen.getAllByRole('img').every(img => full.contains(img) && img.getAttribute('alt')?.startsWith('Goal B:'))).toBe(true)
  const cards = screen.getAllByTestId('goal-a-card')
  expect(cards).toHaveLength(3)
  expect(cards[0]).toHaveTextContent('Top-3 (counterfactual validation)')
  expect(screen.getByTestId('goal-a-training')).toHaveTextContent('Q-learning C5 runs')
})
