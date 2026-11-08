"""A synthetic task uses one v4 environment for all analysis methods."""
import json
from rladpath.env.goal_a_v4.analysis import analyze
from test_goal_a_v4_gpo import S,make_base


def test_analysis_methods_share_goal_and_exclude_stop_from_remediation():
    base=make_base()
    hp={'alpha':0.5,'gamma':1.0,'alpha_schedule':'visit','epsilon_start':1.0,'epsilon_min':0.4,
        'epsilon_decay':0.9999389158169231,'exploration':'count_based','reverse_episode_replay':True,'reverse_replay_passes':1}
    result=analyze(base.gpo_facts,S['entry'],S['target'],manifest_seed=7,q_seed=204,hp=hp,episodes=10)
    assert result['status']=='complete'
    assert set(result['metrics'])=={'q','dijkstra','greedy','dp'}
    assert result['d_star']==4 and result['full_witness_replay'] is True
    assert len(result['q_sha256'])==64
    assert all('__GOAL_A_V3_VOLUNTARY_STOP__' not in x['removed'] for x in result['remediation'].values())
    assert json.loads(json.dumps(result))['status']=='complete'
