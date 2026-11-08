import {createContext,useContext} from 'react'

export interface DisplayModeState {
  research: boolean
}

export const DisplayModeContext = createContext<DisplayModeState | null>(null)

export function useDisplayMode() {
  const value = useContext(DisplayModeContext)
  if (!value) throw new Error('DisplayModeProvider missing')
  return value
}
