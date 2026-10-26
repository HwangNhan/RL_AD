import {createContext,useContext} from 'react'
export type Appearance='light'|'dark'|'research'
export const AppearanceContext=createContext<{theme:Appearance;setTheme:(value:Appearance)=>void}|null>(null)
export function useAppearance(){const value=useContext(AppearanceContext);if(!value)throw new Error('AppearanceProvider missing');return value}
