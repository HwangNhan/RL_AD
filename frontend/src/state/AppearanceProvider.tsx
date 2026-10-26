import {useEffect,useState,type ReactNode} from 'react'
import {AppearanceContext,useAppearance,type Appearance} from './appearance'
const key='rl-adpath-appearance-v1'
export function AppearanceProvider({children}:{children:ReactNode}) {
  const [theme,setTheme]=useState<Appearance>(()=>{try{const value=localStorage.getItem(key);return value==='dark'||value==='research'?value:'light'}catch{return 'light'}})
  useEffect(()=>{document.documentElement.dataset.theme=theme;document.documentElement.classList.toggle('dark',theme==='dark');try{localStorage.setItem(key,theme)}catch{/* Optional browser storage. */}},[theme])
  return <AppearanceContext.Provider value={{theme,setTheme}}>{children}</AppearanceContext.Provider>
}
export function AppearancePicker({label='Phong cách giao diện'}:{label?:string}){const {theme,setTheme}=useAppearance();return <label className="appearance-picker"><span>Giao diện</span><select aria-label={label} value={theme} onChange={e=>setTheme(e.target.value as Appearance)}><option value="light">Sáng · Dễ sử dụng</option><option value="dark">Tối · Phân tích</option><option value="research">Tông tím · Nghiên cứu</option></select></label>}
