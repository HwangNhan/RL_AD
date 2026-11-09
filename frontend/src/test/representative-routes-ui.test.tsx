/** GD10.1: the UI never calls a representative route count a raw route count, shows parked candidates as waiting (not as a result), and still reads artifacts
 *  written before the contract existed. */
import {describe,expect,it} from 'vitest'
import {ROUTES_CONTRACT_NOTE,coverageRows,routeCountText} from '@/services/survey-language'

describe('representative routes', () => {
  it('labels the count as representative classes and says the raw orderings were not counted', () => {
    const text = routeCountText({route_count:7,equivalence_contract_version:'representative_routes_v1',raw_route_count:null,raw_route_enumeration_complete:false})
    expect(text.label).toBe('7 representative route classes')
    expect(text.label).not.toMatch(/raw/i)
    expect(text.note).toMatch(/not enumerated/)
    expect(text.note).toMatch(/raw action orderings/i)
  })

  it('shows a raw count only when every ordering was really enumerated', () => {
    const text = routeCountText({route_count:2,equivalence_contract_version:'raw_orderings_v1',raw_route_count:19,raw_route_enumeration_complete:true})
    expect(text.note).toContain('19')
    expect(routeCountText({route_count:2,equivalence_contract_version:'representative_routes_v1',raw_route_count:19,raw_route_enumeration_complete:false}).note).not.toContain('19')
  })

  it('keeps the old wording for an artifact written before the contract existed', () => {
    expect(routeCountText({route_count:2})).toEqual({label:'2 routes',note:null})
    expect(routeCountText({route_count:2,equivalence_contract_version:null})).toEqual({label:'2 routes',note:null})
  })

  it('has no count at all when the route enumeration is not finished', () => {
    expect(routeCountText({route_count:null,equivalence_contract_version:'representative_routes_v1'})).toEqual({label:null,note:null})
    expect(routeCountText(undefined)).toEqual({label:null,note:null})
  })

  it('names the contract in one sentence for the progress panel', () => {
    expect(ROUTES_CONTRACT_NOTE).toMatch(/equivalence class/)
    expect(ROUTES_CONTRACT_NOTE).toMatch(/does not list or count/)
  })

  it('lists parked candidates only when there are some, as waiting', () => {
    const base = {universe_pairs:10,exact_checked:10,complete_unreachable:9,inconclusive:1,pending:1}
    expect(coverageRows(base).some(([name]) => /Parked Heavy/.test(name))).toBe(false)
    const rows = coverageRows({...base,parked_heavy:1})
    const parked = rows.find(([name]) => /Parked Heavy/.test(name))
    expect(parked?.[1]).toBe(1)
    expect(parked?.[0]).toMatch(/will return/)
  })
})
