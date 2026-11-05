"""Tests for pipeline exporters and baseline graph action model matching."""
import pytest
from pathlib import Path
import json
from rladpath.pipeline import run
import argparse

ROOT = Path(__file__).resolve().parents[1]


def test_pipeline_exports_nodes_edges_and_conversion_report(tmp_path):
    args = argparse.Namespace(
        command='build',
        dataset_config='configs/datasets/a3_baseline.yaml',
        dataset_dir=None,
        scenario_file=None,
        output_dir=str(tmp_path),
        reward_profile='R1',
        risk_config=None,
        checkpoint_every=100,
        neo4j_bundle=None,
        neo4j_url='http://127.0.0.1:7474',
        neo4j_user='neo4j',
        neo4j_database='neo4j',
        seed=42,
        episodes=1,
        max_steps=10,
        alpha=0.1,
        gamma=0.9,
        epsilon_start=1.0,
        epsilon_min=0.05,
        epsilon_decay=0.995,
        model_file=None,
        seeds=[42],
        cost_config=None,
        max_states=200,
        planner_seconds=2,
        training_seconds=2,
        max_paths=10,
        remediation_limit=1,
        path_methods=['dijkstra']
    )
    run(args, ROOT)

    # Locate the output directory under tmp_path
    subdirs = [p for p in tmp_path.glob('*/*/*/*') if p.is_dir()]
    out = subdirs[0]

    # Check exported files exist
    assert (out / 'nodes.json').exists()
    assert (out / 'edges.json').exists()
    assert (out / 'conversion_report.json').exists()
    assert (out / 'graph_summary.json').exists()

    nodes = json.loads((out / 'nodes.json').read_text(encoding='utf-8'))
    assert 'items' in nodes
    assert isinstance(nodes['items'], list)
    assert len(nodes['items']) > 0
    assert 'is_virtual' in nodes['items'][0]

    edges = json.loads((out / 'edges.json').read_text(encoding='utf-8'))
    assert 'items' in edges
    assert isinstance(edges['items'], list)

    report = json.loads((out / 'conversion_report.json').read_text(encoding='utf-8'))
    assert 'supported_relations' in report
    assert 'unsupported_or_omitted_relations' in report

    summary = json.loads((out / 'graph_summary.json').read_text(encoding='utf-8'))
    assert 'data_nodes' in summary
    assert 'virtual_nodes' in summary
    assert 'action_types' in summary
