"""Read-only audit of a local ADSynth checkout and its generated JSON files.

Never modifies the ADSynth tree and never copies it. Writes ADSYNTH_AUDIT.md and a JSON receipt under
outputs/adsynth_generation_audit/<run_id>/.
"""
import argparse
import collections
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SOURCE = Path(r'C:\Users\NguyenNhan\Downloads\ADSynth-main\ADSynth-main')
WANTED = ['2026-10-23_14-13-33-683.json', '2026-10-23_14-14-25-886.json',
          '2026-10-23_16-52-53-078.json', '2026-10-23_16-53-00-536.json']
EXCLUDED_DIRS = {'__pycache__', '.git', 'generated_datasets', 'tests', 'docs', '.github'}
GENERATION_SUFFIXES = {'.py', '.json', '.txt', '.pkl'}  # data/*.pkl are the name pools read at start-up
ALREADY_REGISTERED = {'2026-10-23_14-13-33-683.json': 'UP_efa823a54f6f4e44',
                      '2026-10-23_14-14-25-886.json': 'UP_8124cd85d630496b'}


def sha256(path):
    digest = hashlib.sha256()
    with open(path, 'rb') as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b''):
            digest.update(chunk)
    return digest.hexdigest()


def generation_files(source):
    rows = []
    for path in sorted(source.rglob('*')):
        relative = path.relative_to(source)
        if not path.is_file() or set(relative.parts[:-1]) & EXCLUDED_DIRS or path.suffix not in GENERATION_SUFFIXES:
            continue
        rows.append({'path': relative.as_posix(), 'bytes': path.stat().st_size, 'sha256': sha256(path)})
    return rows


def git_state(source):
    if not (source / '.git').exists():
        return {'present': False}
    run = lambda *a: subprocess.run(['git', '-C', str(source), *a], capture_output=True, text=True).stdout.strip()
    return {'present': True, 'commit': run('rev-parse', 'HEAD'), 'remote': run('remote', '-v'),
            'status': run('status', '--porcelain')}


def seed_handling(source):
    code = (source / 'adsynth/ADSynth.py').read_text(encoding='utf-8', errors='replace').splitlines()
    hooks = [f'ADSynth.py:{i + 1}: {line.strip()}' for i, line in enumerate(code)
             if re.search(r'seed_number|random\.seed|seed_val', line)][:8]
    presets = {}
    for path in sorted((source / 'adsynth/experiment_params').glob('*.json')):
        presets[path.name] = json.loads(path.read_text(encoding='utf-8')).get('seed')
    return {'classic_generate_seeds_global_random': any('random.seed' in h for h in hooks), 'hooks': hooks,
            'preset_seed_values': presets,
            'nondeterministic_sources': ['uuid.uuid4() for GPO/OU/container object ids',
                                         'wall-clock time for pwdlastset/lastlogon', 'output file name timestamp']}


def graph_info(path):
    nodes, rels = {}, []
    for line in path.read_text(encoding='utf-8').splitlines():
        record = json.loads(line)
        (nodes.__setitem__(record['id'], record) if record['type'] == 'node' else rels.append(record))

    def name(i):
        return (tuple(sorted(nodes[i]['labels'])), nodes[i]['properties'].get('name'))

    topology = sorted((str(name(r['start']['id'])), r['label'], str(name(r['end']['id']))) for r in rels)
    digest = hashlib.sha256(json.dumps([sorted(str(name(i)) for i in nodes), topology]).encode()).hexdigest()
    return {'nodes': len(nodes), 'relationships': len(rels),
            'labels': dict(collections.Counter(l for n in nodes.values() for l in n['labels'] if l != 'Base')),
            'highvalue_nodes': sum(bool(n['properties'].get('highvalue')) for n in nodes.values()),
            'domain_sid': next(n['properties']['objectid'] for n in nodes.values() if 'Domain' in n['labels']),
            'names': sorted(str(name(i)) for i in nodes), 'topology_sha256': digest}


def find_json(source, name):
    return sorted(source.rglob(name))


def upstream_comparison(source, archive):
    """Byte comparison with a downloaded upstream archive (read, never executed)."""
    import zipfile
    with zipfile.ZipFile(archive) as z:
        comment = z.comment.decode('utf-8', 'replace').strip()
        upstream = {i.filename.split('/', 1)[1]: hashlib.sha256(z.read(i)).hexdigest()
                    for i in z.infolist() if not i.is_dir()}
    skip = {'__pycache__', '.git', 'generated_datasets'}
    local = {p.relative_to(source).as_posix(): sha256(p) for p in source.rglob('*')
             if p.is_file() and not (set(p.relative_to(source).parts) & skip)}
    return {'archive': str(archive), 'archive_sha256': sha256(archive), 'zip_comment_commit': comment,
            'upstream_files': len(upstream), 'local_files': len(local),
            'identical_files': sum(upstream.get(k) == v for k, v in local.items()),
            'different_files': sorted(k for k, v in local.items() if k in upstream and upstream[k] != v),
            'only_local': sorted(set(local) - set(upstream)), 'only_upstream': sorted(set(upstream) - set(local))}


def audit(source, archive=None):
    files = generation_files(source)
    fingerprint = hashlib.sha256('\n'.join(f"{f['path']}:{f['sha256']}" for f in files).encode()).hexdigest()
    mtimes = collections.Counter(datetime.fromtimestamp((source / f['path']).stat().st_mtime).strftime('%Y-%m-%d %H:%M')
                                 for f in files)
    git = git_state(source)
    about = (source / 'adsynth/helpers/about.py').read_text(encoding='utf-8')
    citation = (source / 'CITATION.cff').read_text(encoding='utf-8')
    versions = {'about.py': re.search(r'SW_VERSION = "([^"]+)"', about).group(1),
                'CITATION.cff': re.search(r'^version: (\S+)', citation, re.M).group(1)}
    reasons = []
    if not git['present']:
        reasons.append('no .git directory: no commit or remote to compare against')
    if versions['about.py'] != versions['CITATION.cff']:
        reasons.append(f"version strings disagree ({versions})")
    upstream = upstream_comparison(source, archive) if archive else None
    status = 'unknown'
    if upstream is None:
        reasons.append('no upstream archive supplied, so stock equality cannot be verified')
    elif (upstream['identical_files'] == upstream['local_files'] == upstream['upstream_files']
          and not (upstream['different_files'] or upstream['only_local'] or upstream['only_upstream'])):
        status = 'stock_verified'
        reasons.append('every file is byte-identical to the downloaded upstream main archive '
                       f"(commit from zip comment: {upstream['zip_comment_commit'] or 'not recorded'}); "
                       'the mismatch between about.py and CITATION.cff is upstream\'s own')
    else:
        status = 'locally_modified'
    found, infos = [], {}
    for name in WANTED:
        paths = find_json(source, name)
        for path in paths:
            info = graph_info(path)
            infos[name] = info
            found.append({'file': name, 'full_path': str(path), 'bytes': path.stat().st_size, 'sha256': sha256(path),
                          'modified_local': datetime.fromtimestamp(path.stat().st_mtime).isoformat(),
                          'generator_metadata_in_file': False,
                          **{k: v for k, v in info.items() if k != 'names'},
                          'registered_as': ALREADY_REGISTERED.get(name)})
        if not paths:
            found.append({'file': name, 'full_path': None})
    topo = {n: i['topology_sha256'] for n, i in infos.items()}
    duplicates = {}
    for name, digest in topo.items():
        twins = [other for other, d in topo.items() if d == digest and other != name]
        if twins:
            duplicates[name] = sorted(twins)
    shared = {}
    if WANTED[0] in infos and WANTED[1] in infos:
        a, b = set(infos[WANTED[0]]['names']), set(infos[WANTED[1]]['names'])
        shared = {'registered_train_dev_vs_holdout_shared_node_names': len(a & b), 'of': len(a)}
    return {'source_path': str(source), 'source_fingerprint_sha256': fingerprint, 'git': git,
            'upstream_comparison': upstream,
            'provenance_status': status, 'provenance_reasons': reasons, 'versions': versions,
            'file_mtime_minutes': dict(mtimes), 'generation_files': files,
            'generator_commands': {
                'interactive': 'python -m adsynth  ->  setparams <params.json>  ->  generate',
                'scripted_wrapper': 'scripts/generate_adsynth_candidate.py (A1) drives MainMenu.do_setparams/do_generate '
                                    'with cwd outside the ADSynth tree; no ADSynth file is edited',
                'batch_run_py': 'run.py builds the hybrid pipeline skeleton only (empty graph in this checkout); '
                                'not used'},
            'seed_handling': seed_handling(source), 'json_files': found, 'duplicate_topology': duplicates,
            'correlation': shared}


def markdown(report, run_id):
    lines = [f'# ADSynth audit {run_id}', '', f"- Source: `{report['source_path']}`",
             f"- Source fingerprint (sha256 over generation files): `{report['source_fingerprint_sha256']}`",
             f"- Git: {report['git']}", f"- Upstream comparison: {report['upstream_comparison']}",
             f"- Provenance status: **{report['provenance_status']}**", '']
    lines += ['## Provenance reasons'] + [f'- {r}' for r in report['provenance_reasons']]
    lines += ['', '## Seed handling',
              f"- Classic `generate` seeds Python's global `random`: {report['seed_handling']['classic_generate_seeds_global_random']}"]
    lines += [f'  - {h}' for h in report['seed_handling']['hooks']]
    lines += [f"- Preset seed values: {sorted(set(map(str, report['seed_handling']['preset_seed_values'].values())))}",
              '- Not seed-controlled: ' + '; '.join(report['seed_handling']['nondeterministic_sources']), '',
              '## Generator commands'] + [f'- {k}: {v}' for k, v in report['generator_commands'].items()]
    lines += ['', '## Generated JSON files', '', '| File | Bytes | SHA-256 | Nodes | Rels | Registered | Topology SHA-256 |',
              '|---|---:|---|---:|---:|---|---|']
    for f in report['json_files']:
        if f['full_path'] is None:
            lines.append(f"| {f['file']} | not found | | | | | |")
        else:
            lines.append(f"| {f['file']} | {f['bytes']} | `{f['sha256']}` | {f['nodes']} | {f['relationships']} | "
                         f"{f['registered_as'] or '-'} | `{f['topology_sha256'][:16]}…` |")
    lines += ['', '## Duplicate topology (same node names and name-level edges)']
    lines += [f'- {k} duplicates {v}' for k, v in report['duplicate_topology'].items()] or ['- none']
    lines += ['', f"## Cross-graph correlation", f"- {report['correlation']}", '',
              f"## Generation files ({len(report['generation_files'])})", '',
              '| File | Bytes | SHA-256 |', '|---|---:|---|']
    lines += [f"| {f['path']} | {f['bytes']} | `{f['sha256']}` |" for f in report['generation_files']]
    return '\n'.join(lines) + '\n'


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument('--source', type=Path, default=DEFAULT_SOURCE)
    parser.add_argument('--upstream-zip', type=Path, default=None,
                        help='downloaded upstream archive to compare byte for byte (read only)')
    args = parser.parse_args(argv)
    run_id = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    out = ROOT / 'outputs/adsynth_generation_audit' / run_id
    out.mkdir(parents=True)
    report = audit(args.source, args.upstream_zip)
    (out / 'adsynth_audit.json').write_text(json.dumps(report, indent=2, sort_keys=True), encoding='utf-8')
    (out / 'ADSYNTH_AUDIT.md').write_text(markdown(report, run_id), encoding='utf-8')
    print(json.dumps({k: report[k] for k in ('provenance_status', 'provenance_reasons', 'upstream_comparison',
                                              'source_fingerprint_sha256', 'correlation')}, indent=2))
    print(out)


if __name__ == '__main__':
    main()
