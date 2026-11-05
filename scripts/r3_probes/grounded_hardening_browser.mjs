// grounded_release_hardening_v1: real headless Edge over the DevTools protocol, desktop and narrow. No training and no upload:
// the one "completed analysis" in the temporary data root is the frontend's test fixture, so the result view can be measured.
//
//   node scripts/r3_probes/grounded_hardening_browser.mjs <scratch_dir>
import {spawn} from 'node:child_process'
import {mkdirSync,openSync,readFileSync,rmSync,writeFileSync} from 'node:fs'
import {join,resolve} from 'node:path'

const scratch = resolve(process.argv[2])
const ROOT = resolve(import.meta.dirname,'../..')
const OUT = join(ROOT,'outputs/review3/grounded_release_hardening_v1')
const SHOTS = join(OUT,'screenshots')
const EDGE = 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'
const UI = 'http://127.0.0.1:5173', API = 'http://127.0.0.1:8000', CDP = 9334
const VIEWPORTS = {desktop:[1440,900],narrow:[390,844]}
const dataRoot = join(scratch,'ui_root'), edgeProfile = join(scratch,'edge_profile')
for (const d of [dataRoot,edgeProfile]) { rmSync(d,{recursive:true,force:true}); mkdirSync(d,{recursive:true}) }
mkdirSync(SHOTS,{recursive:true})

const AID = 'f'.repeat(32)
const run = join(dataRoot,'outputs/grounded_v2/analyses',AID)
mkdirSync(run,{recursive:true})
writeFileSync(join(run,'request.json'),JSON.stringify({analysisId:AID,datasetId:'TEST_FIXTURE',datasetName:'Fixture kiểm thử giao diện',entry:'E',target:'T',entryName:'E',targetName:'T',goalMode:'OBJECT_CONTROL',startedAt:'2026-11-05T00:00:00+00:00'}))
writeFileSync(join(run,'result.json'),readFileSync(join(ROOT,'frontend/src/test/fixtures/grounded_v2_generic.json')))

const checks = [], children = []
const sleep = ms => new Promise(r => setTimeout(r,ms))
const check = (name,ok,detail) => { checks.push({name,pass:!!ok,detail:ok?undefined:String(detail ?? '')}); console.log(`${ok?'PASS':'FAIL'} ${name}${ok?'':'  -> '+String(detail ?? '').slice(0,300)}`) }
function launch(name,cmd,args,cwd,env) {
  const log = openSync(join(scratch,`${name}.log`),'w')
  const child = spawn(cmd,args,{cwd,env:{...process.env,...env},stdio:['ignore',log,log]})
  children.push(child)
  return child
}
async function until(fn,ms,what) {
  const end = Date.now()+ms
  for (;;) {
    try { const v = await fn(); if (v) return v } catch { /* not ready */ }
    if (Date.now() > end) throw new Error(`timeout: ${what}`)
    await sleep(100)
  }
}
class Page {
  constructor(ws) {
    this.ws = ws; this.id = 0; this.wait = new Map(); this.exceptions = []; this.failed = []
    ws.addEventListener('message',e => {
      const m = JSON.parse(e.data)
      if (m.id && this.wait.has(m.id)) { const {ok,no} = this.wait.get(m.id); this.wait.delete(m.id); m.error ? no(new Error(JSON.stringify(m.error))) : ok(m.result) }
      if (m.method === 'Runtime.exceptionThrown') {
        const d = m.params.exceptionDetails, source = d.url ?? d.stackTrace?.callFrames?.[0]?.url ?? ''
        if (source.startsWith(UI)) this.exceptions.push(`${source} :: ${d.text} ${d.exception?.description ?? ''}`.slice(0,300))
      }
      if (m.method === 'Network.responseReceived' && m.params.response.status >= 500) this.failed.push(`${m.params.response.status} ${m.params.response.url}`)
    })
  }
  send(method,params={}) { const id = ++this.id; this.ws.send(JSON.stringify({id,method,params})); return new Promise((ok,no) => this.wait.set(id,{ok,no})) }
  async js(expr) {
    const r = await this.send('Runtime.evaluate',{expression:expr,awaitPromise:true,returnByValue:true})
    if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description ?? r.exceptionDetails.text)
    return r.result.value
  }
  go(url) { return this.send('Page.navigate',{url}) }
  has(sel) { return this.js(`!!document.querySelector(${JSON.stringify(sel)})`) }
  path() { return this.js('location.pathname') }
  size([width,height]) { return this.send('Emulation.setDeviceMetricsOverride',{width,height,deviceScaleFactor:1,mobile:false}) }
  nav() { return this.js(`[...document.querySelectorAll('nav[aria-label="Điều hướng chính"] a')].map(a=>a.getAttribute('title'))`) }
  async shot(name) {
    const {data} = await this.send('Page.captureScreenshot',{format:'png'})
    writeFileSync(join(SHOTS,`${name}.png`),Buffer.from(data,'base64'))
  }
  // Horizontal overflow of the page, and any visible element sticking out of the viewport outside a scrolling container.
  overflow() {
    return this.js(`(()=>{const w=window.innerWidth;const out=[];
      for(const e of document.querySelectorAll('.application-shell *')){
        const r=e.getBoundingClientRect();if(r.width===0||r.height===0||r.right<=w+1)continue;
        let p=e.parentElement,clipped=false;while(p){const s=getComputedStyle(p);if(['auto','scroll','hidden','clip'].includes(s.overflowX)&&!p.matches('.application-shell')&&!p.matches('.application-main')&&!p.matches('.page-scroll')){clipped=true;break}p=p.parentElement}
        if(!clipped)out.push((e.tagName+'.'+String(e.className).slice(0,40)+' right='+Math.round(r.right)))}
      const scroll=document.querySelector('.page-scroll');
      return {viewport:w,documentScroll:document.documentElement.scrollWidth,pageScroll:scroll?scroll.scrollWidth:0,pageClient:scroll?scroll.clientWidth:0,offenders:out.slice(0,6)}})()`)
  }
}
function fits(o) { return o.documentScroll <= o.viewport && o.pageScroll <= o.pageClient && o.offenders.length === 0 }

async function main() {
  const py = process.env.PYTHON ?? 'python'
  launch('backend',py,['-m','uvicorn','rladpath.api.main:app','--app-dir','src','--host','127.0.0.1','--port','8000'],ROOT,{RLADPATH_DATA_ROOT:dataRoot,PYTHONDONTWRITEBYTECODE:'1',PYTHONIOENCODING:'utf-8'})
  await until(async () => (await fetch(`${API}/api/health`)).ok,60000,'backend health')
  launch('frontend',process.execPath,[join(ROOT,'frontend/node_modules/vite/bin/vite.js'),'--host','127.0.0.1','--port','5173','--strictPort'],join(ROOT,'frontend'),{RLADPATH_API_URL:API})
  await until(async () => (await fetch(`${UI}/grounded`)).ok,60000,'frontend')
  launch('edge',EDGE,['--headless=new',`--remote-debugging-port=${CDP}`,`--user-data-dir=${edgeProfile}`,'--no-first-run','--disable-gpu','about:blank'],ROOT,{})
  const targets = await until(async () => { const t = await (await fetch(`http://127.0.0.1:${CDP}/json`)).json(); return t.find(x => x.type === 'page') ? t : null },30000,'edge')
  const ws = new WebSocket(targets.find(x => x.type === 'page').webSocketDebuggerUrl)
  await new Promise((ok,no) => { ws.addEventListener('open',ok); ws.addEventListener('error',no) })
  const page = new Page(ws)
  for (const domain of ['Page','Runtime','DOM','Network']) await page.send(`${domain}.enable`)

  await page.size(VIEWPORTS.desktop)
  await page.go(`${UI}/`)
  await until(async () => (await page.path()) === '/grounded',30000,'redirect to /grounded')
  check('/ redirects to /grounded',true)
  await until(() => page.has('input[type=file]'),30000,'grounded page')
  check('Demo Mode is the default',(await page.js(`document.querySelector('select[aria-label="Chế độ hiển thị"]').value`)) === 'demo')
  const demoNav = await page.nav()
  check('Demo navigation has only the two final pages',JSON.stringify(demoNav) === JSON.stringify(['Phân tích grounded-v2','Kết quả RL cuối']),demoNav)
  check('brand link goes to /grounded',(await page.js(`document.querySelector('.project-brand').getAttribute('href')`)) === '/grounded')

  for (const [label,size] of Object.entries(VIEWPORTS)) {
    await page.size(size)
    await page.go(`${UI}/grounded`)
    await until(() => page.has('input[type=file]'),30000,'grounded page')
    await until(() => page.has('[data-testid=grounded-history] button, [aria-label="Lịch sử grounded-v2"] button'),30000,'history row')
    let o = await page.overflow()
    check(`${label}: /grounded has no horizontal overflow`,fits(o),JSON.stringify(o))
    check(`${label}: /grounded mentions no A3`,!/\bA3\b/i.test(await page.js(`document.querySelector('.page-scroll').innerText`)))
    await page.shot(`${label}_grounded`)

    await page.js(`document.querySelector('[aria-label="Lịch sử grounded-v2"] button').click()`)
    await until(() => page.has('[data-testid=method-card-q_learning]'),30000,'fixture result view')
    await sleep(200)
    o = await page.overflow()
    check(`${label}: result view has no horizontal overflow (test fixture)`,fits(o),JSON.stringify(o))
    check(`${label}: result view mentions no A3`,!/\bA3\b/i.test(await page.js(`document.querySelector('.page-scroll').innerText`)))
    await page.shot(`${label}_grounded_fixture_result`)

    await page.go(`${UI}/rl-final-results`)
    await until(() => page.has('[data-testid=evidence-strengths]'),30000,'evidence page')
    await sleep(300)
    o = await page.overflow()
    check(`${label}: /rl-final-results has no horizontal overflow`,fits(o),JSON.stringify(o))
    const text = await page.js(`document.querySelector('.page-scroll').innerText`)
    check(`${label}: /rl-final-results mentions no A3`,!/\bA3\b/i.test(text))
    check(`${label}: /rl-final-results shows the locked return 50,56`,text.includes('50,56'),text.slice(0,200))
    check(`${label}: /rl-final-results has no broken figure`,await page.js(`[...document.images].every(i=>i.complete&&i.naturalWidth>0)`))
    await page.shot(`${label}_rl_final_results`)

    await page.go(`${UI}/review2`)
    await until(() => page.has('[data-testid=archive-notice]'),30000,'archive notice')
    o = await page.overflow()
    check(`${label}: archive notice fits`,fits(o) || o.offenders.every(x => !x.includes('archive')),JSON.stringify(o))
  }

  await page.size(VIEWPORTS.desktop)
  await page.go(`${UI}/review2`)
  await until(() => page.has('[data-testid=archive-notice]'),30000,'archive notice')
  check('legacy route opened in Demo Mode shows the archive notice',true)
  await page.js(`document.querySelector('[data-testid=archive-notice] button').click()`)
  await until(async () => !(await page.has('[data-testid=archive-notice]')),10000,'notice gone')
  const researchNav = await page.nav()
  for (const name of ['Tổng quan','Kết quả Review 2','Quá trình phát triển RL','Báo cáo','Phân tích grounded-v2','Kết quả RL cuối'])
    check(`Research / Archive Mode shows ${name}`,researchNav.includes(name),researchNav)
  check('legacy route stays open after switching',(await page.path()) === '/review2')
  await page.js(`localStorage.removeItem('rladpath-display-mode')`)

  check('no uncaught exception from app code',page.exceptions.length === 0,page.exceptions.join(' | '))
  check('no HTTP 5xx',page.failed.length === 0,page.failed.join(' | '))
}

let fatal = null
try { await main() } catch (error) { fatal = String(error?.stack ?? error); check('probe finished',false,fatal) }
for (const c of [...children].reverse()) {
  if (process.platform === 'win32') await Promise.race([new Promise(r => spawn('taskkill',['/F','/T','/PID',String(c.pid)],{stdio:'ignore'}).on('exit',r)),sleep(15000)])
  else c.kill()
}
const passed = checks.filter(c => c.pass).length
writeFileSync(join(OUT,'browser_checks.json'),JSON.stringify({passed,total:checks.length,viewports:VIEWPORTS,fixtureOnly:true,checks},null,1))
console.log(`${passed}/${checks.length} browser checks passed`)
process.exit(passed === checks.length && !fatal ? 0 : 1)
