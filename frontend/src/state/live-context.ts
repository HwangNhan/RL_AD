import {createContext,useContext} from 'react'

export type ArtifactStatus = 'empty'|'running'|'ready'|'failed'|'interrupted'

export interface LiveSelection {
  datasetId: string
  taskId: string
  runId: string
  seed?: number
  artifactStatus: ArtifactStatus
}

export interface LiveSession {
  sourceMode: 'live' | 'saved'
  setMode: (mode: 'live' | 'saved') => void
  selection: LiveSelection
  publish: (value: Partial<LiveSelection>) => void
  reset: () => void
  clearStaleRun: () => void
}

export const LiveContext = createContext<LiveSession | null>(null)
export const useLiveSession = () => useContext(LiveContext)
