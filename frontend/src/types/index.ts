import type {RawProvenance} from './raw'
export type Algorithm = 'qlearning' | 'dijkstra'
export interface Dataset {
  dataMaturity?: string;
  id: string; name: string; type: string; maturity: string; provenance: string; provenanceDetails?: RawProvenance;
  validationStatus: string; integrityPassed?: boolean; runStatus?: string; nodeCount?: number | null;
  edgeCount?: number | null; actionCount?: number | null; knownLimitations: string[];
  warnings: string[]; allowedClaims: string[]; disallowedClaims: string[]; comparisonValidity?: string;
  isFixture: boolean; precomputedPathCount: number; trainingAvailable: boolean; artifactDir?: string;
  eligibleForA3?: boolean;
  trainingMetrics?: {seed?: number; configuredEpisodes?: number; recordedEpisodes: number;
    successRate: number; meanReward: number; lastReward: number}
}
export interface GraphNode {id: string; name: string; type: string; highValue?: boolean; highValueReason?: string}
export interface GraphEdge {id: string; source: string; target: string; relationship: string; capability?: string}
export interface GraphData {nodes: GraphNode[]; edges: GraphEdge[]; actions?: Array<Record<string, unknown>>}
export interface AttackAction {
  evidence?: Record<string,unknown>;
  actionId: string; sourceId: string; sourceName: string; targetId: string; targetName: string;
  actionType: string; capability?: string; reward?: number
}
export interface AttackPath {
  scenarioId?: string; modelVersion?: string; runId?: string;
  evidenceProfile?: string; evidenceRun?: string; seed?: number;
  id: string; algorithm: Algorithm; success: boolean; hopCount?: number | null; totalReward?: number;
  totalCost?: number; detectionRisk?: number; sourceId: string; targetId: string;
  sourceName: string; targetName: string; shortestPathHopCount?: number | null; goalMode?: string; actions: AttackAction[]
}
export interface PathQuery {datasetId: string; sourceId: string; targetId: string; algorithm: Algorithm}
export interface DataProvider {
  getDatasets(): Promise<Dataset[]>; getDatasetSummary(id: string): Promise<Dataset | null>;
  getGraph(id: string): Promise<GraphData | null>; getAvailableSources(id: string): Promise<GraphNode[]>;
  getAvailableTargets(id: string): Promise<GraphNode[]>;
  getPrecomputedPaths(query: PathQuery): Promise<AttackPath[]>; getQualityWarnings(id: string): Promise<string[]>
}
