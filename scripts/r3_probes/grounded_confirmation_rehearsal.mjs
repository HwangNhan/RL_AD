// grounded_release_confirmation_v1 section 7: end-to-end rehearsal through run_app.py and a real headless Edge, on one ADSynth ZIP.
// All data lives in a scratch data root that is deleted at the end. One task only: nothing here is a research result, so the
// report keeps cache status, equality and hashes rather than presenting a method comparison.
//
//   node scripts/r3_probes/grounded_confirmation_rehearsal.mjs <scratch_dir>
import {spawn,spawnSync} from 'node:child_process'
import {createHash} from 'node:crypto'
import {existsSync,mkdirSync,openSync,readFileSync,readdirSync,rmSync,statSync,writeFileSync} from 'node:fs'
import {join,resolve} from 'node:path'

const scratch = resolve(process.argv[2])
const ROOT = resolve(import.meta.dirname,'../..')
const OUT = join(ROOT,'outputs/review3/grounded_release_confirmation_v1')
const SHOTS = join(OUT,'screenshots')
const ZIP = join(ROOT,'outputs/v2_2/graphs/seed2026102602/v22_dev_2026102602/converted/v22_dev_2026102602.zip')   // ADSynth; never an A3 ZIP
const START = 'WS-00000', GOAL = 'ENTERPRISE ADMINS', MODE = 'OBJECT_CONTROL'
const EDGE = 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'
const UI = 'http://127.0.0.1:5173', API = 'http://127.0.0.1:8000', CDP = 9335
const dataRoot = join(scratch,'data_root'), downloads = join(scratch,'downloads'), edgeProfile = join(scratch,'edge_profile')
for (const d of [dataRoot,downloads,edgeProfile]) { rmSync(d,{recursive:true,force:true}); mkdirSync(d,{recursive:true}) }
mkdirSync(SHOTS,{recursive:true})

const checks = [], facts = {}
const sleep = ms => new Promise(r => setTimeout(r,ms))
function check(step,name,ok,detail) {
  checks.push({step,name,pass:!!ok,detail:ok?undefined:String(detail ?? '')})
  console.log(`${ok?'PASS':'FAIL'} ${step} ${name}${ok?'':'  -> '+String(detail ?? '').slice(0,280)}`)
}
async function until(fn,ms,what) {
  const end = Date.now()+ms
  for (;;) {
    try { const v = await fn(); if (v) return v } catch { /* not ready */ }
    if (Date.now() > end) throw new Error(`timeout: ${what}`)
    await sleep(100)
  }
}
const sha = value => createHash('sha256').update(JSON.stringify(value)).digest('hex')
function stopTree(pid) { spawnSync('taskkill',['/F','/T','/PID',String(pid)],{stdio:'ignore',timeout:15000}) }
function related() {
  const script = "Get-CimInstance Win32_Process | Where-Object { $_.Name -in 'python.exe','node.exe','msedge.exe' -and $_.CommandLine -match 'run_app|rladpath|vite\\.js|grounded_analysis|edge_profile' } | ForEach-Object { '{0} {1}' -f $_.ProcessId,$_.Name }"
  return spawnSync('powershell',['-NoProfile','-Command',script],{encoding:'utf8',timeout:60000}).stdout.trim().split(/\r?\n/).filter(Boolean)
}
async function portFree(url) { try { await fetch(url,{signal:AbortSignal.timeout(1500)}); return false } catch { return true } }

let app = null, edge = null
function startApp(tag) {
  const log = openSync(join(scratch,`run_app_${tag}.log`),'w')
  app = spawn(process.env.PYTHON ?? 'python',['run_app.py','--port','5173','--api-port','8000'],{cwd:ROOT,env:{...process.env,RLADPATH_DATA_ROOT:dataRoot,PYTHONIOENCODING:'utf-8',PYTHONDONTWRITEBYTECODE:'1'},stdio:['ignore',log,log]})
  return until(async () => (await fetch(`${API}/api/health`)).ok && (await fetch(`${UI}/grounded`)).ok,120000,'run_app ready')
}
function stopApp() { if (app) { stopTree(app.pid); app = null } }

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
  text(sel) { return this.js(`document.querySelector(${JSON.stringify(sel)})?.innerText ?? ''`) }
  async clickText(selector,text) {
    const box = await this.js(`(()=>{const e=[...document.querySelectorAll(${JSON.stringify(selector)})].find(x=>x.innerText.includes(${JSON.stringify(text)}));if(!e)return null;e.scrollIntoView({block:'center'});const r=e.getBoundingClientRect();return {x:r.x+r.width/2,y:r.y+r.height/2,disabled:e.disabled}})()`)
    if (!box) throw new Error(`no ${selector} with text ${text}`)
    if (box.disabled) throw new Error(`disabled: ${text}`)
    for (const type of ['mousePressed','mouseReleased']) await this.send('Input.dispatchMouseEvent',{type,x:box.x,y:box.y,button:'left',clickCount:1})
  }
  async type(sel,value) {
    await this.js(`document.querySelector(${JSON.stringify(sel)}).focus();document.querySelector(${JSON.stringify(sel)}).select()`)
    await this.send('Input.insertText',{text:value})
  }
  async choose(aria,matcher) {
    return this.js(`(()=>{const s=document.querySelector('select[aria-label=${JSON.stringify(aria)}]');const o=[...s.options].find(o=>o.text.toUpperCase().includes(${JSON.stringify(matcher.toUpperCase())}));if(!o)return false;const set=Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype,'value').set;set.call(s,o.value);s.dispatchEvent(new Event('change',{bubbles:true}));return true})()`)
  }
  async upload(path) {
    const {root} = await this.send('DOM.getDocument')
    const {nodeId} = await this.send('DOM.querySelector',{nodeId:root.nodeId,selector:'input[type=file]'})
    await this.send('DOM.setFileInputFiles',{nodeId,files:[path]})
  }
  async shot(name) {
    const {data} = await this.send('Page.captureScreenshot',{format:'png'})
    writeFileSync(join(SHOTS,`${name}.png`),Buffer.from(data,'base64'))
  }
}
async function chooseTask(page) {
  await until(() => page.has('input[placeholder="tên hoặc SID"]'),30000,'start/goal form')
  await page.type('input[placeholder="tên hoặc SID"]',START)
  await until(() => page.choose('Start',START),20000,'start option')
  await page.type('input[placeholder="tên hoặc SID"]',GOAL)
  await until(() => page.choose('Goal',GOAL),20000,'goal option')
  await page.choose('Goal mode',MODE)
  await sleep(1500)
}
const QUALITY = ['expected_return','p_goal','p_detected','expected_actions','identity_error']
const CHOKE = ['delta_V','delta_P_goal','delta_P_detected','alternative_edge_coverage','goal_unreachable_after']
function stable(result) {   // what must repeat exactly on a cache hit; latency, RAM and timestamps legitimately differ
  const m = {}
  for (const [k,v] of Object.entries(result.methods)) m[k] = {...Object.fromEntries(QUALITY.map(q => [q,v[q]])),route:v.route}
  const c = {status:result.choke_points.status}
  for (const [k,v] of Object.entries(result.choke_points.methods)) c[k] = {top3:v.top3.map(e => e.actionId),...Object.fromEntries(CHOKE.map(q => [q,v[q]]))}
  return {methods:m,choke:c,manifest:result.metadata.manifest.sha256,config:result.metadata.config.sha256,seed:result.metadata.seed,horizon:result.metadata.task.horizon}
}
const apiResult = async id => (await (await fetch(`${API}/api/analysis/grounded-v2/${id}`)).json())
const overflow = page => page.js(`(()=>{const r=document.documentElement;const p=document.querySelector('.page-scroll');return {page:r.scrollWidth,inner:innerWidth,scroll:p?p.scrollWidth:0,client:p?p.clientWidth:0}})()`)

async function main() {
  check('pre','the ZIP is the ADSynth one and exists, not an A3 path',existsSync(ZIP) && !/[\\/]A3[\\/]|BloodHound/.test(ZIP),ZIP)
  const t0 = Date.now()
  await startApp('first')
  facts.startup_seconds = (Date.now()-t0)/1000
  check('7.1','run_app.py starts backend and frontend',true)
  edge = spawn(EDGE,['--headless=new',`--remote-debugging-port=${CDP}`,`--user-data-dir=${edgeProfile}`,'--no-first-run','--disable-gpu','--window-size=1440,1000','about:blank'],{stdio:'ignore'})
  const targets = await until(async () => { const t = await (await fetch(`http://127.0.0.1:${CDP}/json`)).json(); return t.find(x => x.type === 'page') ? t : null },30000,'edge')
  const ws = new WebSocket(targets.find(x => x.type === 'page').webSocketDebuggerUrl)
  await new Promise((ok,no) => { ws.addEventListener('open',ok); ws.addEventListener('error',no) })
  const page = new Page(ws)
  for (const domain of ['Page','Runtime','DOM','Network']) await page.send(`${domain}.enable`)
  await page.send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:downloads,eventsEnabled:false}).catch(() => {})
  await page.send('Emulation.setDeviceMetricsOverride',{width:1440,height:900,deviceScaleFactor:1,mobile:false})

  // 2 open
  await page.go(`${UI}/`)
  await until(() => page.has('input[type=file]'),30000,'grounded page')
  check('7.2','/ opens /grounded',(await page.js('location.pathname')) === '/grounded',await page.js('location.pathname'))

  // 3-4 upload, parser, graph summary
  const t1 = Date.now()
  await page.upload(ZIP)
  await until(() => page.has('[data-testid=grounded-dataset]'),120000,'dataset row')
  facts.upload_seconds = (Date.now()-t1)/1000
  const row = await page.text('[data-testid=grounded-dataset]')
  check('7.3','the upload is accepted and no error is shown',/UP_/.test(row) && !(await page.has('[role=alert]')),row)
  const datasetId = row.match(/UP_[\w-]+/)?.[0]
  const endpoints = await (await fetch(`${API}/api/analysis/grounded-v2/datasets/${datasetId}/endpoints?limit=5`)).json()
  facts.graph_nodes = endpoints.total
  check('7.4','the parser produced a graph with nodes',endpoints.total > 0,JSON.stringify(endpoints).slice(0,200))
  await page.shot('rehearsal_uploaded')

  // 5-6 first run: miss
  await chooseTask(page)
  check('7.5','start and goal are selected',(await page.js(`(()=>{const v=a=>{const s=document.querySelector('select[aria-label='+JSON.stringify(a)+']');return s.options[s.selectedIndex]?.text};return v('Start')+' '+v('Goal')})()`)).toUpperCase().includes(GOAL),'selection lost')
  const t2 = Date.now()
  await page.clickText('button','Chạy phân tích')
  const phases = new Set()
  for (const end = Date.now()+900000; Date.now() < end;) {
    if (await page.has('[data-testid=grounded-progress]')) phases.add((await page.text('[data-testid=grounded-progress] p')).trim())
    if (await page.has('[data-testid=grounded-result]') || await page.has('[role=alert]')) break
    await sleep(40)
  }
  facts.first_run_seconds = (Date.now()-t2)/1000
  facts.progress_phases = [...phases]
  check('7.6','progress is visible',phases.size >= 1)
  check('7.6','the analysis completes',await page.has('[data-testid=grounded-result]'),await page.text('[role=alert]'))
  const firstId = (await page.js('location.pathname')).split('/').pop()
  const first = await apiResult(firstId)
  check('7.6','API status is completed',first.status === 'completed',first.status)
  check('7.6','first run is a cache miss',first.result.methods.q_learning.cache.status === 'miss',first.result.methods.q_learning.cache.status)
  check('7.6','the UI says cache miss',(await page.text('[data-testid=q-cache]')).includes('cache miss'),await page.text('[data-testid=q-cache]'))
  check('7.6','the frozen config is used: 50,000 episodes',first.result.methods.q_learning.episodes === 50000)
  check('7.6','the result is labelled as not thesis evidence',first.result.metadata.thesisEvidence === false && first.result.metadata.holdoutIncluded === false)
  await page.shot('rehearsal_first_run_desktop')

  // 8-9 methods, choke
  check('7.8','exactly the three methods in the API',JSON.stringify(Object.keys(first.result.methods)) === JSON.stringify(['q_learning','dijkstra','greedy']),Object.keys(first.result.methods))
  const cards = await page.js(`[...document.querySelectorAll('[data-testid^=method-card-]')].map(c=>c.dataset.testid)`)
  check('7.8','exactly three method cards in the UI',cards.length === 3,cards)
  const choke = await page.js(`['q_learning','dijkstra','greedy'].map(k=>document.querySelectorAll('[data-testid=choke-'+k+'] ol li').length)`)
  check('7.9','choke top-3 for each method',JSON.stringify(choke) === '[3,3,3]',choke)
  check('7.9','choke status is complete',first.result.choke_points.status === 'complete',first.result.choke_points.status)
  check('7.9','choke note says graph copy',(await page.text('[data-testid=grounded-result]')).includes('bản sao graph'))

  // 7 second run: hit, same result
  await page.clickText('a','Phân tích task khác')
  await until(() => page.has('input[type=file]'),15000,'form')
  await page.upload(ZIP)
  await until(() => page.has('[data-testid=grounded-dataset]'),60000,'dataset row')
  check('7.7','uploading the same ZIP again is not an error',!(await page.has('[role=alert]')),await page.text('[role=alert]'))
  await chooseTask(page)
  const t3 = Date.now()
  await page.clickText('button','Chạy phân tích')
  await until(async () => (await page.has('[data-testid=grounded-result]')) && !(await page.js('location.pathname')).endsWith(firstId),300000,'second result')
  facts.second_run_seconds = (Date.now()-t3)/1000
  const secondId = (await page.js('location.pathname')).split('/').pop()
  const second = await apiResult(secondId)
  check('7.7','second run is a cache hit',second.result.methods.q_learning.cache.status === 'hit',second.result.methods.q_learning.cache.status)
  check('7.7','the UI says cache hit and no retraining',(await page.text('[data-testid=q-cache]')).includes('không train lại'),await page.text('[data-testid=q-cache]'))
  const a = stable(first.result), b = stable(second.result)
  check('7.7','quality, routes, choke, manifest, config and seed are identical',sha(a) === sha(b),JSON.stringify(a).slice(0,300))
  facts.stable_result_sha256 = sha(a)
  facts.cache_key_same = first.result.methods.q_learning.cache.key === second.result.methods.q_learning.cache.key
  check('7.7','same cache key',facts.cache_key_same)

  // 10 history
  const history = (await (await fetch(`${API}/api/analysis/grounded-v2/history`)).json()).analyses
  check('7.10','history lists both runs',[firstId,secondId].every(id => history.some(r => r.analysisId === id)),history.length)
  check('7.10','history records miss and hit',new Set(history.map(r => r.cache)).has('miss') && new Set(history.map(r => r.cache)).has('hit'))
  await until(() => page.js(`document.querySelectorAll('[data-testid=grounded-history] tbody tr').length>=2`),15000,'history table').then(() => check('7.10','history table shows both runs',true),e => check('7.10','history table shows both runs',false,e.message))

  // 11 export: real clicks, real files
  await page.go(`${UI}/grounded/${firstId}`)
  await until(() => page.has('[data-testid=grounded-result]'),30000,'result')
  for (const f of ['JSON','CSV','MD']) {
    const before = readdirSync(downloads).length
    await page.clickText('a',`Xuất ${f}`)
    await until(() => readdirSync(downloads).filter(x => !x.endsWith('.crdownload') && !x.endsWith('.tmp')).length > before,20000,`download ${f}`).then(() => check('7.11',`Export ${f} downloads a file`,true),e => check('7.11',`Export ${f} downloads a file`,false,e.message))
  }
  const files = readdirSync(downloads)
  facts.exports = files.map(x => ({extension:x.split('.').pop(),bytes:statSync(join(downloads,x)).size}))
  const jsonFile = files.find(x => x.endsWith('.json')), mdFile = files.find(x => x.endsWith('.md')), csvFile = files.find(x => x.endsWith('.csv'))
  check('7.11','JSON export equals the API result',jsonFile && JSON.stringify(JSON.parse(readFileSync(join(downloads,jsonFile),'utf8'))) === JSON.stringify(first.result))
  check('7.11','CSV has the three method columns',csvFile && readFileSync(join(downloads,csvFile),'utf8').startsWith('metric,direction,q_learning,dijkstra,greedy'))
  check('7.11','Markdown says it is not thesis evidence',mdFile && readFileSync(join(downloads,mdFile),'utf8').includes('không phải bằng chứng luận văn'))

  // 12-13 restart, reopen from history
  const expectedAfter = sha(first.result)
  stopApp()
  await until(async () => (await portFree(`${API}/api/health`)) && (await portFree(UI)),30000,'ports released')
  check('7.12','stopping run_app releases both ports',true)
  await startApp('after_restart')
  check('7.12','run_app starts again on the same data root',true)
  await page.go(`${UI}/grounded`)
  await until(() => page.has('[data-testid=grounded-history] tbody tr button'),60000,'history after restart')
  const rowsAfter = await page.js(`document.querySelectorAll('[data-testid=grounded-history] tbody tr').length`)
  check('7.13','history survives the restart',rowsAfter >= 2,rowsAfter)
  await page.js(`[...document.querySelectorAll('[data-testid=grounded-history] tbody tr')].find(r=>r.querySelector('button')).querySelector('button').click()`)
  await until(() => page.has('[data-testid=grounded-result]'),30000,'result reopened')
  check('7.13','a result opens from history after the restart',true)
  const after = await apiResult(firstId)
  check('7.13','the stored result is byte-for-byte the same JSON after the restart',after.status === 'completed' && sha(after.result) === expectedAfter,after.status)
  const third = await (await fetch(`${API}/api/analysis/grounded-v2/${firstId}/export?format=csv`)).text()
  check('7.13','export still works after the restart',third.startsWith('metric,direction'))
  await page.shot('rehearsal_reopened_after_restart')

  // 14 final evidence
  await page.clickText('a','Kết quả RL cuối')
  await until(() => page.has('[data-testid=evidence-strengths]'),30000,'evidence page')
  const body = await page.text('.page-scroll')
  for (const v of ['Return 50,56','Return 37,79','Return 42,81']) check('7.14',`locked value shown: ${v}`,body.includes(v))
  check('7.14','no A3 wording',!/\bA3\b/i.test(body))
  const evidence = await fetch(`${API}/api/research/rl-final-results`)
  check('7.14','the evidence endpoint answers 200 from the SHA-checked files',evidence.status === 200,evidence.status)
  const ret = await page.js(`[...document.querySelectorAll('table[aria-label="Bảng chính holdout"] tbody tr')].find(r=>r.innerText.startsWith('Expected return'))?.innerText`)
  check('7.14','return vs Greedy still reads not confirmed',/Chưa xác nhận/.test(ret ?? ''),ret)

  // 15 desktop and 390 px
  for (const [name,w,h] of [['desktop',1440,900],['narrow',390,844]]) {
    await page.send('Emulation.setDeviceMetricsOverride',{width:w,height:h,deviceScaleFactor:1,mobile:false})
    for (const [where,url,sel] of [['form',`${UI}/grounded`,'input[type=file]'],['result',`${UI}/grounded/${firstId}`,'[data-testid=grounded-result]'],['evidence',`${UI}/rl-final-results`,'[data-testid=evidence-strengths]']]) {
      await page.go(url)
      await until(() => page.has(sel),30000,`${where} at ${w}`)
      await sleep(500)
      const m = await overflow(page)
      check('7.15',`${where} at ${w}px: no sideways scroll`,m.page <= m.inner+1 && m.scroll <= m.client+1,JSON.stringify(m))
      await page.shot(`rehearsal_${where}_${name}`)
    }
  }
  check('7.X','no uncaught exception from app code',page.exceptions.length === 0,page.exceptions.join(' || '))
  check('7.X','no HTTP 5xx',page.failed.length === 0,page.failed.join(' || '))
  ws.close()
}

let fatal = null
try { await main() } catch (error) { fatal = String(error?.stack ?? error); check('7.X','the rehearsal finished',false,fatal) }

// 16 stop everything
stopApp()
if (edge) stopTree(edge.pid)
await sleep(3000)
const left = related()
check('7.16','no related process is left',left.length === 0,left.join(' | '))
check('7.16','API port is free',await portFree(`${API}/api/health`))
check('7.16','UI port is free',await portFree(UI))
const q = join(dataRoot,'outputs/grounded_v2/q_cache')
facts.scratch_q_cache_existed = existsSync(q)
rmSync(scratch,{recursive:true,force:true})
check('7.16','the scratch dataset, cache and downloads are deleted',!existsSync(dataRoot) && !existsSync(downloads))
const passed = checks.filter(c => c.pass).length
writeFileSync(join(OUT,'adsynth_rehearsal.json'),JSON.stringify({taken:new Date().toISOString(),zip:'outputs/v2_2/graphs/seed2026102602/v22_dev_2026102602/converted/v22_dev_2026102602.zip',task:{start:START,goal:GOAL,goalMode:MODE},scope:'one task; not a research result',passed,total:checks.length,facts,checks},null,1))
console.log(`${passed}/${checks.length} rehearsal checks passed`)
process.exit(passed === checks.length && !fatal ? 0 : 1)
