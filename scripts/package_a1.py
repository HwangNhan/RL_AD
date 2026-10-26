"""Build a reviewable source/data ZIP while excluding generated caches and outputs."""
import argparse
from datetime import datetime, timezone
from pathlib import Path
import uuid
import zipfile
import json
import os
from copy import deepcopy

EXCLUDED = {'__pycache__', '.pytest_cache', '.pytest_tmp', '.pytest_temp', '.venv', 'venv', 'scratch',
            'outputs', '.git', 'node_modules', 'dist', '.runtime'}
EXCLUDED_SUFFIXES = {'.pyc', '.pyo', '.tsbuildinfo', '.zip'}


def excluded_tree(parts):
    return any(part in EXCLUDED or part.startswith(('.pytest_', '.refactor_', '.snapshot-staging-')) for part in parts)


def excluded_file(relative):
    # Original SharpHound archives are input data, not generated release ZIPs.
    if relative.suffix.lower() == '.zip' and relative.parts[0] in ('raw', 'datasets'):
        return False
    return relative.suffix.lower() in EXCLUDED_SUFFIXES


def public_export(root):
    """Public builds contain only the existing synthetic fixture, never lab records."""
    document = json.loads((root / 'frontend/public/data/a1_results.json').read_text(encoding='utf-8'))
    toy = next((deepcopy(run) for run in document['runs']
                if run['id'] == 'TOYGRAPH' and run.get('fixture') is True), None)
    if toy is None:
        raise ValueError('Public demo requires an exported ToyGraph fixture')
    ids = {node['id']: f'toy-node-{index}' for index, node in enumerate(toy['graph']['nodes'])}
    action_ids = {action['id']: f'toy-action-{index}' for index, action in enumerate(toy['actions'])}
    def scrub(value):
        if isinstance(value, dict):
            return {key: scrub(item) for key, item in value.items()}
        if isinstance(value, list):
            return [scrub(item) for item in value]
        if isinstance(value,str):
            # Research ranking IDs also embed object/action IDs in composite strings.
            for original,replacement in sorted({**ids,**action_ids}.items(),key=lambda item:-len(item[0])):
                value=value.replace(original,replacement)
        return value
    toy = scrub(toy)
    toy['artifact_dir'] = 'Synthetic ToyGraph export'
    toy['provenance'] = {'source_type': 'ToyGraph', 'role': 'synthetic_fixture', 'manifest_verified': True}
    toy['metadata']['provenance'] = toy['provenance']
    return {**document, 'runs': [toy], 'missing': [], 'source': 'Public synthetic ToyGraph demo only'}


def public_source(relative):
    # An allowlist excludes lab configuration, docs, screenshots, legacy and raw data.
    parts = relative.parts
    return (parts[:2] == ('frontend', 'src')
            or (len(parts) == 2 and parts[0] == 'frontend'
                and relative.name in {'package.json', 'package-lock.json', 'index.html',
                                      'vite.config.ts', 'vitest.config.ts', 'tailwind.config.ts',
                                      'postcss.config.js', 'eslint.config.js', 'tsconfig.json',
                                      'tsconfig.app.json', 'tsconfig.node.json'}))


def source_files(root):
    """Prune generated trees before traversal (including locked Windows caches)."""
    for directory, folders, files in os.walk(root):
        folders[:] = sorted(folder for folder in folders if not excluded_tree((folder,)))
        for filename in sorted(files):
            yield Path(directory) / filename


def package(root, destination, mode='internal-research'):
    root, destination = Path(root).resolve(), Path(destination).resolve()
    if destination.suffix.lower() != '.zip':
        raise ValueError('Package destination must be a .zip file')
    if mode not in ('internal-research', 'public-demo'):
        raise ValueError('Unsupported package mode')
    demo = public_export(root) if mode == 'public-demo' else None
    destination.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(destination, 'x', zipfile.ZIP_DEFLATED) as archive:
        for path in source_files(root):
            relative = path.relative_to(root)
            if (path.is_file() and not excluded_tree(relative.parts)
                    and not excluded_file(relative) and path.resolve() != destination
                    and (mode == 'internal-research' or public_source(relative))):
                archive.write(path, str(relative))
        if demo:
            archive.writestr('frontend/public/data/a1_results.json', json.dumps(demo, ensure_ascii=False))
            archive.writestr('frontend/public/data/dataset_results.json', json.dumps(demo, ensure_ascii=False))
            archive.writestr('README.md', '# Public synthetic demo\n\nOnly ToyGraph is included. No AD lab data.\n\ncd frontend\nnpm ci\nnpm run dev\n')
    with zipfile.ZipFile(destination) as archive:
        assert not any(excluded_tree(Path(name).parts)
                       or excluded_file(Path(name)) for name in archive.namelist())
    return destination


def main():
    root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description='Package A1 sources and preserved data; no caches/outputs')
    parser.add_argument('--output')
    parser.add_argument('--mode', choices=['internal-research', 'public-demo'], default='internal-research')
    args = parser.parse_args()
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    destination = args.output or root / 'outputs/releases' / f'RL-ADPath-A1_{stamp}_{uuid.uuid4().hex[:8]}.zip'
    print(f'Package ({args.mode}): {package(root, destination, args.mode)}')


if __name__ == '__main__':
    main()
