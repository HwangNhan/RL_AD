"""New ADSynth-derived graph and equivalent in-memory collector topology."""
from pathlib import Path

from rladpath.env.goal_a_v3.facts import research_loaded_data
from rladpath.env.goal_a_v4.facts import facts_from_adsynth, facts_from_sharphound
from rladpath.env.goal_a_v4.topology_ingest import topology_from_adsynth


def test_adsynth_and_collector_shaped_facts_agree():
    path=Path(__file__).resolve().parents[1]/'datasets/ad_final_adsynth_v1.jsonl'
    loaded,_=research_loaded_data(path);source=topology_from_adsynth(path)
    objects={x['ObjectIdentifier']:x for rows in loaded.values() for x in rows}
    for parent,child in source.contains:
        if parent in objects and child in objects:
            objects[parent].setdefault('ChildObjects',[]).append({'ObjectIdentifier':child,'ObjectType':'Unknown'})
    for link in source.links:
        gpo,parent,enforced=link[:3]
        if parent in objects and gpo in objects:
            objects[parent].setdefault('Links',[]).append({'GUID':gpo,'IsEnforced':enforced})
    adsynth,_=facts_from_adsynth(path);collector=facts_from_sharphound(loaded)
    assert collector.kerberoastable==adsynth.kerberoastable
    assert collector.base.rights==adsynth.base.rights
    assert set(collector.links)=={link[:3] for link in adsynth.links if link[0] in objects and link[1] in objects}
    assert set(collector.contains)=={pair for pair in adsynth.contains if pair[0] in objects and pair[1] in objects}
