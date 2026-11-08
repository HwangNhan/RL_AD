"""Build the pre-registered synthetic V2 graph from the one frozen raw input."""
from collections import defaultdict,deque
import argparse
import copy
import hashlib
import json
import os
from pathlib import Path
import random
import tempfile

ROOT=Path(__file__).resolve().parents[1]
RAW=ROOT/'outputs/review3/rl_goal_a_v4_gpo_final/adsynth_raw_work/generated_datasets/2026-11-07_05-00-00-103.json'
RAW_SHA='fe09cb26b64e9aa388c4a8e5f6cea840f7451af9a75e886a771a5f74ae8707d6'
BUILDER_VERSION='adsynth-controlled-v2'
SEED=20261107


def jsonl_bytes(records):
    return ''.join(json.dumps(x,sort_keys=True,separators=(',',':'),ensure_ascii=False)+'\n' for x in records).encode('utf8')


def augment(records,*,seed):
    records=copy.deepcopy(records)
    nodes={str(x['id']):x for x in records if x.get('type')=='node'}
    if len(nodes)!=sum(x.get('type')=='node' for x in records):raise ValueError('duplicate node id')
    relationships=[x for x in records if x.get('type')=='relationship']
    def oid(obj):return (obj.get('properties') or {}).get('objectid')
    targets=sorted((oid(n),i) for i,n in nodes.items() if 'Group' in n.get('labels',()) and isinstance(oid(n),str) and oid(n).endswith('-512'))
    if len(targets)!=1:raise ValueError('expected exactly one target group')
    target_sid,target=targets[0];domain=target_sid.rsplit('-',1)[0]
    members=defaultdict(set);children=defaultdict(set)
    for r in relationships:
        a,b=str(r['start']['id']),str(r['end']['id'])
        if r.get('label')=='MemberOf':members[a].add(b)
        if r.get('label')=='Contains':children[a].add(b)
    def at_goal(node_id):
        seen={node_id};todo=deque([node_id])
        while todo:
            for group in members[todo.popleft()]:
                n=nodes.get(group,{});value=oid(n)
                if 'Group' not in n.get('labels',()) or not isinstance(value,str) or value.rsplit('-',1)[0]!=domain:continue
                if group==target:return True
                if group not in seen:seen.add(group);todo.append(group)
        return False
    pool=sorted((oid(n),i) for i,n in nodes.items() if 'User' in n.get('labels',()) and isinstance(oid(n),str)
                and oid(n).rsplit('-',1)[0]==domain and (n.get('properties') or {}).get('enabled') is True and not at_goal(i))
    if len(pool)<63:raise ValueError('eligible user pool smaller than 63')
    chosen=random.Random(seed).sample(pool,63)
    acl,kerberos,gpo_entries,mixed,full=chosen[:15],chosen[15:30],chosen[30:45],chosen[45:60],chosen[60:61]
    intermediate,service=chosen[61],chosen[62]
    scopes=[]
    for r in relationships:
        if r.get('label')!='GpLink':continue
        g,o=str(r['start']['id']),str(r['end']['id']);props=r.get('properties') or {}
        if 'GPO' not in nodes.get(g,{}).get('labels',()) or 'OU' not in nodes.get(o,{}).get('labels',()) or props.get('enabled') is False:continue
        seen={o};todo=deque([o])
        while todo:
            for child in sorted(children[todo.popleft()]):
                if child in seen or child not in nodes:continue
                seen.add(child);n=nodes[child];p=n.get('properties') or {};labels=n.get('labels',())
                if 'Computer' in labels and p.get('enabled') is True:scopes.append((str(oid(nodes[g])),str(oid(nodes[o])),str(oid(n)),g,o,child))
                elif 'OU' in labels and (p.get('blocksInheritance') is not True or props.get('enforced') is True):todo.append(child)
    if not scopes:raise ValueError('no GPO-linked OU with enabled host')
    _,_,_,gpo,ou,host=sorted(scopes)[0]
    service_props=nodes[service[1]].setdefault('properties',{})
    service_props['hasspn']=True;service_props['serviceprincipalnames']=['SYNTHETIC/service.example.invalid']
    used={str(r.get('id')) for r in relationships}
    existing={(r.get('label'),str(r['start']['id']),str(r['end']['id'])) for r in relationships}
    additions=[]
    def add(label,source,dest,role,is_acl=True):
        key=(label,source,dest)
        if key in existing:return
        number=len(additions);name=f'controlled_v2_{number:04d}'
        while name in used:number+=1;name=f'controlled_v2_{number:04d}'
        used.add(name);existing.add(key)
        additions.append({'type':'relationship','id':name,'label':label,
          'properties':{'isacl':is_acl,'synthetic_controlled_augmentation':True,'builder_version':BUILDER_VERSION,'scenario_role':role},
          'start':{'id':source,'labels':nodes[source].get('labels',[])},'end':{'id':dest,'labels':nodes[dest].get('labels',[])}})
    for _,n in acl:
        add('GenericAll',n,intermediate[1],'ACL_PROFILE')
        add('ForceChangePassword',n,intermediate[1],'ACL_PROFILE')
    for _,n in gpo_entries:add('GenericWrite',n,gpo,'GPO_PROFILE')
    for role,entries in (('MIXED_PROFILE',mixed),('FULL_PROFILE',full)):
        for _,n in entries:
            add('GenericAll',n,intermediate[1],role);add('GenericWrite',n,gpo,role)
    add('AddMember',intermediate[1],target,'ACL_CONTINUATION')
    add('WriteDacl',service[1],target,'SERVICE_CONTINUATION')
    add('HasSession',host,service[1],'GPO_CONTINUATION',False)
    records.extend(additions)
    roles={'acl':[x[0] for x in acl],'kerberos':[x[0] for x in kerberos], 'gpo':[x[0] for x in gpo_entries],
           'mixed':[x[0] for x in mixed],'full':[x[0] for x in full],
           'acl_intermediate':intermediate[0],'service_user':service[0], 'target':target_sid,
           'gpo_id':oid(nodes[gpo]),'ou_id':oid(nodes[ou]),'host_id':oid(nodes[host]),
           'added_relationships':len(additions),'builder_version':BUILDER_VERSION,'seed':seed,'a3_used':False}
    return records,roles


def _write_new(path,data):
    if path.exists():raise FileExistsError(path)
    path.parent.mkdir(parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(dir=path.parent,prefix='.'+path.name,suffix='.tmp')
    with os.fdopen(fd,'wb') as f:f.write(data);f.flush();os.fsync(f.fileno())
    os.replace(tmp,path)


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--input',default=str(RAW));parser.add_argument('--output',required=True);parser.add_argument('--metadata',required=True)
    args=parser.parse_args();source=Path(args.input).resolve()
    if source!=RAW.resolve():raise ValueError('only the registered frozen raw input is accepted')
    raw=source.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=RAW_SHA:raise ValueError('raw input SHA mismatch')
    output=Path(args.output).resolve();metadata=Path(args.metadata).resolve()
    if output==metadata or output==source or output.name=='ad_final_adsynth_v1.jsonl':raise ValueError('invalid output target')
    records=[json.loads(line) for line in raw.splitlines() if line.strip()]
    graph,roles=augment(records,seed=SEED);payload=jsonl_bytes(graph)
    roles.update(raw_sha256=RAW_SHA,dataset_sha256=hashlib.sha256(payload).hexdigest())
    _write_new(output,payload);_write_new(metadata,(json.dumps(roles,sort_keys=True,indent=2)+'\n').encode('utf8'))
    print('dataset_sha256',roles['dataset_sha256'],'added_relationships',roles['added_relationships'])


if __name__=='__main__':main()
