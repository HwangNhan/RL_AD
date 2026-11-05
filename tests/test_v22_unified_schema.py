"""The unified contract's own JSON Schema validates its own example, and rejects a result missing a required field."""
import json
from copy import deepcopy
from pathlib import Path

import jsonschema
import pytest

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = json.loads((ROOT / 'schemas/v22_unified_result.schema.json').read_text(encoding='utf-8'))
EXAMPLE = json.loads((ROOT / 'schemas/examples/v22_unified_result.example.json').read_text(encoding='utf-8'))


def validate(doc):
    jsonschema.validate(doc, SCHEMA)


def test_example_is_valid():
    validate(EXAMPLE)


@pytest.mark.parametrize('field', ['contract_version', 'run_id', 'analysis_level', 'ground_truth_status',
                                   'comparison_status', 'dataset', 'integrity', 'graph_summary', 'routes',
                                   'adaptive_gate', 'methods', 'choke_points', 'limitations', 'artifact_manifest'])
def test_each_required_top_level_field_is_enforced(field):
    doc = deepcopy(EXAMPLE)
    del doc[field]
    with pytest.raises(jsonschema.ValidationError):
        validate(doc)


def test_adaptive_comparison_requires_q_learning_dijkstra_and_a_win_tie_loss_table():
    doc = deepcopy(EXAMPLE)
    del doc['methods']['dijkstra']
    with pytest.raises(jsonschema.ValidationError):
        validate(doc)
    doc = deepcopy(EXAMPLE)
    del doc['win_tie_loss']
    with pytest.raises(jsonschema.ValidationError):
        validate(doc)


def test_path_and_choke_point_may_not_carry_a_win_tie_loss_table_or_a_passed_gate():
    doc = deepcopy(EXAMPLE)
    doc['analysis_level'] = 'path_and_choke_point'
    doc['comparison_status'] = 'not_eligible'
    doc['adaptive_gate'] = {'pass': False, 'reasons': ['no policy switch state'], 'uses_q_table_or_outcomes': False}
    del doc['win_tie_loss']
    doc['methods'] = {}
    validate(doc)
    bad = deepcopy(doc)
    bad['win_tie_loss'] = EXAMPLE['win_tie_loss']
    with pytest.raises(jsonschema.ValidationError):
        validate(bad)


def test_path_and_choke_point_may_not_carry_a_method_comparison_at_all():
    """Nothing is trained when the gate fails, so a path-only result can never carry trained methods --- there is
    no 'exploratory' comparison inside the main contract."""
    doc = deepcopy(EXAMPLE)
    doc['analysis_level'] = 'path_and_choke_point'
    doc['comparison_status'] = 'not_eligible'
    doc['adaptive_gate'] = {'pass': False, 'reasons': ['no policy switch state'], 'uses_q_table_or_outcomes': False}
    del doc['win_tie_loss']
    with pytest.raises(jsonschema.ValidationError):
        validate(doc)  # methods still populated from the adaptive example
    doc['methods'] = {}
    validate(doc)


def test_comparison_status_has_no_exploratory_value():
    doc = deepcopy(EXAMPLE)
    doc['comparison_status'] = 'exploratory_not_eligible'
    with pytest.raises(jsonschema.ValidationError):
        validate(doc)


def test_unreachable_requires_complete_ground_truth_and_no_routes():
    doc = deepcopy(EXAMPLE)
    doc.update(analysis_level='unreachable', comparison_status='not_run', routes=[],
               adaptive_gate={'pass': False, 'reasons': [], 'uses_q_table_or_outcomes': False})
    del doc['methods']['q_learning']
    del doc['win_tie_loss']
    validate(doc)
    bad = deepcopy(doc)
    bad['ground_truth_status'] = 'inconclusive'
    with pytest.raises(jsonschema.ValidationError):
        validate(bad)


def test_inconclusive_can_never_claim_complete_ground_truth():
    doc = deepcopy(EXAMPLE)
    doc.update(analysis_level='inconclusive', ground_truth_status='inconclusive', comparison_status='inconclusive')
    validate(doc)
    bad = deepcopy(doc)
    bad['ground_truth_status'] = 'complete'
    with pytest.raises(jsonschema.ValidationError):
        validate(bad)


def test_a_choke_point_label_enum_rejects_an_invented_verdict():
    doc = deepcopy(EXAMPLE)
    doc['choke_points'][0]['label'] = 'definitely_a_choke_point'
    with pytest.raises(jsonschema.ValidationError):
        validate(doc)
