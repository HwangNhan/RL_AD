import {expect,it} from 'vitest'
import {formatGateReason} from '@/services/unified-analysis'

it('translates the fixed adaptive-gate reason tokens to Vietnamese',() => {
  expect(formatGateReason('fewer_than_2_route_groups')).toBe('Dataset có ít hơn hai nhóm đường tấn công độc lập.')
  expect(formatGateReason('no_shared_branching_state')).toBe('Không tìm thấy trạng thái rẽ nhánh chung giữa các đường.')
  expect(formatGateReason('dp_action_never_changes_with_alert_or_failure')).toBe('Hành động tối ưu không thay đổi theo cảnh báo hoặc thất bại.')
})

it('parses the dynamic adaptive_value_gap_<value>_below_<threshold> token by regex, not a hard-coded value',() => {
  expect(formatGateReason('adaptive_value_gap_0.000_below_1.0')).toBe('Lợi ích thích ứng 0 thấp hơn ngưỡng yêu cầu 1.')
  expect(formatGateReason('adaptive_value_gap_2.75_below_3.5')).toBe('Lợi ích thích ứng 2,75 thấp hơn ngưỡng yêu cầu 3,5.')
})

it('shows an unmapped token safely with an explicit "not mapped" note instead of crashing or dropping it',() => {
  expect(formatGateReason('some_future_unknown_token')).toBe('Lý do chưa được ánh xạ: some_future_unknown_token')
})

it('translates every token in a semicolon-joined bundle independently, even when one token is unmapped',() => {
  const bundle = 'fewer_than_2_route_groups; no_shared_branching_state; adaptive_value_gap_0.000_below_1.0; dp_action_never_changes_with_alert_or_failure'
  const out = formatGateReason(bundle)
  expect(out).toContain('Dataset có ít hơn hai nhóm đường tấn công độc lập.')
  expect(out).toContain('Không tìm thấy trạng thái rẽ nhánh chung giữa các đường.')
  expect(out).toContain('thấp hơn ngưỡng yêu cầu')
  expect(out).toContain('Hành động tối ưu không thay đổi theo cảnh báo hoặc thất bại.')

  const withUnknown = formatGateReason('fewer_than_2_route_groups; a_brand_new_token')
  expect(withUnknown).toContain('Dataset có ít hơn hai nhóm đường tấn công độc lập.')
  expect(withUnknown).toContain('Lý do chưa được ánh xạ: a_brand_new_token')
})
