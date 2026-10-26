declare module 'cytoscape-fcose' {
  import type { Ext, LayoutOptions } from 'cytoscape'
  export interface FcoseLayoutOptions extends LayoutOptions {
    name: 'fcose'
    quality?: 'draft' | 'default' | 'proof'
    randomize?: boolean
    animate?: boolean
    fit?: boolean
    padding?: number
    numIter?: number
    nodeRepulsion?: number
    idealEdgeLength?: number
  }
  const extension: Ext
  export default extension
}
