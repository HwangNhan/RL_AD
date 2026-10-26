import {createContext,useContext} from 'react'
import type {ResearchReport} from '@/services/research-report'
export type RewardProfile='R1'|'RISK_UTILITY_V1'
export interface RunParameters {datasetId:string;scenarioId:string;sourceId:string;targetId:string;seed:number;episodes:number;maxSteps:number;algorithm:'analysis';rewardProfile?:RewardProfile;riskProfileId?:string;gamma?:number}
export interface Job {run_id:string;status:string;error?:unknown}
export interface Session {job?:Job;report?:ResearchReport;artifacts?:Record<string,unknown>;parameters?:RunParameters;error?:string;starting?:boolean}
interface State {profile:RewardProfile;setProfile:(v:RewardProfile)=>void;session:Session;sessions:Record<string,Session>;start:(p:RunParameters)=>Promise<void>;resume:()=>void;busy:boolean}
export const ResearchContext=createContext<State|null>(null)
export function useResearch(){const value=useContext(ResearchContext);if(!value)throw new Error('ResearchProvider missing');return value}
