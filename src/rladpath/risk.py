"""Versioned modeled risk scoring; delegates all legal actions/effects to R1's env.

Probabilities are valuation inputs, not observed outcomes or stochastic exploits.
Products assume stationary independent action outcomes; correlated risk is unsupported.
"""
from dataclasses import dataclass
from copy import deepcopy
import hashlib
import json
import math
from rladpath.env.attack_path_env import AttackPathEnv
from rladpath.planning import replay


TAXONOMY={
    'KERBEROAST':{'technique_id':'T1558.003','url':'https://attack.mitre.org/techniques/T1558/003/'},
    'ASREP_ROAST':{'technique_id':'T1558.004','url':'https://attack.mitre.org/techniques/T1558/004/'},
    'DIRECTORY_REPLICATION_ACCESS':{'technique_id':'T1003.006','url':'https://attack.mitre.org/techniques/T1003/006/'},
}


def number(value,name,low=0,high=None):
    if isinstance(value,bool) or not isinstance(value,(float,int)) or not math.isfinite(value) or value<low or (high is not None and value>high):
        raise ValueError(f'{name}: finite number in [{low}, {high}] required')
    return float(value)


class RiskProfile:
    def __init__(self,config,actions,dataset_id):
        if not isinstance(config,dict) or config.get('schema_version')!=1:raise ValueError('Risk profile schema_version must be 1')
        if config.get('status')=='placeholder_unreviewed':raise ValueError('Risk profile is unreviewed; supply sourced parameters before running')
        if config.get('status') not in ('synthetic_fixture','reviewed_assumptions','lab_calibrated'):raise ValueError('Unsupported risk profile status')
        if config.get('status')=='lab_calibrated':
            raise ValueError('Lab calibration is not implemented or verified; use reviewed_assumptions with explicit provenance, not a calibrated label')
        if dataset_id not in config.get('allowed_dataset_ids',[]):raise ValueError('Risk profile dataset scope mismatch')
        if config.get('status')=='synthetic_fixture' and not dataset_id.startswith('SYNTHETIC_'):
            raise ValueError('Synthetic risk parameters cannot be applied to a lab dataset scope')
        if config.get('assumption')!='independent_stationary_actions':raise ValueError('Unsupported risk dependence model')
        if not isinstance(config.get('parameter_source'),str) or not config['parameter_source'].strip():raise ValueError('Parameter source is required')
        if not isinstance(config.get('profile_id'),str) or not config['profile_id'].strip():raise ValueError('profile_id required')
        if config['status']!='synthetic_fixture':
            review=config.get('review') or {}
            if not all(isinstance(review.get(k),str) and review[k].strip() for k in ('reviewer','reviewed_at','evidence')):
                raise ValueError('Reviewed lab assumptions require reviewer, reviewed_at and evidence')
        weights=config.get('weights') or {}
        if set(weights)!={'effort','detection','goal_value','failure_penalty'}:raise ValueError('Four explicit objective weights required')
        self.weights={k:number(v,'weight '+k) for k,v in weights.items()}
        if self.weights['goal_value']<=0:raise ValueError('goal_value must be positive')
        by_type,by_action=config.get('by_type',{}),config.get('by_action',{})
        if not isinstance(by_type,dict) or not isinstance(by_action,dict):raise ValueError('Parameter overrides must be mappings')
        if set(by_action)-set(actions):raise ValueError('Risk profile contains unknown action IDs')
        known={'ASREP_ROAST','KERBEROAST','ADMIN_ACCESS','CONTROL_OBJECT','KEY_CREDENTIAL_ACCESS','DIRECTORY_REPLICATION_ACCESS'}
        if set(by_type)-known:raise ValueError('Risk profile contains unknown action types')
        self.parameters={}
        for aid,action in actions.items():
            default=by_type.get(action['type'],{});override=by_action.get(aid,{})
            if not isinstance(default,dict) or not isinstance(override,dict):raise ValueError('Each action parameter entry must be a mapping')
            row={**default,**override}
            if set(row)-{'success_probability','detection_probability','effort','parameter_source','notes'}:
                raise ValueError('Unknown risk parameter field; check spelling')
            success=number(row.get('success_probability'),aid+' success_probability',0,1)
            detection=number(row.get('detection_probability'),aid+' detection_probability',0,1)
            effort=number(row.get('effort'),aid+' effort')
            self.parameters[aid]={'success_probability':success,'detection_probability':detection,'effort':effort,
                                  'parameter_source':row.get('parameter_source',config['parameter_source'])}
        try:
            bound=self.weights['effort']*math.fsum(p['effort'] for p in self.parameters.values())+math.fsum(self.weights.values())
        except OverflowError:raise ValueError('Risk parameters overflow the finite valuation model') from None
        if not math.isfinite(bound) or bound>1e300:raise ValueError('Risk parameter magnitude exceeds finite valuation budget')
        self.config=deepcopy(config)
        self.fingerprint=hashlib.sha256(json.dumps(config,sort_keys=True,allow_nan=False).encode()).hexdigest()

    def totals(self,executed):
        rows=[self.parameters[aid] for aid in sorted(executed)]
        survival=math.prod(1-r['detection_probability'] for r in rows)
        success=math.prod(r['success_probability'] for r in rows)
        return {'effort':math.fsum(r['effort'] for r in rows),'survival_probability':survival,
                'cumulative_detection_probability':1-survival,'modeled_success_probability':success}

    def value(self,executed,goal):
        t=self.totals(executed);w=self.weights
        expected=w['goal_value']*t['survival_probability']*t['modeled_success_probability'] if goal else 0
        return expected-w['effort']*t['effort']-w['detection']*t['cumulative_detection_probability']

    def dijkstra_costs(self):
        # Additive reference objective, explicitly different from nonlinear path value.
        if any(p['success_probability']==0 or p['detection_probability']==1 for p in self.parameters.values()):
            raise ValueError('Boundary probabilities give infinite log cost; finite-cost Dijkstra is unavailable, not unreachable')
        return {'version':'risk-log-cost-v1','units':'modeled effort plus negative log success/survival',
                'by_action':{aid:self.weights['effort']*p['effort']-math.log(p['success_probability'])
                             -self.weights['detection']*math.log1p(-p['detection_probability'])
                             for aid,p in self.parameters.items()}}

    def matrix(self,actions):
        return [{'action_id':aid,**actions[aid],**params,
                 'taxonomy':TAXONOMY.get(actions[aid]['type'],{'technique_id':None,'status':'requires_context_review'}),
                 'parameter_status':self.config['status'],'measurements_from_mitre':False}
                for aid,params in sorted(self.parameters.items())]


@dataclass(frozen=True)
class RiskState:
    controlled:frozenset
    executed:frozenset

    def to_record(self):return {'controlled':sorted(self.controlled),'executed':sorted(self.executed)}

    @classmethod
    def from_record(cls,record):
        if not isinstance(record,dict) or set(record)!={'controlled','executed'}:raise ValueError('Invalid risk state record')
        for values in record.values():
            if not isinstance(values,list) or any(not isinstance(v,str) or not v for v in values) or len(set(values))!=len(values):raise ValueError('Invalid risk state IDs')
        return cls(frozenset(record['controlled']),frozenset(record['executed']))


class RiskEnv:
    """Augmented Markov state; shared production transition controls privileges.

    Reward = F(next)-F(current), with explicit terminal failure penalty. Gamma=1
    is required by the benchmark so the episode sum equals the declared objective.
    """
    def __init__(self,base,profile):
        if getattr(base, 'is_a3', False) or getattr(base, 'action_model_version', '') in ('a3-capabilities-v2', 'a3-domain-auth-v1'):
            raise ValueError("RiskEnv does not support A3 multi-dimensional state model; use A1 action model or R1 reward profile.")
        self.base=AttackPathEnv(base.G,base.actions_dict,base.entry_node,base.target_node,base.max_steps,base.goal_mode)
        self.profile=profile
        for name in ['G','actions_dict','action_ids','entry_node','target_node','max_steps','goal_mode']:setattr(self,name,getattr(base,name))
        self.DEAD_END_PENALTY=-profile.weights['failure_penalty']
        self.state=self.initial_state();self.step_count=0;self.history=[]

    def initial_state(self):return RiskState(frozenset({self.entry_node}),frozenset())
    def get_tabular_state(self):return self.state
    def is_goal(self,state=None):return self.base.is_goal((state or self.state).controlled)
    def get_available_actions(self,state=None):return self.base.get_available_actions((state or self.state).controlled)
    def reset(self):
        self.state=self.initial_state();self.step_count=0;self.history=[]
        goal=self.is_goal();return self.state,{'reached_target':goal,'dead_end':not goal and not self.get_available_actions()}

    def transition(self,state,action_id,step_count):
        controlled,_,term,trunc,info=self.base.transition(state.controlled,action_id,step_count)
        if not info['valid_action']:raise ValueError('Risk benchmark only accepts available actions')
        nxt=RiskState(controlled,state.executed|{action_id})
        reward=self.profile.value(nxt.executed,self.is_goal(nxt))-self.profile.value(state.executed,self.is_goal(state))
        if (term or trunc) and not info['reached_target']:reward+=self.DEAD_END_PENALTY
        return nxt,reward,term,trunc,{**info,'reward':reward,'reward_profile':'RISK_UTILITY_V1'}

    def step(self,action_id):
        result=self.transition(self.state,action_id,self.step_count)
        self.state=result[0];self.step_count=result[-1]['step_count'];self.history.append(dict(result[-1]));return result


def score_path(base,path,profile):
    legal=replay(base,path);env=RiskEnv(base,profile);state,info=env.reset()
    legal['r1_reference_return']=legal.pop('total_reward')
    legal.pop('discounted_return_gamma_0_9',None)
    total=env.DEAD_END_PENALTY if info['dead_end'] else 0
    for depth,aid in enumerate(path):state,reward,*_=env.transition(state,aid,depth);total+=reward
    totals=profile.totals(state.executed)
    expected=profile.weights['goal_value']*totals['survival_probability']*totals['modeled_success_probability'] if legal['success'] else 0
    return {**legal,**totals,'path':list(path),'total_reward':total,'discounted_return':total,'gamma':1,
            'path_value':total,'expected_goal_value':expected,'risk_parameter_status':profile.config['status'],
            'interpretation':'Modeled valuation conditional on legal transitions, not observed exploitation/detection'}


def model_context(base,profile,dataset_id,dataset_checksums):
    catalog_hash=hashlib.sha256(json.dumps(base.actions_dict,sort_keys=True).encode()).hexdigest()
    return {'dataset_id':dataset_id,'dataset_checksums':dataset_checksums,'action_catalog_sha256':catalog_hash,
            'risk_profile_sha256':profile.fingerprint,'source_id':base.entry_node,'target_id':base.target_node,
            'goal_mode':base.goal_mode,'max_steps':base.max_steps,'gamma':1,'reward_profile':'RISK_UTILITY_V1',
            'state_schema':'direct-control-and-executed-action-set-v1'}


def restore_q_table(bundle,base,profile,dataset_id,dataset_checksums):
    """Reject model reuse when inputs/objective/state contract change."""
    if not isinstance(bundle,dict) or bundle.get('risk_model_schema_version',bundle.get('schema_version'))!=1 or bundle.get('context')!=model_context(base,profile,dataset_id,dataset_checksums):
        raise ValueError('Risk model context differs; retrain or explicitly migrate')
    if not isinstance(bundle.get('entries'),list):raise ValueError('Risk model entries must be a list')
    table={}
    for row in bundle['entries']:
        if not isinstance(row,dict) or set(row)!={'state','action_id','q'}:raise ValueError('Invalid risk Q entry')
        state=RiskState.from_record(row['state']);aid=row['action_id']
        if not state.executed<=base.actions_dict.keys() or not state.controlled<=base.G.nodes.keys():raise ValueError('Unknown IDs in risk model state')
        targets=[base.actions_dict[a]['target'] for a in state.executed]
        if len(targets)!=len(set(targets)) or state.controlled!=frozenset({base.entry_node,*targets}):raise ValueError('Inconsistent risk model state')
        if len(state.executed)>=base.max_steps or base.is_goal(state.controlled) or aid not in base.get_available_actions(state.controlled):
            raise ValueError('Invalid Q entry action or completed state')
        # Validate that the executed set admits a legal production prefix.
        remaining=set(state.executed);controlled=frozenset({base.entry_node});depth=0
        while remaining:
            legal=sorted(remaining.intersection(base.get_available_actions(controlled)))
            if not legal:raise ValueError('Risk model state has no legal action history')
            chosen=legal[0];controlled,_,term,trunc,_=base.transition(controlled,chosen,depth)
            remaining.remove(chosen);depth+=1
            if term or trunc:raise ValueError('Risk model state continues after episode completion')
        key=(state,aid)
        if key in table:raise ValueError('Duplicate risk Q key')
        table[key]=number(row['q'],'Q value',-math.inf)
    return table
