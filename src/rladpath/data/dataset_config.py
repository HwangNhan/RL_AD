"""Existing dataset configuration contract, extracted without policy changes."""
from pathlib import Path
from rladpath.paths import resolve_path
import yaml
from rladpath.data.manifest import read_manifest, resolve_manifest
from rladpath.domain.identifiers import artifact_id

SUPPORTED_STAGES = {'A1', 'ToyGraph', 'A3', 'AD_SNAPSHOT'}
LEGACY_ACTION_MODEL = 'a1-capabilities-v2'
A3_ACTION_MODEL = 'a3-capabilities-v2'

SUPPORTED_ACTION_MODELS = {
    'A1': {'a1-capabilities-v2'},
    'ToyGraph': {'a1-capabilities-v2'},
    'A3': {'a3-capabilities-v2'},
    'AD_SNAPSHOT': {'a3-capabilities-v2'},
}


def validate_config(config, root):
    """Shared admission policy; an A3 label never implies reviewed evidence."""
    root = Path(root).resolve()
    config = dict(config)
    for field in ('dataset_id', 'stage', 'dataset_dir', 'manifest', 'output_dir'):
        if not isinstance(config.get(field), (str, Path)) or not str(config[field]).strip():
            raise ValueError(f'Dataset config missing {field}')
    stage = config['stage']
    if stage not in SUPPORTED_STAGES:
        raise ValueError('Unsupported dataset stage; expected A1, ToyGraph, A3 or AD_SNAPSHOT')
    artifact_id(config['dataset_id'])
    if config.get('status') == 'placeholder_unreviewed':
        raise ValueError('Dataset template is not a collected snapshot')
    is_a3 = stage in ('A3', 'AD_SNAPSHOT')
    default_version = A3_ACTION_MODEL if is_a3 else LEGACY_ACTION_MODEL
    version = config.get('action_model_version', default_version)
    if version == 'a3-domain-auth-v1':
        raise ValueError(
            "Action model 'a3-domain-auth-v1' is deprecated and unsupported for active A3 pipelines; "
            "upgrade to 'a3-capabilities-v2' and retrain."
        )
    supported_for_stage = SUPPORTED_ACTION_MODELS.get(stage, set())
    if version not in supported_for_stage:
        raise ValueError(
            f"Action model version '{version}' is unsupported for stage '{stage}'; "
            f"expected one of {sorted(supported_for_stage)}"
        )
    config['action_model_version'] = version
    for field in ('dataset_dir', 'manifest', 'baseline_dir', 'output_dir', 'upload_record'):
        if config.get(field): config[field] = resolve_path(root, config[field])
    manifest = read_manifest(config['manifest'])
    if is_a3 or config['manifest'].suffix.lower() in ('.yaml','.yml'):
        if manifest.get('dataset_id')!=config['dataset_id'] or manifest.get('stage')!=config['stage']:
            raise ValueError('Dataset config/manifest identity mismatch')
    return config


def load_dataset_config(path, root):
    return validate_config(read_yaml(Path(root)/path), root)

def read_yaml(path):
    data = yaml.safe_load(Path(path).read_text(encoding='utf-8-sig'))
    if not isinstance(data, dict):
        raise ValueError(f'{path}: expected YAML mapping')
    return data


def config_for(args, root):
    if args.dataset_config:
        config = load_dataset_config(args.dataset_config, root)
    else:
        directory = Path(args.dataset_dir).resolve()
        manifest_path = resolve_manifest(directory)
        manifest = read_manifest(manifest_path)
        matches = []
        for path in (root / 'configs/datasets').glob('*.yaml'):
            candidate = read_yaml(path)
            if (root / candidate['dataset_dir']).resolve() == directory:
                matches.append(candidate)
        if len(matches) == 1:
            config = dict(matches[0])
            for field in ('dataset_dir', 'manifest', 'baseline_dir', 'output_dir', 'upload_record'):
                if config.get(field):
                    config[field] = resolve_path(root, config[field])
        elif manifest.get('stage') in SUPPORTED_STAGES and manifest.get('dataset_id'):
            config = {'dataset_dir': directory, 'manifest': manifest_path,
                      'dataset_id': manifest['dataset_id'], 'stage': manifest['stage'],
                      'output_dir': root / 'outputs' / manifest['stage']}
        else:
            raise ValueError('Cannot establish dataset identity; supply --dataset-config')
    config = validate_config(config, root)
    if args.output_dir:
        config['output_dir'] = Path(args.output_dir).resolve()
    output = Path(config['output_dir']).resolve()
    protected = [root / 'datasets', root / 'raw', Path(config['dataset_dir']),
                 Path(config['manifest']).parent]
    for directory in protected:
        directory = directory.resolve()
        if output == directory or directory in output.parents:
            raise ValueError(f'Output destination is inside protected input: {output}')
    return config
