"""Conservative, topology-only v4 action slice and full-model witness replay.

This topology-only backward dependency slice is shared by all methods. It does
not claim to preserve every path or equality of policy values on the full graph.
"""
from dataclasses import asdict, is_dataclass
import hashlib
import json
from collections import defaultdict, deque

from rladpath.env.goal_a_v3.witness import replay_witness_on_full_model
from rladpath.env.goal_a_v3.model import GROUP_WRITE, USER_TAKEOVER, LAPS_READ
from .model import MODEL_VERSION, V4Base

SLICE_VERSION = 'goal-a-v4-conservative-gpo-slice-v1'


def _canonical(value):
    if is_dataclass(value):
        return _canonical(asdict(value))
    if isinstance(value, dict):
        return {str(k): _canonical(v) for k, v in sorted(value.items(),key=lambda x:str(x[0]))}
    if isinstance(value, (set,frozenset)):
        return sorted((_canonical(v) for v in value),key=repr)
    if isinstance(value, (tuple,list)):
        return [_canonical(v) for v in value]
    return value


def _facts_digest(facts):
    body=json.dumps(_canonical(facts),sort_keys=True,separators=(',',':'),ensure_ascii=False).encode('utf8')
    return hashlib.sha256(body).hexdigest()


class SlicedV4Base(V4Base):
    def __init__(self, facts, entry, target, max_steps, needed, removed=frozenset()):
        super().__init__(facts,entry,target,max_steps,removed=removed)
        self.v4_needed=needed
        # The inherited flag controls the *v3* relevance filter. Keep it false:
        # this slice intentionally retains every v3 action and filters GPOs here.
        self.slice_active=True

    def _generate(self, state):
        actions=super()._generate(state)
        accounts,groups,hosts,gpos=self.v4_needed
        def keep(a):
            action=self.actions_dict[a]; target=action['target']; kind=action['type']
            if kind == 'ADD_MEMBER': return target in groups
            if kind in ('KEY_CREDENTIAL_ACCESS','SESSION_CREDENTIAL_ACCESS','HOST_IDENTITY'): return target in accounts
            if kind in ('ADMIN_ACCESS','GPO_APPLY_HOST'): return target in hosts
            typ=self.facts.types.get(target)
            if typ=='GPO': return target in gpos
            if typ=='Group': return target in groups
            if typ=='User': return target in accounts
            if typ=='Computer': return target in hosts or target in accounts
            return True
        return [a for a in actions if keep(a)]


def _dependency_closure(full):
    f=full.facts; target=full.target_node
    reverse=defaultdict(set); rights=defaultdict(list); admins=defaultdict(set); sessions=defaultdict(set)
    for member,groups in f.member_of.items():
        for group in groups: reverse[group].add(member)
    for holder,right,obj in f.rights: rights[obj].append((holder,right))
    for holder,host in f.admin_to: admins[host].add(holder)
    for host,user in f.sessions: sessions[user].add(host)
    work=deque(); accounts=set(); groups=set(); hosts=set(); gpos=set()
    def effective(holder):
        if f.types.get(holder)=='Group':
            queue=deque([holder]); seen={holder}
            while queue:
                principal=queue.popleft()
                typ=f.types.get(principal)
                if typ=='Group': work.append(('group',principal))
                elif typ in ('User','Computer'): work.append(('account',principal))
                for member in reverse.get(principal,()):
                    if member not in seen: seen.add(member);queue.append(member)
        elif f.types.get(holder) in ('User','Computer'):
            work.append(('account',holder))
    effective(target); work.append(('account',full.entry_node))
    if f.types.get(full.entry_node)=='Computer':
        domain=target.rsplit('-',1)[0]
        for p,typ in f.types.items():
            if typ=='User' and f.enabled.get(p) is True and isinstance(p,str) and p.rsplit('-',1)[0]==domain:
                work.append(('account',p))
    scope={p:full.scoped_hosts(p) for p,t in f.types.items() if t=='GPO'}
    while work:
        kind,obj=work.popleft()
        bucket={'account':accounts,'group':groups,'host':hosts,'gpo':gpos}[kind]
        if obj in bucket: continue
        bucket.add(obj)
        if kind=='account':
            for holder,right in rights[obj]:
                if right in USER_TAKEOVER+('AddKeyCredentialLink','WriteDacl','Owns','WriteOwner'): effective(holder)
            for host in sessions[obj]: work.append(('host',host))
            if f.types.get(obj)=='Computer': work.append(('host',obj))
        elif kind=='group':
            for holder,right in rights[obj]:
                if right in GROUP_WRITE+('AddSelf','WriteDacl','Owns','WriteOwner'): effective(holder)
        elif kind=='host':
            for holder in admins[obj]: effective(holder)
            if f.haslaps.get(obj):
                for holder,right in rights[obj]:
                    if right in LAPS_READ+('WriteDacl','Owns','WriteOwner'): effective(holder)
            for gpo,affected in scope.items():
                if obj in affected: work.append(('gpo',gpo))
        else:
            for holder,right in rights[obj]:
                if right in ('GenericAll','GenericWrite','WriteDacl','WriteOwner','Owns'): effective(holder)
    return tuple(frozenset(x) for x in (accounts,groups,hosts,gpos))


def build_goal_slice(facts, entry, target, horizon, *, removed=frozenset()):
    full=V4Base(facts,entry,target,horizon,removed=removed)
    gpos={p for p,t in facts.base.types.items() if t=='GPO'}
    needed=_dependency_closure(full)
    retained=needed[3]
    sliced=SlicedV4Base(facts,entry,target,horizon,needed,removed=removed)
    before=full.get_available_actions(full.initial_state())
    after=sliced.get_available_actions(sliced.initial_state())
    cert={'facts_sha256':_facts_digest(facts),'model_version':MODEL_VERSION,'slice_version':SLICE_VERSION,
          'included_gpos':sorted(retained),'excluded_gpos':sorted(gpos-retained),
          'nodes_before':len(facts.base.types),'nodes_after':len(facts.base.types),
          'initial_actions_before':len(before),'initial_actions_after':len(after),
          'needed_accounts':sorted(needed[0]),'needed_groups':sorted(needed[1]),'needed_hosts':sorted(needed[2]),
          'rules':['backward closure over goal membership, ACL holders, sessions, hosts and GPO scope',
                   'seed every same-domain enabled user for a Computer entry',
                   'retain only modeled effects targeting an element in the resulting dependency closure'],
          'value_equivalence_claimed':False}
    return sliced,cert


def replay_full_witness(facts,entry,target,horizon,witness):
    full=V4Base(facts,entry,target,horizon)
    state,reached=replay_witness_on_full_model(full,witness,horizon=horizon)
    if not reached:
        raise ValueError('witness does not reach Goal A')
    return state
