import {createContext,useContext} from 'react'

export type DisplayMode = 'demo' | 'research'

export interface DisplayModeState {
  mode: DisplayMode
  setMode: (mode: DisplayMode) => void
  research: boolean
}

export const DisplayModeContext = createContext<DisplayModeState | null>(null)

export function useDisplayMode() {
  const value = useContext(DisplayModeContext)
  if (!value) throw new Error('DisplayModeProvider missing')
  return value
}
