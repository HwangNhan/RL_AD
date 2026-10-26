import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from rladpath.experiment_v2 import adaptive_gate as ag  # noqa: E402
from rladpath.experiment_v2.action_table import load_table  # noqa: E402
from rladpath.experiment_v2.context import prepared, read_config  # noqa: E402

pytestmark = pytest.mark.skipif(not (ROOT / 'datasets/2026-10-23_14-13-33-683.json').is_file(), reason='raw ADSynth not present')


@pytest.fixture(scope='module')
def audit():
    cfg = read_config()
    table = load_table(ROOT / cfg['data']['action_table'])
    _, graph, actions, _ = prepared(cfg, 'development')
    task = cfg['selected_tasks']['tasks'][0]
    return cfg, table, graph, actions, task


def test_existing_v2_task_has_no_adaptive_value_and_the_gate_says_why(audit):
    cfg, table, graph, actions, task = audit
    row = ag.evaluate_task(cfg, table, graph, actions, task, task['dataset'])
    assert row['eligible_primary'] is False and row['eligible_secondary'] is False
    assert row['minimal_paths'] == 40 and row['route_groups'] >= 2 and row['branching_states'] >= 1
    assert set(ag.AUDIT_FIELDS) <= set(row)
    # DP and the static Dijkstra plan are both exact; the V2 benchmark found them equal for this task.
    assert row['adaptive_value_gap'] < ag.MIN_ADAPTIVE_VALUE_GAP
    assert row['rejection_reason']


def test_verdict_does_not_depend_on_the_regret_margin_for_this_task(audit):
    cfg, table, graph, actions, task = audit
    row = ag.evaluate_task(cfg, table, graph, actions, task, task['dataset'], min_regret=1e-9)
    assert row['eligible_primary'] is False and row['valid_primary_switches'] == 0
