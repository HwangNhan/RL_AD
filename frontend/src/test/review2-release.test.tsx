import {beforeEach,expect,it,vi} from 'vitest'
import {render,screen,within} from '@testing-library/react'
import Review2Page from '@/pages/Review2Page'
import DisplayModeProvider from '@/state/DisplayModeProvider'

const src={source:'outputs/v2_2/extension/20261024T100057Z/extension_result.json',sha256:'a'.repeat(64)}
const s=<T,>(value:T)=>({value,...src})
// Same shape as GET /api/review2/current for release r2_d2c38f663033 (values copied from the real release).
const release={
  run_id:'r2_d2c38f663033',manifest_sha256:'b'.repeat(64),sha256_csv_sha256:'c'.repeat(64),
  summary:{evidence_basis:'V2.2 (closed); V2.3 appendix only',
    primary_choke_point_claim:{scope:'t4-t6',q_hit_at_1:s(1),baseline_hit_at_1:s(0),q_hit_at_3:s(1),baseline_hit_at_3:s(0.6667),
      q_first_positive_rank:s(1),baseline_median_first_positive_rank:s(3),seed_stability_top1_agreement:s(1),
      baselines:'static Dijkstra',candidate_universe_note:'small universes (8-11 candidates)',
      top_choke_point:{t4_three_routes:{top_key:'transition_dependency|permission_dependency|S-1-5-21-1-980101|S-1-5-21-1-980102|ACLCapability|GenericAll||',
        positives:['transition_dependency|permission_dependency|S-1-5-21-1-980101|S-1-5-21-1-980102|ACLCapability|GenericAll||']}}},
    supported_policy_claim:{scope:'t1,t2,t3,t5',q_wins_against:{static_dijkstra:s('20/20'),replanning_dijkstra:s('20/20')},
      replay_validity:s(1),invalid_actions:s(0),exact_dp_role:'oracle',independent_units:'clusters',
      per_cluster:{t1_admin_vs_acl:{mean_q_over_dp:s(0.989020806),min_q_over_dp:s(0.973),wins:s({}),seeds:[21,22,23,24,25]}}},
    v23_ablation:{status:s('v2_3_confirmation_failed'),q_beats_static:s('30/30'),q_beats_replanning:s('26/30'),
      strict_gate_clusters_passed:s('2/6'),t6_mean_q_over_dp:s(0.777),conclusion:'capacity_scaling_improved_some_structures_but_not_stable',
      final_configuration:false},
    source_hashes:{'outputs/v2_2/V2_2_VERDICT.json':'e807672e'+'0'.repeat(56)}},
  a3_validation:{pass:true,q_rank_1_seeds:s('5/5'),addmember_rank_per_seed:[1,1,1,1,1],modeled_path:['ADD_MEMBER','DIRECTORY_REPLICATION_ACCESS'],
    addmember_delta:[0,1,0],kerberoast_actions:[0,19,0],event_4769:{EventId:'4769',RecordId:'17092280',ServiceName:'svc_sql'},
    claims:{acl:'No replication or DCSync operation was executed.',kerberoast:'It does not show credential recovery.'},...src},
  limitations:{items:['Benchmarks t1-t6 are controlled synthetic overlays','All risk probabilities are designed assumptions (calibrated = false)',
    'Only six structural clusters exist','Exact DP is the oracle','No claim of universal return superiority','V2.3 is not a final configuration',
    'Kerberoast is corroboration only','No replication was executed','No remediation is produced'],v2_analyze_endpoint:'exploratory'},
  method_comparison:[{cluster:'t1_admin_vs_acl',method:'static_dijkstra',exact_value:'55.6677',q_minus_method:'9.2221',q_wins_seeds:'5/5'}],
  choke_point_metrics:[{cluster:'t4_three_routes',method:'q_learning',hit_at_1:'1.0',hit_at_3:'1.0',first_positive_rank:'1'}]}
const respond=(body:unknown,status=200)=>new Response(JSON.stringify(body),{status})
const noBrokenValues=()=>{for(const bad of ['NaN','undefined','[object Object]'])expect(document.body.textContent).not.toContain(bad)}
beforeEach(()=>{localStorage.clear();vi.restoreAllMocks()})

it('shows the headline numbers from the canonical release only',async()=>{
  const fetcher=vi.spyOn(globalThis,'fetch').mockResolvedValue(respond(release))
  render(<DisplayModeProvider><Review2Page/></DisplayModeProvider>)
  const choke=await screen.findByRole('table',{name:'Chỉ số choke point'})
  expect(within(choke).getByText('Hit@1').closest('tr')).toHaveTextContent('Hit@1100%0%')
  expect(within(choke).getByText('Hit@3').closest('tr')).toHaveTextContent('Hit@3100%66,67%')
  expect(within(choke).getByText('Hạng positive đầu tiên').closest('tr')).toHaveTextContent('#1trung vị #3')
  expect(screen.getByText(/Dijkstra tĩnh 20\/20 · Dijkstra lập lại kế hoạch 20\/20/)).toBeInTheDocument()
  expect(screen.getByText(/Replay hợp lệ 100%, hành động không hợp lệ 0/)).toBeInTheDocument()
  expect(screen.getByText(/AddMember được Q-learning xếp hạng 1 ở 5\/5 seed/)).toBeInTheDocument()
  expect(screen.getByText(/không được chọn làm cấu hình final/)).toBeInTheDocument()
  expect(fetcher).toHaveBeenCalledTimes(1)
  expect(String(fetcher.mock.calls[0][0])).toBe('/api/review2/current')
  expect(screen.queryByText(/PowerShell/i)).not.toBeInTheDocument()
  noBrokenValues()
})

it('research mode shows sources, hashes, Q/DP per cluster, the V2.3 details and every limitation',async()=>{
  localStorage.setItem('rladpath-display-mode','research')
  vi.spyOn(globalThis,'fetch').mockResolvedValue(respond(release))
  render(<DisplayModeProvider><Review2Page/></DisplayModeProvider>)
  const perCluster=await screen.findByRole('table',{name:'Giá trị chính sách theo cluster'})
  expect(within(perCluster).getByText('t1_admin_vs_acl').closest('tr')).toHaveTextContent('98,9%97,3%')
  expect(screen.getAllByText(/sha256 aaaaaaaaaaaa/).length).toBeGreaterThan(0)
  expect(screen.getAllByText(/extension_result\.json/).length).toBeGreaterThan(0)
  expect(screen.getByText(/v2_3_confirmation_failed; gate đạt 2\/6 cluster; t6 Q\/DP 0,777/)).toBeInTheDocument()
  for(const item of ['calibrated = false','controlled synthetic overlays','Exact DP is the oracle','universal return superiority'])
    expect(screen.getByText(new RegExp(item))).toBeInTheDocument()
  expect(within(screen.getByRole('list',{name:'Artifact nguồn'})).getByText(/V2_2_VERDICT\.json/)).toBeInTheDocument()
  noBrokenValues()
})

it.each([[404,'Chưa có release Review 2'],[409,'không vượt qua kiểm tra toàn vẹn']])('fails closed on HTTP %s without showing numbers',async(status,text)=>{
  vi.spyOn(globalThis,'fetch').mockResolvedValue(respond({detail:'x'},status))
  render(<DisplayModeProvider><Review2Page/></DisplayModeProvider>)
  expect(await screen.findByRole('alert')).toHaveTextContent(text)
  expect(screen.queryByText(/100%/)).not.toBeInTheDocument()
})

it('shows loading first and reports an incomplete release instead of crashing',async()=>{
  const broken={...release,summary:{...release.summary,primary_choke_point_claim:{...release.summary.primary_choke_point_claim,q_hit_at_1:undefined}}}
  vi.spyOn(globalThis,'fetch').mockResolvedValue(respond(broken))
  render(<DisplayModeProvider><Review2Page/></DisplayModeProvider>)
  expect(screen.getByRole('status')).toHaveTextContent('Đang kiểm tra')
  expect(await screen.findByRole('alert')).toHaveTextContent('thiếu dữ liệu')
  noBrokenValues()
})

it('states comparisons as neutral counts, keeps every number, and labels the page as historical',async()=>{
  localStorage.setItem('rladpath-display-mode','research')
  vi.spyOn(globalThis,'fetch').mockResolvedValue(respond(release))
  render(<DisplayModeProvider><Review2Page/></DisplayModeProvider>)
  await screen.findByRole('table',{name:'So sánh phương pháp chi tiết'})
  const page=document.body.textContent ?? ''
  expect(page).not.toMatch(/thắng|thua|lợi thế|vượt trội/i)
  expect(screen.getByText(/Số phép so sánh seed–cluster có giá trị chính xác của Q cao hơn \(Q − baseline > 0\): Dijkstra tĩnh 20\/20 · Dijkstra lập lại kế hoạch 20\/20/)).toBeInTheDocument()
  expect(screen.getByTestId('historical-scope')).toHaveTextContent('Kết quả lịch sử')
  expect(screen.getByTestId('historical-scope')).toHaveTextContent('không phải số liệu của bộ Goal A V4 615 lượt')
  const detail=screen.getByRole('table',{name:'So sánh phương pháp chi tiết'})
  expect(within(detail).getByRole('columnheader',{name:'Seed có Q cao hơn'})).toBeInTheDocument()
  expect(within(detail).getByText('t1_admin_vs_acl').closest('tr')).toHaveTextContent('55.66779.22215/5')  // values unchanged
  expect(page).toContain('t4 và t6 chưa đạt gate chính sách')  // adverse result kept
})

it('a failed integrity check is shown as a verification failure, never as numbers',async()=>{
  vi.spyOn(globalThis,'fetch').mockResolvedValue(respond({detail:'Review 2 release integrity check failed'},409))
  render(<DisplayModeProvider><Review2Page/></DisplayModeProvider>)
  expect(await screen.findByRole('alert')).toHaveTextContent('không vượt qua kiểm tra toàn vẹn; không hiển thị số liệu')
  expect(document.body.textContent).not.toMatch(/\d+\/\d+ ·|Hit@1/)
})
