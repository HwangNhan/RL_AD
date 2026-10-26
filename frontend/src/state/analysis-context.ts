import {createContext,useContext} from 'react'
import type {Dataset,GraphNode,AttackPath,Algorithm} from '@/types'
export interface Selection {datasetId:string;sourceId:string;targetId:string;algorithm:Algorithm;pathId:string;highlightNodeId:string;highlightEdgeId:string}
export interface AnalysisState {
  datasets:Dataset[];dataset?:Dataset;sources:GraphNode[];targets:GraphNode[];selection:Selection;
  selectedPath:AttackPath|null;loading:boolean;error:string;
  selectDataset:(id:string)=>void;updateSelection:(patch:Partial<Selection>)=>void;
  selectPath:(path:AttackPath|null)=>void;retry:()=>void
}
export const AnalysisContext=createContext<AnalysisState|null>(null)
export function useAnalysis() {const context=useContext(AnalysisContext);if(!context)throw new Error('AnalysisProvider missing');return context}
