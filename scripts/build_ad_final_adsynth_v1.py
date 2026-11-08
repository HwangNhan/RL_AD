"""Deterministic, offline augmentation of a frozen synthetic ADSynth graph.

This script never reads training results or performs actions on a real domain.
See AUGMENTATION_SPEC.md for the pre-registered synthetic misconfigurations.
"""
from collections import defaultdict, deque
import argparse
import copy
import hashlib
import json
import os
from pathlib import Path
import random
import tempfile


def jsonl_bytes(records):
    return ''.join(json.dumps(x,sort_keys=True,separators=(',',':'),ensure_ascii=False)+'\n' for x in records).encode('utf8')


def augment(records, *, seed):
    records=copy.deepcopy(records)
    nodes={str(x['id']):x for x in records if x.get('type')=='node'}
    if len(nodes)!=sum(x.get('type')=='node' for x in records): raise ValueError('duplicate node ID')
    rels=[x for x in records if x.get('type')=='relationship']
    oid=lambda n:(n.get('properties') or {}).get('objectid')
    targets=sorted((oid(n),i) for i,n in nodes.items() if 'Group' in n.get('labels',[]) and isinstance(oid(n),str) and oid(n).endswith('-512'))
    if len(targets)!=1: raise ValueError('expected exactly one target group')
    target_oid,target_id=targets[0]; domain=target_oid.rsplit('-',1)[0]
    membership=defaultdict(set); children=defaultdict(set)
    for edge in rels:
        a,b=str(edge['start']['id']),str(edge['end']['id'])
        if edge.get('label')=='MemberOf': membership[a].add(b)
        if edge.get('label')=='Contains': children[a].add(b)
    def at_goal(i):
        seen={i}; queue=deque([i])
        while queue:
            for g in membership.get(queue.popleft(),()):
                node=nodes.get(g,{})
                if 'Group' not in node.get('labels',[]) or not isinstance(oid(node),str) or oid(node).rsplit('-',1)[0]!=domain: continue
                if g==target_id:return True
                if g not in seen:seen.add(g);queue.append(g)
        return False
    pool=sorted((oid(n),i) for i,n in nodes.items() if 'User' in n.get('labels',[]) and isinstance(oid(n),str)
                and oid(n).rsplit('-',1)[0]==domain and (n.get('properties') or {}).get('enabled') is True and not at_goal(i))
    if len(pool)<45:raise ValueError('eligible user pool smaller than 45')
    selected=random.Random(seed).sample(pool,45)
    candidates=[]
    for edge in rels:
        if edge.get('label')!='GpLink':continue
        g,o=str(edge['start']['id']),str(edge['end']['id'])
        if 'GPO' not in nodes.get(g,{}).get('labels',[]) or 'OU' not in nodes.get(o,{}).get('labels',[]):continue
        props=edge.get('properties') or {}
        if props.get('enabled') is False:continue
        queue=deque([o]);seen={o}; hosts=[]
        while queue:
            parent=queue.popleft()
            for child in sorted(children[parent]):
                if child in seen or child not in nodes:continue
                seen.add(child); n=nodes[child]; labels=n.get('labels',[]); p=n.get('properties') or {}
                if 'Computer' in labels and p.get('enabled') is True:hosts.append(child)
                elif 'OU' in labels and (p.get('blocksInheritance') is not True or props.get('enforced') is True):queue.append(child)
        for host in hosts:candidates.append((str(oid(nodes[g])),str(oid(nodes[o])),str(oid(nodes[host])),g,o,host))
    if not candidates:raise ValueError('no GPO-linked OU with enabled host')
    _,_,_,gpo,ou,host=sorted(candidates)[0]
    acl,kerb,gpo_entries,mixed=selected[:14],selected[14:28],selected[28:42],selected[42:43]
    actor,service=selected[43],selected[44]
    sp=nodes[service[1]].setdefault('properties',{})
    sp['hasspn']=True;sp['serviceprincipalnames']=['SYNTHETIC/service.example.invalid']
    used_ids={str(x.get('id')) for x in records if x.get('type')=='relationship'}
    existing={(x.get('label'),str(x['start']['id']),str(x['end']['id'])) for x in rels}
    additions=[]
    def add(label,a,b,is_acl):
        key=(label,a,b)
        if key in existing:return
        number=len(additions); rid=f'controlled_synthetic_{number:04d}'
        while rid in used_ids:number+=1;rid=f'controlled_synthetic_{number:04d}'
        used_ids.add(rid);existing.add(key)
        edge={'type':'relationship','id':rid,'label':label,
              'properties':{'isacl':is_acl,'synthetic_controlled_augmentation':True},
              'start':{'id':a,'labels':nodes[a].get('labels',[])},'end':{'id':b,'labels':nodes[b].get('labels',[])}}
        additions.append(edge)
    for _,i in acl:add('AddMember',i,target_id,True)
    for _,i in gpo_entries:add('GenericWrite',i,gpo,True)
    add('GenericAll',mixed[0][1],actor[1],True)
    add('GenericWrite',actor[1],gpo,True)
    add('AddMember',service[1],target_id,True)
    add('HasSession',host,service[1],False)
    records.extend(additions)
    info={'a3_used':False,'seed':seed,'dataset_label':'ADSynth-derived synthetic dataset with controlled misconfigurations',
          'acl_entries':[x[0] for x in acl],'kerberos_entries':[x[0] for x in kerb],
          'gpo_entries':[x[0] for x in gpo_entries],'mixed_entries':[x[0] for x in mixed],
          'intermediate_user':actor[0],'service_user':service[0],'target':target_oid,
          'gpo':oid(nodes[gpo]),'ou':oid(nodes[ou]),'host':oid(nodes[host]),
          'added_relationships':len(additions),'modified_user_spn_count':1,'reachable_tasks_verified':False}
    return records,info


def _write_new(path, content):
    if path.exists():raise FileExistsError(path)
    path.parent.mkdir(parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(dir=path.parent,prefix='.'+path.name,suffix='.tmp')
    with os.fdopen(fd,'wb') as f:f.write(content);f.flush();os.fsync(f.fileno())
    os.replace(tmp,path)


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--input',required=True);parser.add_argument('--output',required=True);parser.add_argument('--metadata',required=True);parser.add_argument('--seed',type=int,required=True)
    a=parser.parse_args();raw=Path(a.input).read_bytes();records=[json.loads(line) for line in raw.splitlines() if line.strip()]
    result,metadata=augment(records,seed=a.seed);data=jsonl_bytes(result)
    metadata.update(raw_sha256=hashlib.sha256(raw).hexdigest(),final_sha256=hashlib.sha256(data).hexdigest())
    _write_new(Path(a.output),data);_write_new(Path(a.metadata),(json.dumps(metadata,indent=2,sort_keys=True)+'\n').encode())
    print('final_sha256',metadata['final_sha256'],'added_relationships',metadata['added_relationships'])


if __name__=='__main__':main()
