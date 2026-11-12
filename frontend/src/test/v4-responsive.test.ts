// Regression guard for the two 390 px overflow fixes on /data/:id found in the frontend release UAT (2026-11-08).
// jsdom has no layout engine, so this locks the two rules in place; the real measurement is the browser overflow probe
// (outputs/review3/rl_goal_a_v4_final_fixes_v1/screenshots/frontend_release/uat_overflow_probe.json).
import {expect,it} from 'vitest'
import {readFileSync} from 'node:fs'
import {resolve} from 'node:path'

const css = readFileSync(resolve(process.cwd(),'src/index.css'),'utf-8')
const groundedV4Page = readFileSync(resolve(process.cwd(),'src/pages/GroundedV4Page.tsx'),'utf-8')

it('lets the eight V4 result tabs wrap instead of widening the page on a phone',() => {
  const rule = css.match(/\.result-tabs \{[^}]*\}/)?.[0] ?? ''
  expect(rule).toContain('display:flex')
  expect(rule).toContain('flex-wrap:wrap')
})

it('lets each surveyed-pair row in manual mode wrap its action below the text on a phone',() => {
  const rule = css.match(/\.pair-row\{[^}]*\}/)?.[0] ?? ''
  expect(rule).toContain('display:flex')
  expect(rule).toContain('flex-wrap:wrap')
  expect(css).toMatch(/\.pair-row>div\{[^}]*min-width:0/)
  expect(groundedV4Page).toMatch(/<strong className="block break-all">\{row\.entryName\}<\/strong>/)
})

// 2026-11-12: the result header names the ZIP file; the task id moved to the line under it. Both must break, not overflow.
it('lets the 32-character analysis id and the file name in the result header break instead of overflowing',() => {
  expect(groundedV4Page).toMatch(/<p className="[^"]*\bbreak-all\b[^"]*">Task \{job\.analysisId\}<\/p>/)
  expect(groundedV4Page).toMatch(/<h2 className="[^"]*\bbreak-all\b[^"]*" data-testid="analysis-file">/)
})
