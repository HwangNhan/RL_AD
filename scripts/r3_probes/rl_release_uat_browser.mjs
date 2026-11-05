// rl_release_uat_v1 section 8: interactive browser UAT, driving a real headless Edge over the DevTools protocol (no extra dependency: Node's
// built-in WebSocket). Starts backend + frontend with the launcher's commands in a clean data root, stops all it started.
//
//   node scripts/r3_probes/rl_release_uat_browser.mjs <label> <scratch_dir>
import {spawn} from 'node:child_process'
import {existsSync,mkdirSync,openSync,readFileSync,readdirSync,rmSync,statSync,writeFileSync} from 'node:fs'
import {join,resolve} from 'node:path'

const [label,scratch] = process.argv.slice(2)
const ROOT = resolve(import.meta.dirname,'../..')
const OUT = join(ROOT,'outputs/review3/rl_final_integration_v1/release_uat_v1')
const SHOTS = join(OUT,'screenshots')
const PRIMARY = join(ROOT,'outputs/v2_2/graphs/seed2026102602/v22_dev_2026102602/converted/v22_dev_2026102602.zip')   // ADSynth; never an A3-lab ZIP
const EDGE = 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'
const UI = 'http://127.0.0.1:5173', API = 'http://127.0.0.1:8000', CDP = 9333
const dataRoot = join(scratch,`${label}_ui_root`), downloads = join(scratch,`${label}_downloads`), edgeProfile = join(scratch,`${label}_edge`)
for (const d of [dataRoot,downloads,edgeProfile]) { rmSync(d,{recursive:true,force:true}); mkdirSync(d,{recursive:true}) }
mkdirSync(SHOTS,{recursive:true})
const broken = join(scratch,'broken_upload.zip'); writeFileSync(broken,'PK\x03\x04 truncated')

const checks = [], runtime = [], children = [], T0 = Date.now()
const sleep = ms => new Promise(r => setTimeout(r,ms))
function check(step,name,ok,detail) {
  checks.push({step,name,pass:!!ok,at_seconds:Math.round((Date.now()-T0)/100)/10,detail:ok?undefined:String(detail ?? '')})
  console.log(`${ok?'PASS':'FAIL'} ${step} ${name}${ok?'':'  -> '+String(detail ?? '').slice(0,240)}`)
}
function launch(name,cmd,args,cwd,env) {
  const log = openSync(join(scratch,`${label}_${name}.log`),'w')
  const child = spawn(cmd,args,{cwd,env:{...process.env,...env},stdio:['ignore',log,log]})
  children.push(child)
  runtime.push({name,command:[cmd,...args].join(' '),pid:child.pid,cwd,started:Date.now()})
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
    this.ws = ws; this.id = 0; this.wait = new Map(); this.exceptions = []; this.foreign = []; this.failed = []
    ws.addEventListener('message',e => {
      const m = JSON.parse(e.data)
      if (m.id && this.wait.has(m.id)) { const {ok,no} = this.wait.get(m.id); this.wait.delete(m.id); m.error ? no(new Error(JSON.stringify(m.error))) : ok(m.result) }
      if (m.method === 'Runtime.exceptionThrown') {
        const d = m.params.exceptionDetails, source = d.url ?? d.stackTrace?.callFrames?.[0]?.url ?? ''
        const row = `${source} :: ${d.text} ${d.exception?.description ?? ''}`.slice(0,300)
        // Only code served by the app counts as an app failure; Edge's own injected scripts are recorded separately.
        ;(source.startsWith(UI) ? this.exceptions : this.foreign).push(row)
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
  text(sel) { return this.js(`document.querySelector(${JSON.stringify(sel)})?.innerText ?? ''`) }
  async clickText(selector,text) {
    const box = await this.js(`(()=>{const e=[...document.querySelectorAll(${JSON.stringify(selector)})].find(x=>x.innerText.includes(${JSON.stringify(text)}));if(!e)return null;e.scrollIntoView({block:'center'});const r=e.getBoundingClientRect();return {x:r.x+r.width/2,y:r.y+r.height/2,disabled:!!e.disabled}})()`)
    if (!box) throw new Error(`no ${selector} with text ${text}`)
    if (box.disabled) throw new Error(`disabled: ${text}`)
    for (const type of ['mousePressed','mouseReleased']) await this.send('Input.dispatchMouseEvent',{type,x:box.x,y:box.y,button:'left',clickCount:1})
  }
  async type(sel,value) {
    await this.js(`document.querySelector(${JSON.stringify(sel)}).focus();document.querySelector(${JSON.stringify(sel)}).select()`)
    await this.send('Input.insertText',{text:value})
  }
  async choose(aria,matcher) {   // a real <select> change, seen by React exactly like a user's choice
    return this.js(`(()=>{const s=document.querySelector('select[aria-label=${JSON.stringify(aria)}]');const o=[...s.options].find(o=>o.text.toUpperCase().includes(${JSON.stringify(matcher.toUpperCase())}));if(!o)return null;Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype,'value').set.call(s,o.value);s.dispatchEvent(new Event('change',{bubbles:true}));return o.text})()`)
  }
  async upload(path) {
    const {root} = await this.send('DOM.getDocument')
    const {nodeId} = await this.send('DOM.querySelector',{nodeId:root.nodeId,selector:'input[type=file]'})
    await this.send('DOM.setFileInputFiles',{nodeId,files:[path]})
  }
  async shot(name,step) {
    const t = Date.now()
    const {data} = await this.send('Page.captureScreenshot',{format:'png',captureBeyondViewport:true})
    timing.push({screenshot:name,seconds:(Date.now()-t)/1000})
    writeFileSync(join(SHOTS,`${name}.png`),Buffer.from(data,'base64'))
    shots.push({file:`${name}.png`,step})
  }
}
const shots = [], timing = []

async function setStart(page,start,goal,mode) {
  await until(() => page.has('input[placeholder="tên hoặc SID"]'),30000,'start/goal form')
  await page.type('input[placeholder="tên hoặc SID"]',start)
  await until(() => page.choose('Start',start),20000,'start option')
  await page.type('input[placeholder="tên hoặc SID"]',goal)
  await until(() => page.choose('Goal',goal),20000,'goal option')
  await page.choose('Goal mode',mode)
}
const selected = (page,aria) => page.js(`(()=>{const s=document.querySelector('select[aria-label=${JSON.stringify(aria)}]');return s.options[s.selectedIndex]?.text})()`)

async function main() {
  const py = process.env.PYTHON ?? 'python'
  const t0 = Date.now()
  launch('backend',py,['-m','uvicorn','rladpath.api.main:app','--app-dir','src','--host','127.0.0.1','--port','8000'],ROOT,{RLADPATH_DATA_ROOT:dataRoot,PYTHONDONTWRITEBYTECODE:'1',PYTHONIOENCODING:'utf-8'})
  await until(async () => (await fetch(`${API}/api/health`)).ok,60000,'backend health')
  runtime[0].startup_seconds = (Date.now()-t0)/1000; runtime[0].health = 200
  const t1 = Date.now()
  launch('frontend',process.execPath,[join(ROOT,'frontend/node_modules/vite/bin/vite.js'),'--host','127.0.0.1','--port','5173','--strictPort'],join(ROOT,'frontend'),{RLADPATH_API_URL:API})
  await until(async () => (await fetch(`${UI}/grounded`)).ok,60000,'frontend')
  runtime[1].startup_seconds = (Date.now()-t1)/1000; runtime[1].health = (await fetch(`${UI}/api/health`)).status
  launch('edge',EDGE,['--headless=new',`--remote-debugging-port=${CDP}`,`--user-data-dir=${edgeProfile}`,'--no-first-run','--disable-gpu','--window-size=1440,1000','about:blank'],ROOT,{})
  const targets = await until(async () => { const t = await (await fetch(`http://127.0.0.1:${CDP}/json`)).json(); return t.find(x => x.type === 'page') ? t : null },30000,'edge')
  const ws = new WebSocket(targets.find(x => x.type === 'page').webSocketDebuggerUrl)
  await new Promise((ok,no) => { ws.addEventListener('open',ok); ws.addEventListener('error',no) })
  const page = new Page(ws)
  for (const domain of ['Page','Runtime','DOM','Network']) await page.send(`${domain}.enable`)
  await page.send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:downloads,eventsEnabled:false}).catch(() => {})

  // 1 open
  await page.go(`${UI}/grounded`)
  await until(() => page.has('input[type=file]'),30000,'grounded page')
  check('8.1','/grounded opens with the upload control',true)
  check('8.1','no A3 wording on /grounded',!/\bA3\b/.test(await page.text('.page-scroll')),'A3 found')
  await page.shot('uat08_01_grounded_open','8.1 mở /grounded')

  // failure in the UI: broken ZIP
  await page.upload(broken)
  await until(() => page.has('[role=alert]'),15000,'broken zip alert')
  const alertText = await page.text('[role=alert]')
  check('8.E','broken ZIP shows a readable error with a code',/mã lỗi: invalid_zip/.test(alertText) && !/ApiError|Traceback/.test(alertText),alertText)
  check('8.E','the page is not stuck busy after a failed upload',!(await page.has('[role=status]')),'status still shown')
  await page.shot('uat08_E1_broken_zip','8.E upload ZIP hỏng')

  // 2-3 upload, choose
  await page.upload(PRIMARY)
  await until(() => page.has('[data-testid=grounded-dataset]'),60000,'dataset row')
  check('8.2','ZIP upload shows the dataset',/UP_/.test(await page.text('[data-testid=grounded-dataset]')),await page.text('[data-testid=grounded-dataset]'))
  check('8.2','the old error disappears after a successful upload',!(await page.has('[role=alert]')),await page.text('[role=alert]'))
  await page.shot('uat08_02_uploaded','8.2 upload ZIP')
  await setStart(page,'WS-00000','ENTERPRISE ADMINS','OBJECT_CONTROL')
  await sleep(3000)    // long enough for the filtered search result to arrive
  const shownStart = await selected(page,'Start'), shownGoal = await selected(page,'Goal')
  check('8.3','the Start box still shows the chosen start after searching for the goal',/WS-00000/.test(shownStart ?? ''),shownStart)
  check('8.3','the Goal box shows the chosen goal',/ENTERPRISE ADMINS/.test(shownGoal ?? ''),shownGoal)
  check('8.3','the top bar does not claim "Dataset: Chưa chọn" on this page',!(await page.text('.project-topbar')).includes('Chưa chọn'),'top bar still says Chưa chọn')
  await page.shot('uat08_03_selected','8.3 chọn start/goal')

  // 4-6 analyze with progress
  await page.clickText('button','Chạy phân tích')
  const phases = new Set()
  const end = Date.now()+180000
  while (Date.now() < end) {
    if (await page.has('[data-testid=grounded-progress]')) phases.add((await page.text('[data-testid=grounded-progress] p')).trim())
    if (await page.has('[data-testid=grounded-result]') || await page.has('[role=alert]')) break
    await sleep(40)
  }
  check('8.4','Analyze navigates to the analysis URL',/\/grounded\/[0-9a-f]{32}$/.test(await page.js('location.pathname')),await page.js('location.pathname'))
  check('8.5','progress is visible during the run',phases.size >= 1,[...phases].join(' | '))
  runtime.push({progress_phases_seen:[...phases]})
  check('8.6','run reaches the result view',await page.has('[data-testid=grounded-result]'),await page.text('[role=alert]'))
  const firstUrl = await page.js('location.pathname')
  await page.shot('uat08_06_completed','8.6 completed: kết quả lần chạy đầu')

  // 7-10
  const cards = await page.js(`[...document.querySelectorAll('[data-testid^=method-card-]')].map(c=>c.dataset.testid)`)
  check('8.7','exactly three method cards',JSON.stringify(cards) === JSON.stringify(['method-card-q_learning','method-card-dijkstra','method-card-greedy']),cards)
  for (const [k,l] of [['q_learning','Q-learning — học từ trải nghiệm'],['dijkstra','Dijkstra — đường ít bước nhất'],['greedy','Greedy — bước gần mục tiêu nhất']])
    check('8.7',`card label: ${l}`,(await page.text(`[data-testid=method-card-${k}]`)).includes(l))
  check('8.7','variants are shown',(await page.text('[data-testid=variant-dijkstra]')).includes('static_fewest_hop_abort') && (await page.text('[data-testid=variant-greedy]')).includes('topology_only_hop_greedy'))
  check('8.7','first run says cache miss',(await page.text('[data-testid=q-cache]')).includes('cache miss'),await page.text('[data-testid=q-cache]'))
  const head = await page.js(`[...document.querySelectorAll('table[aria-label="Bảng chỉ số ba phương pháp"] thead th')].map(t=>t.innerText.trim())`)
  check('8.8','metric table has only the three methods',JSON.stringify(head) === JSON.stringify(['Chỉ số','Q-learning','Dijkstra','Greedy','Q so với Dijkstra','Q so với Greedy']),head)
  const rows = await page.js(`document.querySelectorAll('table[aria-label="Bảng chỉ số ba phương pháp"] tbody tr').length`)
  check('8.8','metric table has rows',rows >= 8,rows)
  const paths = await page.js(`[...document.querySelectorAll('ol[aria-label^="Đường đi của"]')].map(o=>o.innerText)`)
  check('8.9','a path is drawn for each method',paths.length === 3 && paths.every(p => /ENTERPRISE ADMINS/.test(p)),paths)
  const choke = await page.js(`['q_learning','dijkstra','greedy'].map(k=>document.querySelectorAll('[data-testid=choke-'+k+'] ol li').length)`)
  check('8.10','choke top-3 for each method',JSON.stringify(choke) === '[3,3,3]',choke)
  check('8.10','choke note says clone, not real AD',(await page.text('[data-testid=grounded-result]')).includes('bản sao graph'))

  // 11 history
  const histRows = await page.js(`document.querySelectorAll('[data-testid=grounded-history] tbody tr').length`)
  check('8.11','history lists the run',histRows >= 1,histRows)
  await page.shot('uat08_11_history','8.11 lịch sử')
  await page.js(`location.reload()`)
  await sleep(1000)     // the old document must be gone before the result is looked for
  await until(() => page.has('[data-testid=grounded-result]'),30000,'reload result')
  check('8.11','reloading the analysis URL shows the stored result',(await page.js('location.pathname')) === firstUrl)

  // 12 export: real clicks, real downloaded files
  for (const f of ['JSON','CSV','MD']) {
    const before = readdirSync(downloads).length
    await page.clickText('a',`Xuất ${f}`)
    await until(() => readdirSync(downloads).filter(x => !x.endsWith('.crdownload') && !x.endsWith('.tmp')).length > before,15000,`download ${f}`).then(() => check('8.12',`Export ${f} downloads a file`,true),e => check('8.12',`Export ${f} downloads a file`,false,e.message))
  }
  const files = readdirSync(downloads)
  const jsonFile = files.find(x => x.endsWith('.json'))
  if (jsonFile) {
    const exported = JSON.parse(readFileSync(join(downloads,jsonFile),'utf8'))
    const api = await (await fetch(`${API}/api/analysis/grounded-v2/${firstUrl.split('/').pop()}`)).json()
    check('8.12','downloaded JSON equals the API result',JSON.stringify(exported) === JSON.stringify(api.result))
  }
  runtime.push({downloads:files.map(x => ({name:x,bytes:statSync(join(downloads,x)).size}))})

  // 13 run again: cache hit
  await page.clickText('a','Phân tích task khác')
  await until(() => page.has('input[type=file]'),15000,'back to form')
  await page.upload(PRIMARY)    // same ZIP again: the duplicate is reused, no error
  await until(() => page.has('[data-testid=grounded-dataset]'),30000,'dataset row again')
  check('8.13','re-uploading the same ZIP reuses the dataset without an error',!(await page.has('[role=alert]')),await page.text('[role=alert]'))
  await setStart(page,'WS-00000','ENTERPRISE ADMINS','OBJECT_CONTROL')
  await sleep(300)
  await page.clickText('button','Chạy phân tích')
  await until(async () => (await page.has('[data-testid=grounded-result]')) && (await page.js('location.pathname')) !== firstUrl,120000,'second result')
  const cacheText = await page.text('[data-testid=q-cache]')
  check('8.13','second run says cache hit, nothing trained',cacheText.includes('cache hit') && cacheText.includes('không train lại'),cacheText)
  await page.shot('uat08_13_cache_hit','8.13 chạy lại: cache hit')

  // failure in the UI: no path
  await page.clickText('a','Phân tích task khác')
  await until(() => page.has('input[type=file]'),15000,'form')
  await page.upload(PRIMARY)
  await until(() => page.has('[data-testid=grounded-dataset]'),30000,'dataset row')
  await setStart(page,'DVILLAMAYOR00001','ENTERPRISE ADMINS','OBJECT_CONTROL')
  await sleep(300)
  await page.clickText('button','Chạy phân tích')
  await until(() => page.has('[role=alert]'),120000,'no path alert').catch(() => {})
  const noPath = await page.text('[role=alert]')
  check('8.E','no path shows a stable code and no result',noPath.includes('mã lỗi: no_path') && !(await page.has('[data-testid=grounded-result]')),noPath)
  check('8.E','no spinner is left after the failure',!(await page.has('[data-testid=grounded-progress]')),'progress still shown')
  await page.shot('uat08_E2_no_path','8.E không có đường start→goal')

  // 14-15 evidence page, through the navigation
  await page.clickText('a','Kết quả RL cuối')
  await until(() => page.has('[data-testid=rl-final-results]'),30000,'evidence page')
  const body = await page.text('[data-testid=rl-final-results]')
  for (const v of ['Return 50,56','Return 37,79','Return 42,81']) check('8.14',`shows ${v}`,body.includes(v))
  check('8.14','no A3 wording on /rl-final-results',!/\bA3\b/.test(body))
  const ret = await page.js(`[...document.querySelectorAll('table[aria-label="Bảng chính holdout"] tbody tr')].find(r=>r.innerText.startsWith('Expected return'))?.innerText`)
  check('8.15','return vs Greedy reads "Chưa xác nhận", never a win',/Q thắng[\s\S]*Chưa xác nhận/.test(ret ?? ''),ret)
  const head2 = await page.js(`[...document.querySelectorAll('table[aria-label="Bảng chính holdout"] thead th')].map(t=>t.innerText.trim())`)
  check('8.15','evidence table has only the three methods',JSON.stringify(head2) === JSON.stringify(['Chỉ số','Q-learning','Dijkstra','Greedy','Q so với Dijkstra','Q so với Greedy']),head2)
  check('8.15','strengths are listed',await page.js(`document.querySelectorAll('[data-testid=evidence-strengths] li').length>0`))
  check('8.15','limitations are listed',await page.js(`document.querySelectorAll('[data-testid=evidence-limitations] li').length>0`))
  await until(() => page.js(`(()=>{const i=[...document.images];return i.length>=9&&i.every(x=>x.complete)})()`),30000,'images').catch(() => {})
  const images = await page.js(`[...document.images].filter(x=>x.src.includes('/figures/')).map(x=>x.naturalWidth)`)
  check('8.15','9 figures load with real pixels',images.length === 9 && images.every(w => w > 0),images)
  await page.shot('uat08_15_evidence_desktop','8.15 /rl-final-results desktop')

  // 16 responsive
  for (const [name,w,h] of [['narrow',390,844],['desktop',1440,1000]]) {
    await page.send('Emulation.setDeviceMetricsOverride',{width:w,height:h,deviceScaleFactor:1,mobile:name === 'narrow'})
    await sleep(500)
    for (const [where,url] of [['evidence',`${UI}/rl-final-results`],['result',`${UI}${firstUrl}`],['form',`${UI}/grounded`]]) {
      const tn = Date.now()
      await page.go(url)
      await sleep(1500)
      timing.push({navigate:`${where}@${w}`,seconds:(Date.now()-tn)/1000,app_load_ms:await page.js(`Math.round(performance.getEntriesByType('navigation')[0]?.loadEventEnd ?? -1)`)})
      const m = await page.js(`(()=>{const r=document.documentElement;const p=document.querySelector('.page-scroll');const wide=[...document.querySelectorAll('.page-scroll *')].filter(e=>{const b=e.getBoundingClientRect();return b.width>0&&b.right>innerWidth+1&&!e.closest('.comparison-table-wrap')&&getComputedStyle(e).position!=='fixed'}).slice(0,3).map(e=>e.tagName+'.'+String(e.className).slice(0,30));return {page:r.scrollWidth,inner:innerWidth,scroll:p?p.scrollWidth:0,client:p?p.clientWidth:0,wide}})()`)
      check('8.16',`${where} at ${w}px: no sideways page scroll`,m.page <= m.inner+1 && m.scroll <= m.client+1,JSON.stringify(m))
      await page.shot(`uat08_16_${where}_${name}`,`8.16 ${where} ở ${w}px`)
    }
  }
  await page.send('Emulation.clearDeviceMetricsOverride')
  check('8.X','no uncaught JavaScript exception from app code in the whole session',page.exceptions.length === 0,page.exceptions.join(' || '))
  runtime.push({exceptions_outside_app_origin:page.foreign})
  check('8.X','no HTTP 5xx in the whole session',page.failed.length === 0,page.failed.join(' || '))
  ws.close()
}

let fatal = null
try { await main() } catch (e) { fatal = e; check('8.X','script finished without a blocking failure',false,e.stack) }
for (const c of [...children].reverse()) {
  if (process.platform === 'win32') await Promise.race([new Promise(r => spawn('taskkill',['/F','/T','/PID',String(c.pid)],{stdio:'ignore'}).on('exit',r)),sleep(15000)])
  else c.kill()
}
runtime.push({stopped:children.map(c => c.pid)})
const failed = checks.filter(c => !c.pass)
writeFileSync(join(OUT,`uat_browser_${label}.json`),JSON.stringify({label,taken:new Date().toISOString(),tool:'Edge headless via DevTools protocol (Node built-in WebSocket)',total:checks.length,passed:checks.length-failed.length,failed:failed.length,runtime,timing,screenshots:shots,checks},null,1))
console.log(`${label}: ${checks.length-failed.length}/${checks.length} passed, ${failed.length} failed`)
process.exit(0)
