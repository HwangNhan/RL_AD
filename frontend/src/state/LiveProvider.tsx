import {useCallback,useEffect,useState,type ReactNode} from 'react'
import {LiveContext,type ArtifactStatus,type LiveSelection} from './live-context'

const blankSelection: LiveSelection = {
  datasetId: '',
  taskId: '',
  runId: '',
  seed: 42,
  artifactStatus: 'empty',
}

function restoreSelection(): LiveSelection {
  try {
    const raw = localStorage.getItem('rladpath-live-selection-v2')
    if (raw) {
      const parsed = JSON.parse(raw) as Partial<LiveSelection>
      const runId = typeof parsed.runId === 'string' ? parsed.runId : ''
      return {
        datasetId: typeof parsed.datasetId === 'string' ? parsed.datasetId : '',
        taskId: typeof parsed.taskId === 'string' ? parsed.taskId : '',
        runId,
        seed: typeof parsed.seed === 'number' ? parsed.seed : 42,
        artifactStatus: runId && ['running','ready','failed','interrupted'].includes(String(parsed.artifactStatus))
          ? parsed.artifactStatus as ArtifactStatus : 'empty',
      }
    }
    // Backward compatibility with legacy keys
    const legacyDataset = localStorage.getItem('rladpath-live-dataset') ?? ''
    const legacyTask = legacyDataset ? (localStorage.getItem(`rladpath-live-task:${legacyDataset}`) ?? '') : ''
    let legacyRun = ''
    if (legacyTask) {
      const rawRun = localStorage.getItem(`rladpath-live-run:${legacyTask}`)
      if (rawRun) {
        try {
          const parsedRun = JSON.parse(rawRun)
          if (typeof parsedRun.run_id === 'string') legacyRun = parsedRun.run_id
        } catch { /* ignore */ }
      }
    }
    return {
      datasetId: legacyDataset,
      taskId: legacyTask,
      runId: legacyRun,
      seed: 42,
      artifactStatus: legacyRun ? 'ready' : 'empty',
    }
  } catch {
    return blankSelection
  }
}

export default function LiveProvider({children}: {children: ReactNode}) {
  const [sourceMode, setSourceModeState] = useState<'live' | 'saved'>(() => {
    return localStorage.getItem('rladpath-source-mode') === 'saved' ? 'saved' : 'live'
  })
  const [selection, setSelection] = useState<LiveSelection>(restoreSelection)

  const setMode = useCallback((mode: 'live' | 'saved') => {
    try {
      localStorage.setItem('rladpath-source-mode', mode)
    } catch { /* optional */ }
    setSourceModeState(mode)
  }, [])

  const publish = useCallback((patch: Partial<LiveSelection>) => {
    setSelection(prev => {
      const next = {...prev, ...patch}
      if (JSON.stringify(prev) === JSON.stringify(next)) return prev
      try {
        localStorage.setItem('rladpath-live-selection-v2', JSON.stringify(next))
        if (next.datasetId) {
          localStorage.setItem('rladpath-live-dataset', next.datasetId)
          if (next.taskId) {
            localStorage.setItem(`rladpath-live-task:${next.datasetId}`, next.taskId)
            if (next.runId) {
              localStorage.setItem(`rladpath-live-run:${next.taskId}`, JSON.stringify({run_id: next.runId}))
            } else {
              localStorage.removeItem(`rladpath-live-run:${next.taskId}`)
            }
          }
        }
        if (!next.runId && next.taskId) {
          localStorage.removeItem(`rladpath-live-run:${next.taskId}`)
        }
      } catch { /* optional */ }
      return next
    })
  }, [])

  const clearStaleRun = useCallback(() => {
    setSelection(prev => {
      const next: LiveSelection = {...prev, runId: '', artifactStatus: 'empty'}
      try {
        localStorage.setItem('rladpath-live-selection-v2', JSON.stringify(next))
        if (prev.taskId) {
          localStorage.removeItem(`rladpath-live-run:${prev.taskId}`)
        }
        const toRemove: string[] = []
        for (let i = 0; i < localStorage.length; i++) {
          const k = localStorage.key(i)
          if (k && k.startsWith('rladpath-live-run:')) {
            toRemove.push(k)
          }
        }
        toRemove.forEach(k => localStorage.removeItem(k))
      } catch { /* optional */ }
      return next
    })
  }, [])

  const reset = useCallback(() => {
    setSelection(blankSelection)
    try {
      localStorage.removeItem('rladpath-live-selection-v2')
    } catch { /* optional */ }
  }, [])

  useEffect(() => {
    try {
      localStorage.setItem('rladpath-live-selection-v2', JSON.stringify(selection))
    } catch { /* optional */ }
  }, [selection])

  return (
    <LiveContext.Provider value={{sourceMode, setMode, selection, publish, reset, clearStaleRun}}>
      {children}
    </LiveContext.Provider>
  )
}
