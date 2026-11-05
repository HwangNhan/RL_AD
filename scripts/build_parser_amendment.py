"""Create the approved, metadata-only amendment once; never rewrite earlier amendments."""
import sys
from pathlib import Path
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from rladpath.amendments import manifest_hash, sha256_file


def main():
    source = 'src/rladpath/api/intake.py'
    prior = ROOT / 'configs/amendments/A1_reliability_v1'
    row = next(r for r in yaml.safe_load((prior / 'amendment.yaml').read_text())['files'] if r['path'] == source)
    baseline = ROOT / 'outputs/manual_parser_stabilization/20261027_implementation/intake_before.py'
    original = prior / row['legacy_copy']
    assert sha256_file(original) == row['old_sha256']
    assert sha256_file(baseline) == row['new_sha256']
    # Byte comparison after undoing exactly the approved metadata patch (line endings normalized only here).
    before = baseline.read_text(encoding='utf-8')
    after = (ROOT / source).read_text(encoding='utf-8')
    assert after == before.replace('from rladpath.data.collector_metadata import collector_metadata\n',
        'from rladpath.data.collector_metadata import collector_metadata\nfrom rladpath.graph_cache import PARSER_VERSION\n').replace(
        "'parserVersion': 'sharphound-loader-v1'", "'parserVersion': PARSER_VERSION")
    target = ROOT / 'configs/amendments/A1_parser_version_v1'
    target.mkdir()  # fail rather than overwrite
    for relative, data in ((row['legacy_copy'], original.read_bytes()), ('patch_baseline/' + source, baseline.read_bytes())):
        path = target / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    manifest = {'id': target.name, 'kind': 'metadata_amendment', 'scientific_change': False,
        'supersedes_for_these_files': 'A1_reliability_v1',
        'statement': 'New uploads record the shared parser version. Historical metadata, locked configs, algorithms and earlier amendments are unchanged.',
        'files': [{'path': source, 'old_sha256': row['old_sha256'], 'new_sha256': sha256_file(ROOT / source),
                   'legacy_copy': row['legacy_copy'], 'locked_in': row['locked_in'],
                   'patch_baseline': 'patch_baseline/' + source, 'patch_baseline_sha256': sha256_file(baseline)}]}
    manifest['manifest_sha256'] = manifest_hash(manifest)
    (target / 'amendment.yaml').write_text(yaml.safe_dump(manifest, sort_keys=False), encoding='utf-8')
    print(manifest['manifest_sha256'])


if __name__ == '__main__':
    main()
