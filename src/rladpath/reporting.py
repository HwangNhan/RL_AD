"""Portable experiment tables and an offline HTML summary, no extra dependencies."""
import csv,json
from html import escape
from pathlib import Path


def write_csv(path,rows,fields):
    with Path(path).open('w',encoding='utf-8',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=fields,extrasaction='ignore');writer.writeheader()
        for row in rows:writer.writerow({k:json.dumps(v,sort_keys=True) if isinstance(v,(dict,list)) else v for k,v in row.items()})


def write_research_tables(directory,report):
    directory=Path(directory);benchmark=[];training=[];checkpoints=[]
    for row in report['runs']:
        for method in ['random','untrained','trained']:
            value=row.get(method)
            benchmark.append({'seed':row['seed'],'method':method,'evaluation_status':row.get('evaluation_status'),
                              'status':row['status'],**(value or {}),'evaluated':value is not None})
        training.extend({'seed':row['seed'],**h} for h in row.get('training_history',[]))
        checkpoints.extend({'seed':row['seed'],'episode':c['episode'],'recent_training_mean_return':c['recent_training_mean_return'],**c['evaluation']} for c in row.get('checkpoints',[]))
    for method in ['dijkstra']:
        value=report[method];benchmark.append({'seed':None,'method':method,'status':value['status'],'evaluated':value.get('reachable') is not None,
                                              **(value.get('score') or {'success':value.get('reachable'),'path_length':value.get('path_length'),'total_cost':value.get('total_cost')})})
    fields=['seed','method','status','evaluated','success','path_length','total_reward','discounted_return','gamma','total_cost','effort','cumulative_detection_probability',
            'modeled_success_probability','expected_goal_value','path_value','termination_reason','evaluation_seconds']
    write_csv(directory/'benchmark.csv',benchmark,fields)
    write_csv(directory/'risk_matrix.csv',report.get('risk_matrix',[]),['action_id','type','source','target','capability','success_probability','detection_probability','effort','parameter_source','parameter_status','taxonomy'])
    write_csv(directory/'risk_training_history.csv',training,['seed','episode','episode_return','episode_length','success','epsilon','termination_reason'])
    write_csv(directory/'evaluation_checkpoints.csv',checkpoints,['seed','episode','recent_training_mean_return','success','path_length','total_reward','path_value','cumulative_detection_probability'])
    remediation=[{'candidate_id':r['candidate']['id'],**(r.get('posture') or {}),
                  'before_search':r.get('before_dijkstra',report['dijkstra'])['status'],
                  'before_reachable':r.get('before_dijkstra',report['dijkstra']).get('reachable'),
                  'after_search':r['after_dijkstra']['status'],'after_reachable':r['after_dijkstra'].get('reachable'),
                  'alternative_path':r['after_dijkstra'].get('path'),'alternative_path_length':r['after_dijkstra'].get('path_length'),
                  'conclusion':r.get('conclusion'),'sample_replay':r.get('sample_replay'),
                  'scope':r.get('scope',(r.get('posture') or {}).get('scope'))} for r in report['remediation']]
    write_csv(directory/'remediation.csv',remediation,['candidate_id','before_search','before_reachable','after_search',
              'after_reachable','alternative_path','alternative_path_length','conclusion','sample_replay',
              'status','before','after','percent_reduction','absolute_reduction','scope'])
    header=''.join('<th>'+escape(k)+'</th>' for k in fields)
    body=''.join('<tr>'+''.join('<td>'+escape(str(row.get(k,'')))+'</td>' for k in fields)+'</tr>' for row in benchmark)
    html='<!doctype html><html lang="en"><meta charset="utf-8"><title>RL-ADPath experiment</title><style>body{font:14px system-ui;margin:2rem}table{border-collapse:collapse}td,th{padding:.5rem;border:1px solid #ccc}pre{white-space:pre-wrap}</style><h1>RL-ADPath scoped experiment</h1>'
    html+='<p>'+escape(report['objective_note'])+'</p><p>'+escape(' | '.join(report['limitations']))+'</p>'
    html+='<p>Dataset: '+escape(str(report.get('dataset_id')))+'; reward: '+escape(report.get('reward_profile','R1'))+'</p><table><thead><tr>'+header+'</tr></thead><tbody>'+body+'</tbody></table>'
    html+='<h2>Protocol and scope</h2><pre>'+escape(json.dumps({k:report.get(k) for k in ['scope','goal_spec','risk_model','hyperparameters','limits','stability_criterion']},indent=2))+'</pre>'
    html+='<h2>Replayed path coverage and simulated remediation</h2><p>Coverage concerns the surveyed paths and selected prerequisite witnesses. It does not prove a global choke point. Unreachable applies only to the stated goal and horizon after completed search; exhausted search remains inconclusive.</p>'
    html+='<pre>'+escape(json.dumps({'ranking':report.get('security_choke_points'),'before_after':remediation},indent=2))+'</pre>'
    html+='<p>Full records: analysis_report.json. Tables: benchmark.csv, risk_matrix.csv, remediation.csv, evaluation_checkpoints.csv.</p></html>'
    (directory/'research_report.html').write_text(html,encoding='utf-8')
