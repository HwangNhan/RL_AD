"""Single-task v4 worker; result is only complete after its digest is written."""
import json
import hashlib
import os
from pathlib import Path
import sys
import time
import traceback

import yaml
from rladpath.env.goal_a_v4.facts import facts_from_sharphound
from . import grounded_v4_demo_analysis as demo_analysis
from .grounded_v4_demo_analysis import analyze_demo
from .grounded_v4_sharphound_policy import tolerate_dangling_base_containment
from rladpath.paths import CODE_ROOT
from .grounded_v4_api import _object_digest, _write_json, _source_digest



def _facts(loaded):
    """Parse an upload after dropping only dangling Base ContainedBy references (see grounded_v4_sharphound_policy)."""
    view,warnings=tolerate_dangling_base_containment(loaded)
    return facts_from_sharphound(view),warnings

def training_progress_writer(directory, total, *, interval=1.0, clock=time.monotonic):
    """Progress display only (job_progress): writes {stage: training, episodesDone, episodesTotal, trainingSeconds} to
    progress.json at most once per `interval` seconds, always for the first and the last episode."""
    start=clock();last=[None]
    def report(done):
        now=clock()
        if done<total and last[0] is not None and now-last[0]<interval:return
        last[0]=now
        _write_json(Path(directory)/'progress.json',{'stage':'training','episodesDone':done,'episodesTotal':total,
                                                     'trainingSeconds':round(now-start,1)})
    return report


def execute(request, directory):
    directory=Path(directory)
    data=json.loads(Path(request['dataset_path']).read_text(encoding='utf8'))
    if data['datasetSha256']!=request['dataset_id'] or data['loadedSha256']!=_object_digest(data['loaded']):
        raise ValueError('uploaded dataset digest mismatch')
    config_path=CODE_ROOT/'configs/grounded_v2_c5_freeze.yaml'
    if request.get('config_sha256') and hashlib.sha256(config_path.read_bytes()).hexdigest()!=request['config_sha256']:
        raise ValueError('config digest changed')
    if request.get('source_sha256') and _source_digest()!=request['source_sha256']:
        raise ValueError('source digest changed')
    config=yaml.safe_load(config_path.read_text(encoding='utf8'))
    def progress(stage):_write_json(directory/'progress.json',{'stage':stage})
    progress('parsing')
    facts,topology_warnings=_facts(data['loaded'])
    # Demo contract goal-a-v4-demo-h8-four-methods-v2: fixed H=8, FULL_PROFILE; Q-learning, Dijkstra, MyopicGreedyV1, DP.
    # The episode budget is the Q-policy contract's (T2 200,000), not the C5 config's 50,000 (which would stop T2 in phase 1).
    episodes=demo_analysis.demo_episodes()
    result=analyze_demo(facts,request['entry'],request['target'],dataset_sha256=request['dataset_id'],manifest_seed=20261104,
                        q_seed=1,hp=config['hyper_parameters'],episodes=episodes,progress=progress,
                        loaded=data['loaded'],training_progress=training_progress_writer(directory,episodes))
    result.update(datasetSha256=request['dataset_id'],datasetSource='user_upload',cache_key=request['cache_key'],
                  topology_warnings=topology_warnings)
    _write_json(directory/'result.json',result)
    _write_json(directory/'result.sha256.json',{'sha256':_object_digest(result)})
    progress('complete')
    return result


def main():
    request_path=Path(sys.argv[1]);directory=request_path.parent
    try:
        request=json.loads(request_path.read_text(encoding='utf8'))
        execute(request,directory)
    except Exception as error:
        traceback.print_exc()
        _write_json(directory/'error.json',{'code':'worker_exception','error_type':type(error).__name__,'message':str(error)})
        raise


if __name__=='__main__':main()
