// Real headless Edge through CDP: load a URL, wait until `ready` (a CSS selector) exists or 20 s pass, print the page HTML.
//   node scripts/r3_probes/cdp_dom.mjs URL PROFILE_DIR [READY_SELECTOR]
// Used because `msedge --dump-dom` returned an empty page after an Edge update on 2026-11-06.
import {spawn} from 'node:child_process'
const [url,profile,ready='body'] = process.argv.slice(2)
const EDGE = 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'
const PORT = 9378 + Math.floor(Math.random()*500)
const sleep = ms => new Promise(r => setTimeout(r,ms))
const edge = spawn(EDGE,['--headless=new','--disable-gpu','--no-first-run',`--remote-debugging-port=${PORT}`,`--user-data-dir=${profile}`,'about:blank'],{stdio:'ignore'})
try {
  let target
  for (let i = 0; i < 60 && !target; i++) { await sleep(500); try {target = (await (await fetch(`http://127.0.0.1:${PORT}/json`)).json()).find(t => t.type === 'page')} catch {} }
  const socket = new WebSocket(target.webSocketDebuggerUrl)
  await new Promise(r => socket.addEventListener('open',r))
  let id = 0; const waiting = new Map()
  socket.addEventListener('message',e => {const m = JSON.parse(e.data); if (m.id && waiting.has(m.id)) {waiting.get(m.id)(m.result); waiting.delete(m.id)}})
  const send = (method,params={}) => new Promise(r => {const n = ++id; waiting.set(n,r); socket.send(JSON.stringify({id:n,method,params}))})
  await send('Emulation.setDeviceMetricsOverride',{width:1500,height:1400,deviceScaleFactor:1,mobile:false})
  await send('Page.navigate',{url})
  for (let i = 0; i < 40; i++) { await sleep(500); const r = await send('Runtime.evaluate',{expression:`!!document.querySelector(${JSON.stringify(ready)})`}); if (r.result.value) break }
  await sleep(1500)
  const html = await send('Runtime.evaluate',{expression:'document.documentElement.outerHTML'})
  process.stdout.write(html.result.value)
  socket.close()
} finally { edge.kill() }
