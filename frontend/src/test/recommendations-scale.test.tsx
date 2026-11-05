import {afterEach,expect,it,vi} from 'vitest'
import {fireEvent,render,screen,waitFor,within} from '@testing-library/react'
import TaskRecommendations from '@/components/unified/TaskRecommendations'

afterEach(() => vi.restoreAllMocks())
const json = (body:unknown) => new Response(JSON.stringify(body),{status:200})
const TOTAL = 1_500_000
const item = (i:number) => ({digest:`d${i}`,entry:`E${i}`,entry_name:`e${i}`,target:`T${i}`,target_name:`t${i}`,goal_mode:'OBJECT_CONTROL',horizon:8,target_scope:null,
  target_security_class:null,entry_assurance:'unknown',level:'unknown',priority_band:'wave5_weak_signal',reasons:['weak_signal'],structural_signals:[],
  prescreen_status:'not_run',lower_bound_distance:3,claims:{reachable:null,adaptive_gate_pass:null,choke_points:null,hard_choke_points:null},exact_evaluated:false})
const counts = {very_high:0,high:0,medium:0,unknown:TOTAL,not_recommended:0}

function mount() {
  const urls:string[] = []
  vi.spyOn(globalThis,'fetch').mockImplementation(async input => {
    const url = String(input);urls.push(url)
    const query = new URL(url,'http://x').searchParams
    const offset = Number(query.get('offset') ?? 0), limit = Number(query.get('limit') ?? 20)
    return json({items:Array.from({length:limit},(_,k) => item(offset+k)),total:TOTAL,limit,offset,next_offset:offset+limit,level_counts:counts,
      level:query.get('level'),exact_evaluated:false,universe:{pairs:TOTAL,prescreened:100}})
  })
  const picked = vi.fn()
  render(<TaskRecommendations datasetId="UP_BIG" selected={{entry:'',target:''}} onPick={picked}/>)
  return {urls,picked}
}

it('over a million and a half pairs only one small batch is in the page, and loading more adds one batch, never the universe',async () => {
  const {urls} = mount()
  const list = await screen.findByTestId('recommendation-list')
  await waitFor(() => expect(within(list).getAllByRole('radio').length).toBe(20))
  fireEvent.click(screen.getByRole('button',{name:'Tải thêm'}))
  await waitFor(() => expect(within(list).getAllByRole('radio').length).toBe(40))
  expect(document.querySelectorAll('input[type="radio"]').length).toBeLessThanOrEqual(40)
  expect(urls.every(url => url.includes('task-recommendations') && !url.includes('task-validation') && !url.includes('/analysis'))).toBe(true)
  expect(urls.every(url => Number(new URL(url,'http://x').searchParams.get('limit') ?? 20) <= 20)).toBe(true)
})

it('keeps the current choice when more suggestions are loaded and offers no scenario',async () => {
  const {picked} = mount()
  const list = await screen.findByTestId('recommendation-list')
  await waitFor(() => expect(within(list).getAllByRole('radio').length).toBe(20))
  fireEvent.click(within(list).getByLabelText('Gợi ý E3 → T3'))
  expect(picked).toHaveBeenCalledWith({entry:'E3',target:'T3',goalMode:'OBJECT_CONTROL',horizon:8})
  fireEvent.click(screen.getByRole('button',{name:'Tải thêm'}))
  await waitFor(() => expect(within(list).getAllByRole('radio').length).toBe(40))
  expect(picked).toHaveBeenCalledTimes(1)
  expect(document.body.textContent ?? '').not.toMatch(/scenario/i)
})
