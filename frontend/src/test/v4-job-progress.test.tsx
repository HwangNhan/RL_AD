// Demo job progress (t2_engineering_release_v1 / job_progress): while a job runs, a progress bar shows the current Q-learning
// episode out of the contract budget, the T2 phase, the elapsed time and an estimate of the time left; other stages show
// their step. Nothing is shown once the job has completed.
import {afterEach,expect,it} from 'vitest'
import {cleanup,render,screen} from '@testing-library/react'
import {V4JobProgress} from '@/components/grounded-v4/V4JobProgress'

afterEach(()=>cleanup())
const T2={policyLabel:'T2 Staged',phaseBoundary:50000,phase1Alpha:'0.5/sqrt(n)',phase2Alpha:'0.1/sqrt(n)',episodes:200000}

it('shows the training episode, percentage, T2 phase 1, elapsed time and an estimate of the time left',()=>{
  render(<V4JobProgress status="running" progress={{stage:'training',episodesDone:40000,episodesTotal:200000,trainingSeconds:30}} qTraining={T2}/>)
  const bar=screen.getByRole('progressbar',{name:'Q-learning training progress'})
  expect(bar).toHaveAttribute('max','200000')
  expect(bar).toHaveAttribute('value','40000')
  const box=screen.getByTestId('v4-job-progress')
  expect(box).toHaveTextContent('Episode 40,000 / 200,000')
  expect(box).toHaveTextContent('20%')
  expect(box).toHaveTextContent('Phase 1 · 0.5/sqrt(n)')
  expect(box).toHaveTextContent('30 s elapsed')
  expect(box).toHaveTextContent('about 2 min left (estimate)')
})

it('switches to phase 2 after the phase boundary',()=>{
  render(<V4JobProgress status="running" progress={{stage:'training',episodesDone:50001,episodesTotal:200000,trainingSeconds:40}} qTraining={T2}/>)
  expect(screen.getByTestId('v4-job-progress')).toHaveTextContent('Phase 2 · 0.1/sqrt(n)')
})

it('a single-phase policy shows no phase text',()=>{
  render(<V4JobProgress status="running" progress={{stage:'training',episodesDone:100,episodesTotal:50000,trainingSeconds:1}} qTraining={{policyLabel:'C5 legacy'}}/>)
  expect(screen.getByTestId('v4-job-progress')).not.toHaveTextContent('Phase')
})

it('other stages show their step and a bar without a fixed value',()=>{
  render(<V4JobProgress status="running" progress={{stage:'exact_dp'}}/>)
  const box=screen.getByTestId('v4-job-progress')
  expect(box).toHaveTextContent('Step 3 of 7 · Exact DP')
  expect(screen.getByRole('progressbar',{name:'Analysis progress'})).not.toHaveAttribute('value')
})

it('renders nothing once the job is no longer running',()=>{
  render(<V4JobProgress status="completed" progress={{stage:'complete'}}/>)
  expect(screen.queryByTestId('v4-job-progress')).not.toBeInTheDocument()
})
