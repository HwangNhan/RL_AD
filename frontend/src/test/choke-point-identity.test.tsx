/** Parallel edges: two dependencies can share a source and a target and differ only by capability.
 * Keying a choke point on `source|target` marks both, which is wrong on a MultiDiGraph. */
import {beforeEach,expect,it,vi} from 'vitest'
import {fireEvent,render,screen,waitFor,within} from '@testing-library/react'
import {MemoryRouter} from 'react-router-dom'
import UnifiedResultView from '@/components/unified/UnifiedResultView'
import {dependencyKey} from '@/services/unified-analysis'
import DisplayModeProvider from '@/state/DisplayModeProvider'

const SOURCE = 'S-1-5-21-1-2-3-1105'
const TARGET = 'S-1-5-21-1-2-3-512'

function choke(capability:string,label:string) {
  return {identity:{kind:'transition_dependency',subtype:'permission_dependency',source:SOURCE,target:TARGET,
    source_name:'MID',target_name:'DOMAIN ADMINS',relation:'ACLCapability',capability,
    key:`transition_dependency|permission_dependency|${SOURCE}|${TARGET}|ACLCapability|${capability}||`},
    scope:'terminal_transition',coverage:1,counterfactual:{status:'complete_unreachable',paths_after_removal:0},
    removal_reachability:'unreachable',ground_truth_status:'complete',label,
    replay_evidence:{all_paths_replayed:true,source_graph_unchanged:true}}
}

/** Only the GenericAll edge is a choke point; the WriteOwner edge between the same pair is not. */
const RESULT = {
  contract_version:'RL_ADPATH_V2_2_UNIFIED',run_id:'r'.repeat(32),analysis_level:'path_and_choke_point',
  ground_truth_status:'complete',comparison_status:'not_eligible',
  dataset:{dataset_id:'DS',entry:'E',entry_name:'ENTRY',target:TARGET,target_name:'DOMAIN ADMINS',
           goal_mode:'OBJECT_CONTROL',horizon:8},
  integrity:{risk_frozen:true,q_frozen:true},graph_summary:{nodes:3,edges:2},
  routes:[{method:'shortest_hops',hops:2,steps:[
    {action_id:'a1',type:'CONTROL_OBJECT',capability:'GenericAll',source_id:SOURCE,source_name:'MID',
     target_id:TARGET,target_name:'DOMAIN ADMINS'},
    {action_id:'a2',type:'CONTROL_OBJECT',capability:'WriteOwner',source_id:SOURCE,source_name:'MID',
     target_id:TARGET,target_name:'DOMAIN ADMINS'},
  ]}],
  adaptive_gate:{pass:false,reasons:['fewer_than_2_route_groups'],uses_q_table_or_outcomes:false},
  methods:{},choke_points:[choke('GenericAll','hard_terminal_transition'),choke('WriteOwner','not_choke_point')],
  limitations:['x'],artifact_manifest:{result_path:'p'},
  training_summary:{trained:false,not_trained_reason:'adaptive_gate_not_passed'},
}

beforeEach(() => { localStorage.clear();vi.restoreAllMocks() })

const view = () => render(<MemoryRouter><DisplayModeProvider>
  <UnifiedResultView result={RESULT as never}/></DisplayModeProvider></MemoryRouter>)

it('builds a dependency key that separates parallel edges', () => {
  const generic = dependencyKey({source:SOURCE,target:TARGET,relation:'ACLCapability',capability:'GenericAll'})
  const writeOwner = dependencyKey({source:SOURCE,target:TARGET,relation:'ACLCapability',capability:'WriteOwner'})
  expect(generic).not.toBe(writeOwner)
  // a route step with the same endpoints and capability maps onto the same key
  expect(dependencyKey({source_id:SOURCE,target_id:TARGET,type:'CONTROL_OBJECT',capability:'GenericAll'}))
    .toBe(generic)
})

it('focuses exactly the choke edge, not every edge between the same pair',async () => {
  view()
  fireEvent.click(screen.getByRole('tab',{name:'Choke Points'}))
  const rows = screen.getAllByTestId('choke-point-row')
  fireEvent.click(within(rows[0]).getByRole('button',{name:'View Graph'}))
  await waitFor(() => {
    const graph = screen.getByTestId('unified-result-graph')
    expect(graph.getAttribute('data-focus')).toContain('GenericAll')
    expect(graph.getAttribute('data-focus')).not.toContain('WriteOwner')
  })
})

it('marks only the proven edge as a hard choke point',() => {
  view()
  fireEvent.click(screen.getByRole('tab',{name:'Choke Points'}))
  const rows = screen.getAllByTestId('choke-point-row')
  expect(rows[0]).toHaveTextContent('GenericAll')
  expect(rows[0]).toHaveTextContent('Hard Choke Point')
  expect(rows[1]).toHaveTextContent('WriteOwner')
  expect(rows[1]).not.toHaveTextContent('Hard Choke Point')
})
