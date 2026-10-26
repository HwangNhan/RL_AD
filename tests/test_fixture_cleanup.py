from pathlib import Path
import json
from synthetic_inputs import make_inputs
from rladpath.api import service as api
from rladpath.data.dataset_loader import load_dataset
from rladpath.graph.capability_graph import build_multigraph
from rladpath.actions.action_model import build_action_candidates

ROOT=Path(__file__).resolve().parents[1]


def test_no_prebuilt_synthetic_inputs_or_active_registration():
    assert not (ROOT/'datasets/ToyGraph').exists()
    assert not (ROOT/'datasets/fixtures').exists()
    assert not (ROOT/'configs/testing').exists()
    assert not (ROOT/'configs/risk/synthetic_stealth.yaml').exists()
    rows=api.list_datasets()
    a3_ids=[r['id'] for r in rows if r['maturityStage']=='A3']
    assert len(a3_ids)==6 and all(i.startswith('A3_REAL_V2_') for i in a3_ids)
    assert all(r['maturityStage'] in ('A3','AD_SNAPSHOT') for r in rows)
    export=json.loads((ROOT/'frontend/public/data/dataset_results.json').read_text(encoding='utf-8'))
    assert all(not r.get('fixture') and r['id'] not in ('TOYGRAPH','SYNTHETIC_STEALTH','A2_MOCK_NEGATIVE') for r in export['runs'])


def test_generated_inputs_have_original_semantic_shape(tmp_path):
    for kind,expected in [('toy',(7,5,3)),('mock_negative',(4,0,0)),('synthetic_stealth',(8,6,6))]:
        _,_,directory=make_inputs(tmp_path/kind,kind)
        graph=build_multigraph(load_dataset(directory));actions=build_action_candidates(graph)
        assert (len(graph),graph.number_of_edges(),len(actions))==expected
