import { Routes, Route, Navigate } from 'react-router-dom'
import {lazy,Suspense} from 'react'
import Layout from '@/components/layout/Layout'
import OverviewPage from '@/pages/OverviewPage'
import DataPage from '@/pages/DataPage'
import AnalysisWorkspacePage from '@/pages/AnalysisWorkspacePage'
import UnifiedAnalysisProgressPage from '@/pages/UnifiedAnalysisProgressPage'
import LegacyAnalysisWorkspacePage from '@/pages/LegacyAnalysisWorkspacePage'
import ResultsPage from '@/pages/ResultsPage'
import UnifiedResultPage,{UnifiedResultLandingPage} from '@/pages/UnifiedResultPage'
import V4ResultsLandingPage from '@/pages/V4ResultsLandingPage'
import EvidencePage from '@/pages/EvidencePage'
import V4ReportsPage from '@/pages/V4ReportsPage'
import AnalysisHistoryPage from '@/pages/AnalysisHistoryPage'
import GoalAV4HistoryPage from '@/pages/GoalAV4HistoryPage'
import LegacyAnalysisHistoryPage from '@/pages/LegacyAnalysisHistoryPage'
import DataSourcesPage from '@/pages/DataSourcesPage'
import PathAnalysisPage from '@/pages/PathAnalysisPage'
import SystemInfoPage from '@/pages/SystemInfoPage'
import ResearchPage from '@/pages/ResearchPage'
import VerifiedResearchPage from '@/pages/VerifiedResearchPage'
import Review2Page from '@/pages/Review2Page'
import RlDevelopmentPage from '@/pages/RlDevelopmentPage'
import GroundedAnalysisPage from '@/pages/GroundedAnalysisPage'
import GroundedV4Page from '@/pages/GroundedV4Page'
import RlFinalResultsPage from '@/pages/RlFinalResultsPage'
import ResearchV4ResultsPage from '@/pages/ResearchV4ResultsPage'
import PresentationV4Page from '@/pages/PresentationV4Page'
import RlTrainingEvidencePage from '@/pages/RlTrainingEvidencePage'
import ModelDevelopmentHistoryPage from '@/pages/ModelDevelopmentHistoryPage'
import LiveProvider from '@/state/LiveProvider'
import AnalysisProvider from '@/state/AnalysisProvider'
import DisplayModeProvider from '@/state/DisplayModeProvider'
const AttackGraphPage=lazy(()=>import('@/pages/AttackGraphPage'))

function App() {
  return (
    <LiveProvider><AnalysisProvider><DisplayModeProvider><Routes>
      <Route path="/" element={<Layout />}>
        <Route index element={<Navigate to="/data" replace />} />
        <Route path="overview" element={<OverviewPage />} />
        <Route path="data" element={<GroundedV4Page />} />
        <Route path="data/:analysisId" element={<GroundedV4Page />} />
        <Route path="archive/data" element={<DataPage />} />
        <Route path="analysis" element={<AnalysisWorkspacePage />} />
        <Route path="analysis/:runId" element={<UnifiedAnalysisProgressPage />} />
        <Route path="analysis-legacy" element={<LegacyAnalysisWorkspacePage />} />
        <Route path="results" element={<V4ResultsLandingPage />} />
        <Route path="results-v22" element={<UnifiedResultLandingPage />} />
        <Route path="results/:runId" element={<UnifiedResultPage />} />
        <Route path="results-legacy" element={<ResultsPage />} />
        <Route path="review2" element={<Review2Page />} />
        <Route path="rl-development" element={<RlDevelopmentPage />} />
        <Route path="grounded" element={<Navigate to="/data" replace />} />
        <Route path="grounded/:analysisId" element={<GroundedV4Page />} />
        <Route path="archive/grounded" element={<GroundedAnalysisPage />} />
        <Route path="archive/grounded/:analysisId" element={<GroundedAnalysisPage />} />
        <Route path="rl-final-results" element={<ResearchV4ResultsPage />} />
        <Route path="rl-final-results/presentation" element={<PresentationV4Page />} />
        <Route path="archive/rl-final-results" element={<RlFinalResultsPage />} />
        <Route path="rl-training-evidence" element={<ModelDevelopmentHistoryPage />} />
        <Route path="archive/rl-training-evidence" element={<RlTrainingEvidencePage />} />
        <Route path="history" element={<GoalAV4HistoryPage />} />
        <Route path="archive/history" element={<AnalysisHistoryPage />} />
        <Route path="history-legacy" element={<LegacyAnalysisHistoryPage />} />
        <Route path="evidence" element={<V4ReportsPage />} />
        <Route path="archive/evidence" element={<EvidencePage />} />
        <Route path="data-sources" element={<DataSourcesPage />} />
        <Route path="attack-graph" element={<Suspense fallback={<p role="status" className="p-8">Loading Graph Module…</p>}><AttackGraphPage defaultTab="graph" /></Suspense>} />
        <Route path="graph" element={<Navigate to="/attack-graph" replace />} />
        <Route path="path-analysis" element={<PathAnalysisPage />} />
        
        {/* Các trang thực nghiệm đọc cùng báo cáo, trình bày theo từng mục. */}
        <Route path="rl-training" element={<ResearchPage focus="RL Training" />} />
        <Route path="choke-points" element={<ResearchPage focus="Choke-Point Candidates" />} />
        <Route path="remediation" element={<ResearchPage focus="Remediation Simulation" />} />
        <Route path="benchmark" element={<ResearchPage />} />
        <Route path="reports" element={<ResearchPage focus="Experimental Reports" />} />
        <Route path="verified-research" element={<VerifiedResearchPage />} />
        <Route path="architecture" element={<SystemInfoPage />} />
        <Route path="settings" element={<SystemInfoPage settings />} />
        
        <Route path="*" element={<div className="p-8">404 · Page Not Found</div>} />
      </Route>
    </Routes></DisplayModeProvider></AnalysisProvider></LiveProvider>
  )
}

export default App
