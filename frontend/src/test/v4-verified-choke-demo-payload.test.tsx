import {describe,expect,it} from 'vitest'
import {fireEvent,render,screen,within} from '@testing-library/react'
import {V4ResultTabs,type V4Result} from '@/components/grounded-v4/V4ResultTabs'
import {UNAVAILABLE,BASELINE_NOTE,type V4Verification} from '@/components/grounded-v4/V4ChokeVerification'
import demo1 from './fixtures/verified-choke-demo1.json'
import demo2 from './fixtures/verified-choke-demo2.json'

// Real verified results of the Demo1 / Demo2 acceptance jobs (copied from the demo store; acceptance fixtures only).
type Fixture={names:Record<string,string>;result:unknown}
const show=(f:Fixture)=>{const result=f.result as V4Result
  render(<V4ResultTabs analysisId={'a'.repeat(32)} result={result} graph={null} graphError="" overlays={[]} onOverlay={()=>{}}
    label={id=>f.names[id]??id} exportBase="/api"/>)
  fireEvent.click(screen.getByRole('tab',{name:'Choke Points'}))
  return result.choke_verification as V4Verification}
const EMPTY=/^\s*(-|—|\d+\.)?\s*$/

describe.each([['Demo1',demo1 as Fixture],['Demo2',demo2 as Fixture]])('%s payload',(_,fixture)=>{
  it('renders exactly one complete row per high-impact edge, with source, target, relation and numbers',()=>{
    const v=show(fixture)
    const rows=within(screen.getByTestId('high-impact')).getAllByTestId('high-impact-row')
    expect(rows).toHaveLength(v.highImpactRemediationEdges.length)
    expect(screen.queryAllByTestId('high-impact-unavailable')).toHaveLength(0)
    rows.forEach((row,i)=>{const r=v.highImpactRemediationEdges[i]
      expect(within(row).getByTestId('edge-source').textContent).toBe(r.sourceName)
      expect(within(row).getByTestId('edge-target').textContent).toBe(r.targetName)
      expect(within(row).getByTestId('edge-relation').textContent).toBe(r.relation)
      expect(row.textContent).toContain(r.actionType)
      expect(row.textContent).toMatch(/Yes/)                                          // reachable after: these leave a bypass
      expect(row.textContent).not.toMatch(EMPTY)})
  })

  it('renders every verified minimal cut set with all of its edges (at least two), size, effect, minimality and proof',()=>{
    const v=show(fixture)
    const rows=within(screen.getByTestId('cut-sets')).getAllByTestId('cut-set-row')
    expect(rows).toHaveLength(v.verifiedMinimalCutSets.length)
    expect(screen.queryAllByTestId('cut-set-unavailable')).toHaveLength(0)
    rows.forEach((row,i)=>{const c=v.verifiedMinimalCutSets[i]
      const edges=within(row).getAllByTestId('cut-set-edge')
      expect(edges.length).toBe(c.edgeIds.length);expect(edges.length).toBeGreaterThanOrEqual(2)
      edges.forEach(e=>{for(const id of ['edge-source','edge-target','edge-relation'])expect(within(e).getByTestId(id).textContent?.trim()).not.toBe('')})
      expect(row.textContent).toMatch(/Full model · fixed point, any horizon · minimality probes full model/)
      expect(row.querySelectorAll('td')[1].textContent).toBe(String(c.edgeIds.length))
      expect(row.querySelectorAll('td')[2].textContent).toBe('No');expect(row.querySelectorAll('td')[3].textContent).toBe('Yes');expect(row.querySelectorAll('td')[4].textContent).toBe('Yes')})
  })

  it('never renders a bullet or row that holds only a dash or a number',()=>{
    show(fixture)
    const section=screen.getByTestId('verified-chokes')
    for(const el of section.querySelectorAll('li, tr'))expect(el.textContent??'').not.toMatch(EMPTY)
    expect(screen.getByTestId('baseline-note').textContent).toContain(BASELINE_NOTE)
  })
})

it('a high-impact edge or cut set with missing required fields says the data is unavailable instead of an empty bullet',()=>{
  const f=JSON.parse(JSON.stringify(demo1)) as Fixture
  const v=(f.result as V4Result).choke_verification as V4Verification
  delete (v.highImpactRemediationEdges[0] as Partial<typeof v.highImpactRemediationEdges[0]>).sourceName
  v.verifiedMinimalCutSets[0].edgeIds=[v.verifiedMinimalCutSets[0].edgeIds[0]]          // a "cut set" with one edge is invalid
  show(f)
  expect(screen.getAllByTestId('high-impact-unavailable')[0].textContent).toBe(UNAVAILABLE)
  expect(screen.getAllByTestId('cut-set-unavailable')[0].textContent).toBe(UNAVAILABLE)
  expect(screen.getAllByTestId('high-impact-row')).toHaveLength(v.highImpactRemediationEdges.length-1)
})
