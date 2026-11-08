// Real headless Edge at a forced phone width. Measures horizontal overflow of the page and writes a screenshot.
//   node scripts/r3_probes/rl_final_narrow_probe.mjs BASE_URL PROFILE_DIR SHOT_DIR
import {spawn} from 'node:child_process'
import {writeFileSync} from 'node:fs'
import {join} from 'node:path'

const [base,profile,shots] = process.argv.slice(2)
const EDGE = 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'
const PORT = 9377,WIDTH = 390,HEIGHT = 1400
const sleep = ms => new Promise(r => setTimeout(r,ms))
const edge = spawn(EDGE,['--headless=new','--disable-gpu','--no-first-run',`--remote-debugging-port=${PORT}`,`--user-data-dir=${profile}`,'about:blank'],{stdio:'ignore'})
const out = []
try {
  let target
  for (let i = 0; i < 60 && !target; i++) {
    await sleep(500)
    try {target = (await (await fetch(`http://127.0.0.1:${PORT}/json`)).json()).find(t => t.type === 'page')} catch {/* not up yet */}
  }
  const socket = new WebSocket(target.webSocketDebuggerUrl)
  await new Promise(r => socket.addEventListener('open',r))
  let id = 0
  const waiting = new Map()
  socket.addEventListener('message',e => {const m = JSON.parse(e.data);if (m.id && waiting.has(m.id)) {waiting.get(m.id)(m.result);waiting.delete(m.id)}})
  const send = (method,params={}) => new Promise(r => {const n = ++id;waiting.set(n,r);socket.send(JSON.stringify({id:n,method,params}))})
  await send('Emulation.setDeviceMetricsOverride',{width:WIDTH,height:HEIGHT,deviceScaleFactor:1,mobile:false})
  const measure = `JSON.stringify((()=>{const w=innerWidth;const d=document.documentElement;const bad=[...document.querySelectorAll('main *, .workspace *')].filter(el=>{for(let a=el.parentElement;a;a=a.parentElement){if(['auto','scroll'].includes(getComputedStyle(a).overflowX))return false};const r=el.getBoundingClientRect();return r.width>0&&r.right>w+1}).slice(0,5).map(el=>el.tagName+'.'+String(el.className).slice(0,50));const scrollers=[...document.querySelectorAll('body *')].filter(el=>['auto','scroll'].includes(getComputedStyle(el).overflowX)&&el.scrollWidth>el.clientWidth+1&&!el.classList.contains('comparison-table-wrap')).map(el=>el.tagName+'.'+String(el.className).slice(0,40)+'['+(el.getAttribute('role')||'')+']');const tables=[...document.querySelectorAll('table')];return {innerWidth:w,scrollWidth:d.scrollWidth,overflow:d.scrollWidth>w+1,outsideViewport:bad,sidewaysScrollers:scrollers,tables:tables.length,tablesInScroller:tables.filter(t=>t.closest('.comparison-table-wrap')).length,loaded:!!document.querySelector('[data-testid="q-wins"] table')}})())`
  for (const [name,path] of [['final_results','/rl-final-results'],['strengths','/rl-training-evidence?tab=strengths']]) {
    await send('Page.navigate',{url:base + path})
    let value = {}
    for (let i = 0; i < 40; i++) {
      await sleep(500)
      value = JSON.parse((await send('Runtime.evaluate',{expression:measure})).result.value)
      if (value.loaded) break
    }
    const shot = await send('Page.captureScreenshot',{format:'png'})
    writeFileSync(join(shots,`official_390_${name}.png`),Buffer.from(shot.data,'base64'))
    out.push({page:name,...value})
  }
  socket.close()
} finally {
  edge.kill()
}
console.log(JSON.stringify(out))
