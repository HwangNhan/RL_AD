"""Lossless Neo4j bridge with snapshot-scoped MERGE and hash verification, no driver."""
import csv,hashlib,json,base64
from pathlib import Path
from urllib.request import Request,urlopen
from urllib.parse import urlparse
import networkx as nx


def canonical_graph(graph):
    nodes=sorted([{'id':node,'attrs':attrs} for node,attrs in graph.nodes(data=True)],key=lambda r:r['id'])
    edges=sorted([{'source':u,'target':v,'key':key,'attrs':attrs} for u,v,key,attrs in graph.edges(keys=True,data=True)],
                 key=lambda r:(r['source'],r['target'],json.dumps(r['key'],sort_keys=True)))
    return {'nodes':nodes,'edges':edges}


def digest(graph):return hashlib.sha256(json.dumps(canonical_graph(graph),sort_keys=True,allow_nan=False).encode()).hexdigest()


def export_bundle(graph,directory,dataset_id):
    directory=Path(directory);directory.mkdir(parents=True,exist_ok=False)
    graph_hash=digest(graph);snapshot=dataset_id+'-'+graph_hash[:16];canonical=canonical_graph(graph)
    with (directory/'nodes.csv').open('w',encoding='utf-8',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=['snapshot_id','id','name','type','payload']);writer.writeheader()
        for row in canonical['nodes']:
            writer.writerow({'snapshot_id':snapshot,'id':row['id'],'name':row['attrs'].get('name',''),'type':row['attrs'].get('type',''),
                             'payload':json.dumps(row['attrs'],sort_keys=True)})
    with (directory/'edges.csv').open('w',encoding='utf-8',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=['snapshot_id','source','target','edge_id','original_key','relation','payload']);writer.writeheader()
        for row in canonical['edges']:
            writer.writerow({'snapshot_id':snapshot,'source':row['source'],'target':row['target'],
                             'edge_id':hashlib.sha256(json.dumps([row['source'],row['target'],row['key']]).encode()).hexdigest(),
                             'original_key':json.dumps(row['key']),'relation':row['attrs'].get('relation',''),
                             'payload':json.dumps(row['attrs'],sort_keys=True)})
    cypher="""// Review and run in a local/private Neo4j database after copying CSV files into its import directory.
// Nodes and relationships are isolated by immutable snapshot_id. No deletes.
LOAD CSV WITH HEADERS FROM 'file:///nodes.csv' AS row
MERGE (n:RLADObject {snapshot_id: row.snapshot_id, id: row.id})
SET n.name=row.name, n.type=row.type, n.payload=row.payload;
LOAD CSV WITH HEADERS FROM 'file:///edges.csv' AS row
MATCH (a:RLADObject {snapshot_id: row.snapshot_id, id: row.source})
MATCH (b:RLADObject {snapshot_id: row.snapshot_id, id: row.target})
MERGE (a)-[r:RLAD_REL {edge_id: row.edge_id}]->(b)
SET r.original_key=row.original_key, r.relation=row.relation, r.payload=row.payload;
"""
    (directory/'import.cypher').write_text(cypher,encoding='utf-8')
    result={'dataset_id':dataset_id,'snapshot_id':snapshot,'graph_sha256':graph_hash,'nodes':len(graph),'edges':graph.number_of_edges(),
            'neo4j_execution':'pending_external_database','contains_private_graph_data':dataset_id!='SYNTHETIC_STEALTH',
            'attribute_encoding':'JSON payload preserved losslessly; not a native BloodHound database schema'}
    (directory/'bundle.json').write_text(json.dumps(result,indent=2),encoding='utf-8');return result


def read_bundle(directory):
    graph=nx.MultiDiGraph();directory=Path(directory);meta=json.loads((directory/'bundle.json').read_text(encoding='utf-8'))
    with (directory/'nodes.csv').open(encoding='utf-8',newline='') as f:
        for row in csv.DictReader(f):
            if row['snapshot_id']!=meta['snapshot_id'] or row['id'] in graph:raise ValueError('CSV snapshot identity/duplicate node mismatch')
            graph.add_node(row['id'],**json.loads(row['payload']))
    with (directory/'edges.csv').open(encoding='utf-8',newline='') as f:
        for row in csv.DictReader(f):
            if row['snapshot_id']!=meta['snapshot_id'] or row['source'] not in graph or row['target'] not in graph:raise ValueError('CSV edge snapshot/endpoint mismatch')
            key=json.loads(row['original_key'])
            if graph.has_edge(row['source'],row['target'],key):raise ValueError('Duplicate CSV edge')
            graph.add_edge(row['source'],row['target'],key=key,**json.loads(row['payload']))
    if digest(graph)!=meta['graph_sha256']:raise ValueError('CSV graph checksum mismatch')
    return graph


def write_http(url, graph, snapshot, user, password, database='neo4j', batch_size=1000):
    """MERGE one immutable, namespaced snapshot through Neo4j's transaction HTTP API.

    No labels or relationships outside ``snapshot_id`` are matched, and no
    delete query is issued. Repeating the same snapshot is idempotent.
    """
    parsed=urlparse(url)
    if parsed.scheme not in ('http','https') or parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise ValueError('Neo4j HTTP(S) URL must not contain credentials or query')
    if not database.isalnum() or batch_size<1:raise ValueError('Invalid database/batch size')
    canonical=canonical_graph(graph)
    nodes=[{'snapshot':snapshot,'id':row['id'],'name':row['attrs'].get('name',''),
            'type':row['attrs'].get('type',''),'payload':json.dumps(row['attrs'],sort_keys=True)}
           for row in canonical['nodes']]
    edges=[{'snapshot':snapshot,'source':row['source'],'target':row['target'],
            'edge_id':hashlib.sha256(json.dumps([row['source'],row['target'],row['key']]).encode()).hexdigest(),
            'original_key':json.dumps(row['key']),'relation':row['attrs'].get('relation',''),
            'payload':json.dumps(row['attrs'],sort_keys=True)} for row in canonical['edges']]
    node_query=('UNWIND $rows AS row MERGE (n:RLADObject {snapshot_id:row.snapshot,id:row.id}) '
                'SET n.name=row.name,n.type=row.type,n.payload=row.payload')
    edge_query=('UNWIND $rows AS row MATCH (a:RLADObject {snapshot_id:row.snapshot,id:row.source}) '
                'MATCH (b:RLADObject {snapshot_id:row.snapshot,id:row.target}) '
                'MERGE (a)-[r:RLAD_REL {edge_id:row.edge_id}]->(b) '
                'SET r.original_key=row.original_key,r.relation=row.relation,r.payload=row.payload')
    endpoint=url.rstrip('/')+'/db/'+database+'/tx/commit'
    auth='Basic '+base64.b64encode((user+':'+password).encode()).decode()
    for query, records in ((node_query,nodes),(edge_query,edges)):
        for start in range(0,len(records),batch_size):
            payload={'statements':[{'statement':query,'parameters':{'rows':records[start:start+batch_size]}}]}
            request=Request(endpoint,data=json.dumps(payload).encode(),
                            headers={'Content-Type':'application/json','Authorization':auth})
            with urlopen(request,timeout=30) as response:
                document=json.loads(response.read(8*1024*1024+1))
            if document.get('errors'):
                raise ValueError('Neo4j snapshot MERGE failed; inspect database diagnostics')
    return {'snapshot_id':snapshot,'nodes_merged':len(nodes),'edges_merged':len(edges),
            'operation':'snapshot_scoped_idempotent_merge','deletes':0}


def read_http(url,snapshot,user,password,database='neo4j',max_records=100000):
    parsed=urlparse(url)
    if parsed.scheme not in ('http','https') or parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise ValueError('Neo4j HTTP(S) URL must not contain credentials or query')
    if not database.isalnum() or max_records<1:raise ValueError('Invalid database/resource limit')
    queries=["MATCH(n:RLADObject {snapshot_id:$snapshot}) RETURN n.id AS id,n.payload AS payload LIMIT $limit",
             "MATCH(a:RLADObject {snapshot_id:$snapshot})-[r:RLAD_REL]->(b:RLADObject {snapshot_id:$snapshot}) RETURN a.id AS source,b.id AS target,r.original_key AS original_key,r.payload AS payload LIMIT $limit"]
    payload={'statements':[{'statement':q,'parameters':{'snapshot':snapshot,'limit':max_records+1}} for q in queries]}
    request=Request(url.rstrip('/')+'/db/'+database+'/tx/commit',data=json.dumps(payload).encode(),
                    headers={'Content-Type':'application/json','Authorization':'Basic '+base64.b64encode((user+':'+password).encode()).decode()})
    with urlopen(request,timeout=15) as response:
        raw=response.read(64*1024*1024+1)
    if len(raw)>64*1024*1024:raise ValueError('Neo4j response exceeds bounded memory budget')
    document=json.loads(raw)
    if document.get('errors'):raise ValueError('Neo4j read query failed; inspect database diagnostics')
    if len(document.get('results',[]))!=2:raise ValueError('Neo4j response requires both graph result sets')
    rows=[]
    for result in document['results']:
        if len(result['data'])>max_records:raise ValueError('Neo4j read exceeds record budget; result inconclusive')
        rows.append([dict(zip(result['columns'],r['row'])) for r in result['data']])
    graph=nx.MultiDiGraph()
    for row in rows[0]:graph.add_node(row['id'],**json.loads(row['payload']))
    for row in rows[1]:
        if row['source'] not in graph or row['target'] not in graph:raise ValueError('Neo4j edge endpoint missing')
        graph.add_edge(row['source'],row['target'],key=json.loads(row['original_key']),**json.loads(row['payload']))
    return graph
