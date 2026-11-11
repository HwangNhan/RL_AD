// UAT regression (closure v1): a long unbreakable token (cacheKey, SID) ran past the tooltip's right border. The box stays
// inside the graph frame and the text wraps inside the box.
import {expect,it} from 'vitest'
import {TOOLTIP_STYLE,tooltipBox} from '@/components/grounded-v4/graph-tooltip'

it('tooltip text wraps anywhere, so long cache keys and SIDs stay inside the box',()=>{
  expect(TOOLTIP_STYLE.overflowWrap).toBe('anywhere')
  expect(TOOLTIP_STYLE.whiteSpace).toBe('pre-line')
})

it('the tooltip box never leaves the graph frame horizontally (frame widths of phones to desktops)',()=>{
  for(const width of [260,390,700,1085,1440])for(const x of [0,width/2,width-1]){
    const b=tooltipBox({x,y:10},width,620)
    expect(b.left).toBeGreaterThanOrEqual(8)
    expect(b.left+b.maxWidth).toBeLessThanOrEqual(width-8)
  }
})
