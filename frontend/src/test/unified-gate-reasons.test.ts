import {expect,it} from 'vitest'
import {formatGateReason} from '@/services/unified-analysis'

it('translates the fixed adaptive-gate reason tokens to English',() => {
  expect(formatGateReason('fewer_than_2_route_groups')).toBe('Fewer than two independent attack-path groups.')
  expect(formatGateReason('no_shared_branching_state')).toBe('No shared branching state was found.')
  expect(formatGateReason('dp_action_never_changes_with_alert_or_failure')).toBe('The optimal action does not change after alerts or failures.')
})

it('parses the dynamic adaptive_value_gap_<value>_below_<threshold> token by regex, not a hard-coded value',() => {
  expect(formatGateReason('adaptive_value_gap_0.000_below_1.0')).toBe('Adaptive value 0 is below the required threshold 1.')
  expect(formatGateReason('adaptive_value_gap_2.75_below_3.5')).toBe('Adaptive value 2.75 is below the required threshold 3.5.')
})

it('shows an unmapped token safely with an explicit "not mapped" note instead of crashing or dropping it',() => {
  expect(formatGateReason('some_future_unknown_token')).toBe('Unmapped reason: some_future_unknown_token')
})

it('translates every token in a semicolon-joined bundle independently, even when one token is unmapped',() => {
  const bundle = 'fewer_than_2_route_groups; no_shared_branching_state; adaptive_value_gap_0.000_below_1.0; dp_action_never_changes_with_alert_or_failure'
  const out = formatGateReason(bundle)
  expect(out).toContain('Fewer than two independent attack-path groups.')
  expect(out).toContain('No shared branching state was found.')
  expect(out).toContain('is below the required threshold')
  expect(out).toContain('The optimal action does not change after alerts or failures.')

  const withUnknown = formatGateReason('fewer_than_2_route_groups; a_brand_new_token')
  expect(withUnknown).toContain('Fewer than two independent attack-path groups.')
  expect(withUnknown).toContain('Unmapped reason: a_brand_new_token')
})
