// Graph tooltip placement and style (kept out of the component file for React fast refresh).
/** Keeps the tooltip inside the graph frame (rendered coordinates are relative to the frame). */
export function tooltipBox(t:{x:number;y:number},width:number,height:number){
  const maxWidth=Math.max(160,Math.min(360,width-16))
  return {maxWidth,left:Math.max(8,Math.min(t.x+12,width-maxWidth-8)),top:Math.max(8,Math.min(t.y+12,height-140))}
}

/** Text wraps inside the box: cache keys and SIDs are long unbreakable tokens (overflowWrap 'anywhere'). */
export const TOOLTIP_STYLE={whiteSpace:'pre-line',overflowWrap:'anywhere',background:'#0f172a',color:'#f8fafc',border:'1px solid #475569',
  borderRadius:6,padding:8,zIndex:50,fontSize:12} as const
