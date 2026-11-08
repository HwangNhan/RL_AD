import {expect,it} from 'vitest'
import {render,screen} from '@testing-library/react'
import {MemoryRouter} from 'react-router-dom'
import ResearchV4PendingPage from '@/pages/ResearchV4PendingPage'

it('shows pending research instead of presenting historical numbers as v4',()=>{
  render(<MemoryRouter><ResearchV4PendingPage/></MemoryRouter>)
  expect(screen.getByText('FINAL_RESULTS_PENDING')).toBeInTheDocument()
  expect(screen.getByText(/chưa có kết quả tổng hợp/i)).toBeInTheDocument()
})
