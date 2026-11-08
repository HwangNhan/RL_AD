"""Topology-only research action masks shared by all methods in a task."""
from dataclasses import asdict,dataclass
import hashlib
import json
import re

ACL_PROFILE='ACL_PROFILE'
KERBEROS_PROFILE='KERBEROS_PROFILE'
GPO_PROFILE='GPO_PROFILE'
MIXED_PROFILE='MIXED_PROFILE'
FULL_PROFILE='FULL_PROFILE'
PROFILE_VERSION='goal-a-v4-task-profiles-v1'
PROFILES=frozenset({ACL_PROFILE,KERBEROS_PROFILE,GPO_PROFILE,MIXED_PROFILE,FULL_PROFILE})
_GPO=frozenset({'CONTROL_GPO','MODIFY_GPO','GPO_APPLY_HOST'})
_KERBEROS_ALLOWED=frozenset({'KERBEROAST','ADD_MEMBER','GRANT_RIGHT','TAKE_OWNERSHIP'})
_GPO_ALLOWED=_GPO|frozenset({'SESSION_CREDENTIAL_ACCESS','ADD_MEMBER','GRANT_RIGHT','TAKE_OWNERSHIP'})


@dataclass(frozen=True)
class TaskIdentity:
    dataset_sha256:str
    model_version:str
    profile_version:str
    profile:str
    entry:str
    target:str
    horizon:int
    manifest_seed:int

    def __post_init__(self):
        if not re.fullmatch(r'[0-9a-f]{64}',self.dataset_sha256):raise ValueError('invalid dataset SHA')
        if self.profile not in PROFILES:raise ValueError('unknown task profile')
        if self.horizon!=8:raise ValueError('research horizon must be 8')
        if not self.model_version or not self.profile_version or not self.entry or not self.target:raise ValueError('missing task identity')


def profile_digest(identity):
    body=json.dumps(asdict(identity),sort_keys=True,separators=(',',':')).encode('utf8')
    return hashlib.sha256(body).hexdigest()


def action_allowed(profile,action,*,entry,target):
    if profile not in PROFILES:raise ValueError('unknown task profile')
    kind=action.get('type')
    if kind in (None,'STOP','VOLUNTARY_STOP'):return False
    restricted=profile in (ACL_PROFILE,KERBEROS_PROFILE,GPO_PROFILE)
    if restricted and kind=='ADD_MEMBER' and action.get('target')==target and action.get('member')==entry:return False
    if profile==ACL_PROFILE:return kind!='KERBEROAST' and kind not in _GPO
    if profile==KERBEROS_PROFILE:return kind in _KERBEROS_ALLOWED
    if profile==GPO_PROFILE:return kind in _GPO_ALLOWED
    return True


def validate_witness(profile,actions,*,entry,target):
    """Check profile-specific witness structure, not reachability or replay."""
    if not actions or not all(action_allowed(profile,a,entry=entry,target=target) for a in actions):return False
    kinds=[a['type'] for a in actions]
    if profile==ACL_PROFILE:
        return any(a.get('capability') in ('GenericAll','GenericWrite','AddMember','AddSelf','WriteDacl','WriteOwner','Owns') for a in actions)
    if profile==KERBEROS_PROFILE:
        return kinds[0]=='KERBEROAST' and any(k in ('GRANT_RIGHT','ADD_MEMBER') for k in kinds[1:])
    if profile==GPO_PROFILE:
        required=('CONTROL_GPO','MODIFY_GPO','GPO_APPLY_HOST');pos=0
        for kind in kinds:
            if pos<len(required) and kind==required[pos]:pos+=1
        return pos==len(required) and any(k in ('SESSION_CREDENTIAL_ACCESS','ADD_MEMBER') for k in kinds[kinds.index('GPO_APPLY_HOST')+1:])
    return True


def action_allowlist(profile,actions,*,entry,target):
    from rladpath.env.goal_a_v3.adapter import require_real_action_id
    for action_id in actions:require_real_action_id(action_id)
    return tuple(sorted(action_id for action_id,action in actions.items()
                        if action_allowed(profile,action,entry=entry,target=target)))


class ProfiledBase:
    """Delegate the original model while filtering real actions deterministically."""
    def __init__(self,base,profile):
        if profile not in PROFILES:raise ValueError('unknown task profile')
        self.base=base;self.profile=profile

    def __getattr__(self,name):return getattr(self.base,name)

    def get_available_actions(self,state):
        return [a for a in self.base.get_available_actions(state)
                if action_allowed(self.profile,self.base.actions_dict[a],entry=self.base.entry_node,target=self.base.target_node)]


def apply_profile(base,profile):
    return ProfiledBase(base,profile)
