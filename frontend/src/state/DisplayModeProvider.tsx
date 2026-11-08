import {type ReactNode} from 'react'
import {DisplayModeContext} from './display-mode'

const ONE_MODE = {research:true}

/** The app has one mode. Pages keep reading `research`, which is always true. */
export default function DisplayModeProvider({children}:{children:ReactNode}) {
  return <DisplayModeContext.Provider value={ONE_MODE}>{children}</DisplayModeContext.Provider>
}
