"""Close an ADSynth registration: store the converter report in the upload and prove it reloads.

Re-runs the converter from the raw ADSynth file, requires the output ZIP to be
byte-identical to the registered source ZIP, stores the converter report beside the
import report, then rebuilds the graph from the registered ZIP in a temp directory and
compares graph/action-catalog fingerprints with the registered build.
"""
import argparse
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))

from rladpath.data.snapshot_importer import import_snapshot, ImportLimits  # noqa: E402

FINGERPRINT_FILES = ('nodes.json', 'edges.json', 'action_catalog.json', 'graph_summary.json')


def sha256(path):
    digest = hashlib.sha256()
    with open(path, 'rb') as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b''):
            digest.update(chunk)
    return digest.hexdigest()


def member_hashes(path):
    """ZIP member timestamps follow the conversion time, so compare member content."""
    with zipfile.ZipFile(path) as archive:
        return {name: hashlib.sha256(archive.read(name)).hexdigest() for name in archive.namelist()}


def close(dataset_id, raw):
    upload = ROOT / 'outputs/uploads' / dataset_id
    zips = list((upload / 'snapshot/source').glob('*.zip'))
    if len(zips) != 1:
        raise SystemExit(f'{dataset_id}: expected exactly one registered source ZIP')
    registered_zip = zips[0]
    manifest = yaml.safe_load((upload / 'snapshot/manifest.yaml').read_text(encoding='utf-8'))
    provenance = manifest['provenance']
    raw_sha = sha256(raw)
    if (provenance['source_type'], provenance['empirical'], provenance['source_sha256']) != (
            'synthetic_adsynth', False, raw_sha):
        raise SystemExit(f'{dataset_id}: manifest provenance does not match raw JSONL')

    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        rebuilt_zip, report_path = tmp / registered_zip.name, tmp / 'conversion_report.json'
        subprocess.run([sys.executable, str(ROOT / 'scripts/convert_adsynth_to_sharphound.py'),
                        '-i', str(raw), '-o', str(rebuilt_zip), '--report', str(report_path)],
                       check=True, capture_output=True, cwd=ROOT)
        if sha256(rebuilt_zip) != sha256(registered_zip):
            raise SystemExit(f'{dataset_id}: deterministic converter output differs from registered ZIP')
        report = json.loads(report_path.read_text(encoding='utf-8'))
        if report['source_sha256'] != raw_sha:
            raise SystemExit(f'{dataset_id}: converter report hash does not match raw JSONL')
        report['source_path'] = raw.relative_to(ROOT).as_posix()
        report['output_zip'] = registered_zip.relative_to(ROOT).as_posix()
        stored = upload / 'conversion/adsynth_conversion_report.json'
        stored.parent.mkdir(exist_ok=True)
        stored.write_text(json.dumps(report, indent=2, sort_keys=True), encoding='utf-8')

        staging = tmp / 'reload'
        staging.mkdir()
        import_snapshot(registered_zip, staging / 'snapshot', stage='AD_SNAPSHOT',
                        snapshot_role='standalone', dataset_id=dataset_id, limits=ImportLimits())
        config = yaml.safe_load((ROOT / f'configs/datasets/{dataset_id}.yaml').read_text(encoding='utf-8'))
        config.update(dataset_dir=str(staging / 'snapshot/json'), manifest=str(staging / 'snapshot/manifest.yaml'),
                      output_dir=str(staging / 'build'), upload_record=str(upload / 'upload.json'))
        build_config = staging / 'build.yaml'
        build_config.write_text(yaml.safe_dump(config), encoding='utf-8')
        subprocess.run([sys.executable, str(ROOT / 'run_pipeline.py'), 'build', '--dataset-config',
                        str(build_config), '--exact-output-dir'], check=True, capture_output=True, cwd=ROOT,
                       env={**os.environ, 'RLADPATH_DATA_ROOT': str(ROOT)})
        rebuilt = next((staging / 'build').rglob('graph_summary.json')).parent
        fingerprints = {}
        for name in FINGERPRINT_FILES:
            before, after = sha256(upload / 'build' / name), sha256(rebuilt / name)
            fingerprints[name] = {'registered_sha256': before, 'reloaded_sha256': after, 'equal': before == after}

    receipt = {
        'dataset_id': dataset_id,
        'raw_jsonl': raw.relative_to(ROOT).as_posix(),
        'raw_jsonl_sha256': raw_sha,
        'registered_source_zip': registered_zip.relative_to(ROOT).as_posix(),
        'registered_source_zip_sha256': sha256(registered_zip),
        'converter_report': stored.relative_to(ROOT).as_posix(),
        'converter_report_sha256': sha256(stored),
        'source_type': provenance['source_type'],
        'empirical': provenance['empirical'],
        'supported_relations': json.loads((upload / 'build/conversion_report.json').read_text(
            encoding='utf-8'))['supported_relations'],
        'converter_unsupported_relations': report['unsupported_relations'],
        'reload_fingerprints': fingerprints,
        'reload_equivalent': all(item['equal'] for item in fingerprints.values()),
    }
    (upload / 'conversion/registration_closure.json').write_text(
        json.dumps(receipt, indent=2, sort_keys=True), encoding='utf-8')
    return receipt


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--dataset', action='append', nargs=2, metavar=('DATASET_ID', 'RAW_JSONL'), required=True)
    args = parser.parse_args()
    ok = True
    for dataset_id, raw in args.dataset:
        receipt = close(dataset_id, (ROOT / raw).resolve())
        ok &= receipt['reload_equivalent']
        print(dataset_id, 'reload_equivalent=' + str(receipt['reload_equivalent']),
              {k: v['equal'] for k, v in receipt['reload_fingerprints'].items()})
    sys.exit(0 if ok else 1)


if __name__ == '__main__':
    main()
