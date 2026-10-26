from synthetic_inputs import make_inputs
"""Compatibility and state isolation for the first extraction phase."""
from pathlib import Path
from types import SimpleNamespace


def test_loader_compatibility_and_independent_metadata():
    from rladpath.data.loader import load_dataset, LoadedDataset
    from rladpath.data.dataset_loader import load_dataset as old_load, LoadedDataset as old_type
    from rladpath.domain.objects import LoadedDataset as domain_type
    assert old_load is load_dataset
    assert old_type is domain_type is LoadedDataset
    first, second = LoadedDataset(), LoadedDataset()
    first.sources['users'] = 'one'
    first.validated_counts['users'] = 1
    assert second.sources == {} and second.validated_counts == {}


def test_schema_and_integrity_compatibility(tmp_path):
    from rladpath.data.schema import validate_dataset_schema
    from rladpath.data.validator import validate_dataset_schema as old_validate
    from rladpath.data.integrity import compute_sha256
    from rladpath.data.manifest import compute_sha256 as old_hash
    assert old_validate is validate_dataset_schema
    assert old_hash is compute_sha256
    path = tmp_path/'bytes.bin'
    path.write_bytes(b'abc')
    assert compute_sha256(path) == 'ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad'


def test_config_compatibility_and_root_resolution(tmp_path, monkeypatch):
    from rladpath.data.dataset_config import config_for
    from rladpath.pipeline import config_for as old_config
    assert old_config is config_for
    root = tmp_path/'generated'
    make_inputs(root)
    args = SimpleNamespace(dataset_config=str(root/'configs/datasets/toy.yaml'), output_dir=None)
    monkeypatch.chdir(tmp_path)
    config = config_for(args, root)
    assert config['dataset_dir'].is_absolute()
    assert config['dataset_dir'].is_relative_to(root/'datasets')
