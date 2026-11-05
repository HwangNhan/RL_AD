"""Explicit current-workspace profile; historical assertions remain in their original files."""
import os
import tempfile
import sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
HISTORICAL_MODULES={
    'test_a1_datasets.py','test_a1_semantic.py','test_attack_path_env.py','test_baseline_golden.py',
    'test_cli_integration.py','test_kap_dataset.py','test_graph_semantic_diff.py',
    'test_enterprise_integration.py','test_generalized_snapshot_intake.py','test_api_research.py',
    'test_a3_pipeline_and_exporters.py','test_ui_export.py','test_hygiene_ui_quality.py',
    'test_package_modes.py','test_experiment_readiness.py',
}
HISTORICAL_CASES={'tests/test_snapshot_importer.py::test_existing_a1_zip_is_read_only_and_loader_compatible'}
# The final grounded-v2 path only. Run with: python scripts/run_grounded_release_tests.py
GROUNDED_RELEASE_MODULES={
    'test_grounded_release_integrity.py','test_grounded_release_portability.py','test_grounded_release_flow.py','test_grounded_release_line_endings.py',
    'test_grounded_v2_integration.py','test_reward_grounded_v2.py','test_grounded_transition_v2.py',
    'test_grounded_policy_fairness_v2.py','test_grounded_telemetry_v2.py','test_traditional_baselines_v1.py',
    'test_choke_ranking_v1.py','test_choke_ranking_advantage_v1.py',
}


def pytest_addoption(parser):
    parser.addoption('--profile',choices=['workspace','all'],default='workspace',
                     help='workspace: current A3 and algorithm/fixture tests; all: requires historical data/configs')


def pytest_configure(config):
    # Derived data-quality reports must not land in the real outputs tree while tests read dataset summaries.
    os.environ.setdefault('RLADPATH_DATA_QUALITY_DIR',tempfile.mkdtemp(prefix='rladpath-data-quality-'))
    os.environ.setdefault('RLADPATH_RECOVER_ON_STARTUP','0')  # app startup must not rewrite real run directories
    config.addinivalue_line('markers','grounded_release: active grounded-v2 release path (scripts/run_grounded_release_tests.py)')
    (ROOT/'.runtime').mkdir(exist_ok=True)
    sys.pycache_prefix=str(ROOT/'.runtime/pycache')


def pytest_ignore_collect(collection_path,config):
    return config.getoption('--profile')=='workspace' and collection_path.name in HISTORICAL_MODULES


def pytest_collection_modifyitems(config,items):
    import pytest
    for item in items:
        if item.path.name in GROUNDED_RELEASE_MODULES:item.add_marker(pytest.mark.grounded_release)
    if config.getoption('--profile')!='workspace':return
    legacy=[item for item in items if item.nodeid in HISTORICAL_CASES]
    if legacy:
        items[:]=[item for item in items if item not in legacy]
        config.hook.pytest_deselected(items=legacy)


def pytest_terminal_summary(terminalreporter,config):
    if config.getoption('--profile')=='workspace':
        terminalreporter.write_line(f'Workspace profile: {len(HISTORICAL_MODULES)} historical-data/config modules + {len(HISTORICAL_CASES)} cases delegated to external archive regression; not counted as passed.')
        terminalreporter.write_line('Run: python scripts/run_legacy_regression.py --output-dir PATH_OUTSIDE_REPOSITORY')
