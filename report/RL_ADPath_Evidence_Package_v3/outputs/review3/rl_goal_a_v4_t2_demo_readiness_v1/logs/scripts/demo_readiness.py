"""T2 Demo deployment readiness (DEMO_DEPLOYMENT_READINESS_PLAN.json). Runs each Demo exactly once, in order, through the worker
path (grounded_v4_worker.execute) with episodes = the T2 training contract's 200,000 and the T2 contract set in-process.
Usage (RLADPATH_DATA_ROOT must be the temporary store C:\\Users\\NguyenNhan\\qt2): demo_readiness.py"""
import hashlib
import json
import os
import sys
import time
import traceback
from pathlib import Path

ROOT = Path(r'C:\Users\NguyenNhan\Desktop\A1')
D = ROOT / 'outputs/review3/rl_goal_a_v4_t2_demo_readiness_v1'
STORE = Path(r'C:\Users\NguyenNhan\qt2')
assert os.environ.get('RLADPATH_DATA_ROOT') == str(STORE), 'RLADPATH_DATA_ROOT must be the temporary store'
sys.path.insert(0, str(ROOT / 'src'))
EQ = 1e-9


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


# locks first: plan + sources
for line in (D / 'DEMO_DEPLOYMENT_READINESS_PLAN.sha256').read_text(encoding='utf8').splitlines():
    digest, name = line.split(' *', 1)
    p = D / name if (D / name).exists() else ROOT / name
    assert sha(p) == digest, f'locked file changed: {name}'
OUT_JSON = D / 'DEMO_READINESS.json'
assert not OUT_JSON.exists(), 'already run once: the plan allows exactly one run'

from rladpath.api import grounded_v4_api as api  # noqa: E402
from rladpath.api import grounded_v4_demo_analysis as demo  # noqa: E402
from rladpath.api import grounded_v4_q_policy as qp  # noqa: E402
from rladpath.api import grounded_v4_worker as worker  # noqa: E402
from rladpath.env.goal_a_v3.model import STOP_ACTION_ID  # noqa: E402
import yaml  # noqa: E402

PLAN = json.loads((D / 'DEMO_DEPLOYMENT_READINESS_PLAN.json').read_text(encoding='utf8'))
T2 = PLAN['frozen_t2']['contract']
JOBS = STORE / 'outputs/review3/rl_goal_a_v4_gpo_final/upload_mode/jobs'
demo.Q_POLICY_CONTRACT = T2                      # in-process only; the source still says C5
EPISODES = qp.training_contract(T2)['episodes']
assert EPISODES == 200000


def initial_stop(result):
    d = result.get('q_diagnostics') or {}
    roots = [p for p in d.get('decisionPoints') or [] if p.get('remainingSteps') == 8 and p.get('failedEdges') == 0
             and abs(p.get('reachProbability', 0) - 1.0) < 1e-12]
    if len(roots) != 1:
        raise RuntimeError('initial decision point not found in q_diagnostics')
    return roots[0].get('chosen') == STOP_ACTION_ID


def graph_counts(job):
    g = api.graph(job)
    edges, ctx = g.get('edges') or [], g.get('contextEdges') or []
    return {'graphContract': (g.get('taskGraph') or {}).get('graphContract'), 'provenance': (g.get('taskGraph') or {}).get('provenanceStatus'),
            'modeledActions': len(edges), 'memberOfContext': len(ctx), 'memberOfIsAction': any(e.get('isAction') for e in ctx),
            'actionEdgesWithMemberOfType': sum(1 for e in edges if e.get('type') == 'MEMBER_OF')}


def chokes(result):
    cv = result.get('choke_verification') or {}
    cov = cv.get('coverage') or {}
    return {'chokes': [[c.get('sourceName'), c.get('targetName')] for c in cv.get('verifiedStructuralChokes') or []],
            'eligible': cov.get('eligible'), 'inconclusive': cov.get('inconclusive'), 'complete': cov.get('complete')}


config = yaml.safe_load((ROOT / 'configs/grounded_v2_c5_freeze.yaml').read_text(encoding='utf8'))
out = {'plan_sha256': sha(D / 'DEMO_DEPLOYMENT_READINESS_PLAN.json'), 'contract': T2, 'episodes': EPISODES, 'demos': {}}
for name, lock in PLAN['locked_automatic_tasks'].items():
    if name == 'rule':
        continue
    rec = {'demo': name, 'dataset': lock['dataset']}
    ref_dir = JOBS / lock['c5_reference_job']
    ref = json.loads((ref_dir / 'result.json').read_text(encoding='utf8'))
    ref_req = json.loads((ref_dir / 'request.json').read_text(encoding='utf8'))
    try:
        rt = api.task_profiles(lock['dataset'])['recommendation']['recommendedTask']
        rec['selector'] = {'entry_name': rt.get('entryName'), 'entry': rt['entry'], 'target': rt['target']}
        rec['D5'] = rt['entry'] == ref_req['entry'] and rt['target'] == ref_req['target'] and rt.get('entryName') == lock['entry_name']
        job = hashlib.sha256(f't2-readiness-{name}'.encode()).hexdigest()[:32]
        folder = JOBS / job
        folder.mkdir(parents=True, exist_ok=False)
        request = {'dataset_id': lock['dataset'], 'dataset_path': str(api._dataset_path(lock['dataset'])), 'entry': rt['entry'],
                   'target': rt['target'], 'cache_key': 't2-readiness-' + name, 'started': time.strftime('%Y-%m-%dT%H:%M:%S+00:00', time.gmtime()),
                   'demo_contract_version': demo.DEMO_CONTRACT_VERSION, 'q_policy_contract': T2,
                   'q_training': {**qp.training_contract(T2), 'episodes': EPISODES}, 'reward_contract': qp.REWARD_CONTRACT,
                   'selection_mode': 'auto', 'episodes': EPISODES}
        api._write_json(folder / 'request.json', request)
        # = grounded_v4_worker.execute, with the T2 contract's episode budget
        data = json.loads(Path(request['dataset_path']).read_text(encoding='utf8'))
        assert data['datasetSha256'] == lock['dataset']
        facts, warnings = worker._facts(data['loaded'])
        t0 = time.perf_counter()
        r = demo.analyze_demo(facts, rt['entry'], rt['target'], dataset_sha256=lock['dataset'], manifest_seed=20261104, q_seed=1,
                              hp=config['hyper_parameters'], episodes=EPISODES, progress=lambda s: None, loaded=data['loaded'])
        secs = time.perf_counter() - t0
        r.update(datasetSha256=lock['dataset'], datasetSource='user_upload', cache_key=request['cache_key'], topology_warnings=warnings)
        api._write_json(folder / 'result.json', r)
        api._write_json(folder / 'result.sha256.json', {'sha256': api._object_digest(r)})
        api._write_json(folder / 'progress.json', {'stage': 'complete', 'cache': 'miss'})
        api._write_json(folder / 'exit.json', {'exit_code': 0, 'termination_source': 'completed', 'elapsed_seconds': secs,
                                               'note': 'in-process T2 readiness run (worker path, not a worker subprocess)'})
        m, mr = r['metrics'], ref['metrics']
        fb = (r.get('q_diagnostics') or {}).get('fallback') or {}
        fb_ref = (ref.get('q_diagnostics') or {}).get('fallback') or {}
        g, g_ref = graph_counts(job), graph_counts(lock['c5_reference_job'])
        ch, ch_ref = chokes(r), chokes(ref)
        rec.update({'job': job, 'seconds': round(secs, 1), 'q_policy_contract': r['q_policy_contract'], 'episodes': r.get('episodes'),
                    'q_sha256': r.get('q_sha256'), 'q': m['q'], 'dijkstra': m['dijkstra']['return'], 'myopic': m['greedy']['return'],
                    'dp': m['dp']['return'], 'q_minus_dijkstra': m['q']['return'] - m['dijkstra']['return'],
                    'dp_minus_q': m['dp']['return'] - m['q']['return'], 'c5_reference_q': mr['q']['return'],
                    'initial_stop': initial_stop(r), 'fallback': fb, 'fallback_c5_reference': fb_ref,
                    'stop_episode_share': (r.get('q_diagnostics') or {}).get('stopEpisodeShare'),
                    'checkpoints': {k: {'q': v.get('return'), 'qSha256': v.get('qSha256'), 'fallbackRate': v.get('fallbackRate')}
                                    for k, v in ((r.get('q_diagnostics') or {}).get('checkpoints') or {}).items()},
                    'graph': g, 'graph_c5_reference': g_ref, 'verification': ch, 'verification_c5_reference': ch_ref})
        rec['D1'] = m['q']['return'] > m['dijkstra']['return'] + EQ
        rec['D2'] = m['q']['return'] <= m['dp']['return'] + EQ
        rec['D3'] = not (rec['initial_stop'] and m['dp']['return'] > 0)
        rec['D4'] = fb.get('rate', 1.0) <= fb_ref.get('rate', 0.0) + 1e-12
        rec['D6'] = (g == g_ref and g['provenance'] == 'complete' and not g['memberOfIsAction'] and g['actionEdgesWithMemberOfType'] == 0)
        rec['D7'] = (ch == ch_ref and all(abs(m[k]['return'] - mr[k]['return']) <= 1e-12 for k in ('dijkstra', 'greedy', 'dp')))
        rec['status'] = 'complete'
    except Exception as error:  # noqa: BLE001 - a crash fails D4 for that Demo; the next Demo still runs once
        rec.update({'status': 'crash', 'error': f'{type(error).__name__}: {error}', 'traceback': traceback.format_exc()[-1500:], 'D4': False})
    rec['passed'] = rec.get('status') == 'complete' and all(rec.get(k) for k in ('D1', 'D2', 'D3', 'D4', 'D5', 'D6', 'D7'))
    out['demos'][name] = rec
    print(name, rec.get('status'), {k: rec.get(k) for k in ('D1', 'D2', 'D3', 'D4', 'D5', 'D6', 'D7')},
          'Q', rec.get('q', {}).get('return'), 'Dij', rec.get('dijkstra'), 'DP', rec.get('dp'), flush=True)
out['all_passed_D1_D7'] = all(v['passed'] for v in out['demos'].values())
OUT_JSON.write_text(json.dumps(out, indent=1), encoding='utf8')
