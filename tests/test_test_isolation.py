"""GD7 finding: the test suite must not write derived reports into the real outputs tree.

Tests that read a dataset summary build its data-quality report; before this guard they stored it under outputs/data_quality of
the working tree. The directory is now overridable and the test configuration points it at a throw-away location.
"""
import os
from pathlib import Path

from rladpath.api import service

ROOT = Path(__file__).resolve().parents[1]


def test_the_suite_never_writes_quality_reports_into_the_real_outputs_tree():
    directory = Path(service.DATA_QUALITY_DIR).resolve()
    assert directory != (ROOT / 'outputs/data_quality').resolve()
    assert ROOT.resolve() not in directory.parents


def test_the_directory_is_overridable_by_environment_and_defaults_to_outputs():
    assert os.environ.get('RLADPATH_DATA_QUALITY_DIR')
    source = (ROOT / 'src/rladpath/api/service.py').read_text(encoding='utf-8')
    assert "RLADPATH_DATA_QUALITY_DIR" in source and "outputs/data_quality" in source
