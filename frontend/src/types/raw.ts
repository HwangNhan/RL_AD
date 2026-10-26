export interface RawCollection {
  collector_account?: string; collector_host?: string; sharphound_version?: string;
  collection_methods?: string | string[]; utc_started?: string; utc_completed?: string;
  completeness?: string; exit_code?: number; completed?: boolean;
  resolved_collection_methods?: string[]
}
export interface RawProvenance {
  source_type?: string; role?: string; manifest_verified?: boolean;
  collection?: RawCollection | null;
  availability?: {expected_or_observed_online?: string[]; observed_offline?: string[];
    non_windows?: string[]; errors?: {computer: string; task: string; status: string}[] | string[]} | null
}
export type RawGoalMode='OBJECT_CONTROL'|'PRIVILEGE_REACHED'|'REPLICATION_REACHED'|'MEMBERSHIP_REACHED'|'TGS_ACQUIRED'|'TICKET_OBTAINED'
export interface RawMetadata {
  data_maturity?: string; graph_source?: string;
  dataset_id?: string; scenario_id?: string; stage?: string; run_id?: string;
  status?: string; command?: string; seed?: number; timestamp?: string;
  goal_mode?: RawGoalMode | null; goal_spec?: Record<string,unknown>; entry_node?:string; target_node?:string; dataset_checksums?:Record<string,string>;
  action_catalog_version?: string; reward_configuration_version?: string;
  reward_profile?: string; episodes?: number; alpha?: number; gamma?: number;
  epsilon_start?: number; epsilon_min?: number; epsilon_decay?: number; max_steps?: number;
  warnings?: string[]; quality?: {quality_status?: string; comparison_validity?: string;
    limitations?: string[]; allowed_claims?: string[]; disallowed_claims?: string[]};
  provenance?: RawProvenance
}
export interface RawGraphNode {id: string; name?: string; type?: string; high_value?: boolean; high_value_reason?: string | null}
export interface RawGraphEdge {id: string; source: string; target: string; relation?: string; capability?: string}
export interface RawGraph {nodes: RawGraphNode[]; edges: RawGraphEdge[]}
export interface RawPathAction {
  evidence?: Record<string,unknown>;
  id?: string; action_id?: string; source: string; target: string;
  source_name?: string; target_name?: string; type?: string; action_type?: string; capability?: string; reward?: number
}
export interface RawLearnedPath {
  entry_node: string; target_node: string; entry_name?: string; target_name?: string;
  success: boolean; path_length?: number | null; total_reward?: number;
  goal_mode?: RawGoalMode; bfs_length?: number | null;
  termination_reason?: string; actions: RawPathAction[]
}
export interface RawBfs {
  reachable: boolean; entry_node: string; target_node: string; entry_name?: string;
  target_name?: string; path_length?: number | null; actions: RawPathAction[];
  goal_mode?: RawGoalMode
}
export interface RawRun {
  actions?: RawPathAction[];
  analysis?: unknown;
  risk_analysis?: unknown;
  schema_version?: number; id: string; label?: string; fixture?: boolean; artifact_dir?: string;
  metadata?: RawMetadata; provenance?: RawProvenance; eligible_for_a3?: boolean;
  validation?: {passed?: boolean; schema_version?: number};
  graph_summary?: {nodes?: number | null; edges?: number | null; actions?: number | null};
  graph?: RawGraph; path?: RawLearnedPath; paths?: RawLearnedPath[]; bfs?: RawBfs;
  history?: {episode: number; episode_return: number; episode_length: number; success: boolean; epsilon: number}[]
}
export interface RawExport {schema_version: 2; runs: RawRun[]; missing?: string[]; exported_at?: string; source?: string}
