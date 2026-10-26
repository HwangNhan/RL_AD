import {render,screen,waitFor} from '@testing-library/react'
import {vi,it,expect,afterEach} from 'vitest'
import PaperEvidenceSection from '@/components/PaperEvidenceSection'
import {DisplayModeContext} from '@/state/display-mode'

afterEach(()=>vi.restoreAllMocks())
const wrap=(research:boolean)=><DisplayModeContext.Provider value={{mode:research?'research':'demo',research,setMode:vi.fn()}}><PaperEvidenceSection/></DisplayModeContext.Provider>

it('keeps Demo Mode concise and does not fetch paper artifacts',()=>{
  const fetch=vi.spyOn(globalThis,'fetch')
  render(wrap(false))
  expect(screen.getByText(/Research Mode/)).toBeInTheDocument()
  expect(fetch).not.toHaveBeenCalled()
})

it('renders live figures and downloads in Research Mode',async()=>{
  vi.spyOn(globalThis,'fetch').mockResolvedValue({ok:true,json:async()=>({run_id:'r1',benchmark_id:'checkpoint_c_multi_path_v1',summary:{convergence_status:'converged',first_checkpoint_meeting_convergence_gate:400,final_seed_success_rate:1},figures:[{filename:'learning_return.svg',source_csv:'raw/learning_curve_data.csv'}],downloads:['raw/learning_curve_data.csv']})} as Response)
  render(wrap(true))
  await waitFor(()=>expect(screen.getByAltText('learning return')).toBeInTheDocument())
  expect(screen.getByRole('link',{name:'raw/learning_curve_data.csv'})).toHaveAttribute('href','/api/paper-evidence/artifact?path=raw%2Flearning_curve_data.csv')
})

it('shows unavailable and no static fallback when API fails',async()=>{
  vi.spyOn(globalThis,'fetch').mockResolvedValue({ok:false,status:404} as Response)
  render(wrap(true))
  await waitFor(()=>expect(screen.getByText(/unavailable/)).toBeInTheDocument())
  expect(screen.queryByRole('img')).not.toBeInTheDocument()
})
