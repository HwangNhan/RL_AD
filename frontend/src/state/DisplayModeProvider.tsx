import {useMemo,useState,type ReactNode} from 'react'
import {DisplayModeContext,type DisplayMode} from './display-mode'

export default function DisplayModeProvider({children}:{children:ReactNode}) {
  const [mode,setModeState] = useState<DisplayMode>(() => localStorage.getItem('rladpath-display-mode') === 'research' ? 'research' : 'demo')
  const setMode = (next:DisplayMode) => {
    localStorage.setItem('rladpath-display-mode',next)
    setModeState(next)
  }
  const value = useMemo(() => ({mode,setMode,research:mode === 'research'}),[mode])
  return <DisplayModeContext.Provider value={value}>{children}</DisplayModeContext.Provider>
}
