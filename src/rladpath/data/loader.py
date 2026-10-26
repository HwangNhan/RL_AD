"""Read-only SharpHound import. Sites are validated but not modeled in A1."""
import json
from pathlib import Path
from rladpath.data.manifest import verify_manifest
from rladpath.data.schema import validate_dataset_schema

REQUIRED_TYPES = ['users', 'groups', 'computers', 'domains', 'gpos', 'ous', 'containers']
OPTIONAL_TYPES = ['sites', 'siteservers']


from rladpath.domain.objects import LoadedDataset


def load_dataset(dataset_dir, manifest_path=None):
    valid, message = verify_manifest(dataset_dir, manifest_path)
    if not valid:
        raise ValueError(f'Dataset {dataset_dir}: {message}')
    loaded = LoadedDataset()
    all_data = LoadedDataset()
    for obj_type in REQUIRED_TYPES + OPTIONAL_TYPES:
        matches = sorted(Path(dataset_dir).glob(f'*_{obj_type}.json'))
        if not matches and obj_type in OPTIONAL_TYPES:
            continue
        if len(matches) != 1:
            raise ValueError(f'{dataset_dir}: expected one file for {obj_type}, found {len(matches)}')
        path = matches[0]
        try:
            document = json.loads(path.read_text(encoding='utf-8-sig'))
        except (ValueError, OSError) as exc:
            raise ValueError(f'{path}: invalid JSON: {exc}') from exc
        if not isinstance(document, dict) or not isinstance(document.get('data'), list):
            raise ValueError(f'{path}: data must exist and be a list')
        all_data[obj_type] = document['data']
        all_data.sources[obj_type] = str(path)
        loaded.validated_counts[obj_type] = len(document['data'])
        if obj_type in REQUIRED_TYPES:
            loaded[obj_type] = document['data']
            loaded.sources[obj_type] = str(path)
    validate_dataset_schema(all_data)
    return loaded
