"""Import KAP by verified byte copies; source collections are always read-only."""
import argparse
import csv
import hashlib
import io
import json
from pathlib import Path, PurePosixPath
import re
import shutil
import sys
import tempfile
import zipfile

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from rladpath.data.dataset_loader import REQUIRED_TYPES, OPTIONAL_TYPES
from rladpath.data.validator import validate_dataset_schema
from rladpath.graph.capability_graph import build_multigraph
from rladpath.actions.action_model import build_action_candidates
from rladpath.scenarios import resolve_node

DESTINATION = ROOT / 'datasets/A1/combined_demo/KAP_DEMO_01'
AUDIT = ROOT / 'outputs/A1/source_audit'
TYPES = REQUIRED_TYPES + OPTIONAL_TYPES
PREFIX = 'KAP-demo-01-Collect-'


def sha(data):
    return hashlib.sha256(data).hexdigest()


def canonical_inventory(rows):
    """Compare byte identity independently of filesystem separators/list order."""
    result = {}
    for row in rows:
        path = PurePosixPath(row['relative_path'].replace('\\', '/'))
        if path.is_absolute() or '..' in path.parts or ':' in str(path):
            raise ValueError(f'Invalid relative inventory path: {path}')
        key = path.as_posix()
        if key in result:
            raise ValueError(f'Duplicate inventory path after normalization: {key}')
        size, digest = row['size'], row['sha256']
        if type(size) is not int or size < 0 or not re.fullmatch('[0-9a-fA-F]{64}', digest):
            raise ValueError(f'Invalid inventory size/hash: {key}')
        result[key] = {'size': size, 'sha256': digest.lower()}
    return result


def compare_inventory(before, after):
    left, right = canonical_inventory(before), canonical_inventory(after)
    return {'added': sorted(right.keys()-left.keys()), 'removed': sorted(left.keys()-right.keys()),
            'changed': sorted(k for k in left.keys() & right.keys() if left[k] != right[k])}


def source_records(rows):
    result = {}
    for row in rows:
        key = row['source'].replace('\\', '/')
        if key in result:
            raise ValueError(f'Duplicate logical source: {key}')
        result[key] = canonical_inventory(row['files'])
    return result


def inventory(source):
    source = Path(source).resolve()
    files = sorted(p for p in source.rglob('*') if p.is_file()) if source.is_dir() else [source]
    return [{'relative_path': p.relative_to(source).as_posix() if source.is_dir() else p.name,
             'size': p.stat().st_size, 'sha256': sha(p.read_bytes())} for p in files]


def members(source):
    """Read nested archives without extracting paths into the source tree."""
    result = {}
    budget = [0]

    def archive(data, prefix, depth=0):
        if depth > 4:
            raise ValueError('Nested ZIP depth exceeds four')
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            for entry in z.infolist():
                path = PurePosixPath(entry.filename.replace('\\', '/'))
                if path.is_absolute() or '..' in path.parts or ':' in str(path):
                    raise ValueError(f'Unsafe archive member: {entry.filename}')
                if entry.is_dir():
                    continue
                budget[0] += entry.file_size
                if budget[0] > 128 * 1024 * 1024:
                    raise ValueError('KAP expanded data exceeds 128 MiB')
                content = z.read(entry)
                location = prefix + '!' + str(path)
                if location in result:
                    raise ValueError(f'Duplicate archive member: {location}')
                result[location] = content
                if path.suffix.lower() == '.zip':
                    archive(content, location, depth + 1)

    source = Path(source)
    if source.is_file():
        archive(source.read_bytes(), source.name)
    else:
        for path in sorted(source.rglob('*')):
            if path.is_symlink():
                raise ValueError(f'Source symlinks are not supported: {path}')
            if path.is_file():
                relative = path.relative_to(source).as_posix()
                result[relative] = path.read_bytes()
                if path.suffix.lower() == '.zip':
                    archive(result[relative], relative)
    return result


def source_candidates(root=ROOT):
    candidates = []
    for directory, folders, files in __import__('os').walk(root):
        folders[:] = [f for f in folders if f not in
                      {'node_modules', '.git', 'outputs', '__pycache__', 'combined_demo', 'dist', '.pytest_tmp', '.runtime'}
                      and not f.startswith(('.pytest_', '.tmp_'))]
        for name in folders + files:
            if name.startswith(PREFIX):
                path = Path(directory) / name
                if path.is_dir() or path.suffix.lower() == '.zip':
                    candidates.append(path.resolve())
    return sorted(set(candidates), key=lambda p: ('kap_original' not in p.parts, str(p)))


def check_duplicates(sources):
    """Compare source payloads, allowing a ZIP wrapper around an identical directory."""
    def signature(source):
        payload = members(source)
        if source.is_file():
            payload = {key.split('!', 1)[1]: value for key, value in payload.items()}
            first = {PurePosixPath(key.split('!')[0]).parts[0] for key in payload}
            if len(first) == 1 and next(iter(first)).startswith(PREFIX):
                payload = {key.split('/', 1)[1]: value for key, value in payload.items()}
        return {key: sha(value) for key, value in payload.items()}
    reference = signature(sources[0])
    for source in sources[1:]:
        candidate = signature(source)
        if candidate != reference:
            differences = sorted(k for k in reference.keys() | candidate.keys()
                                 if reference.get(k) != candidate.get(k))
            raise ValueError(f'Conflicting KAP source copy {source}: {differences}; integration stopped')


def decoded(data):
    return data.decode('utf-16' if data.startswith((b'\xff\xfe', b'\xfe\xff')) else 'utf-8-sig')


def plan(source):
    payload = members(source)
    copies, origins, documents = {}, {}, {}
    for location, content in payload.items():
        filename = PurePosixPath(location.split('!')[-1]).name
        kind = next((t for t in TYPES if filename.endswith('_' + t + '.json')), None)
        destination = None
        if kind:
            if kind in documents:
                old = copies[next(p for p in copies if p.endswith('_' + kind + '.json'))]
                if old != content:
                    raise ValueError(f'Conflicting SharpHound {kind} files')
                continue
            documents[kind] = json.loads(decoded(content))
            destination = 'json/' + filename
        elif filename in {'Collection.json', 'Run.json', 'Connectivity.csv', 'collector-console.txt',
                          'collector-help.txt', 'Transcript.txt'} or filename.endswith('compstatus.csv'):
            destination = 'metadata/' + filename
        elif filename.endswith('.bin'):
            destination = 'evidence/' + filename
        if destination:
            if destination in copies and copies[destination] != content:
                raise ValueError(f'Conflicting destination: {destination}')
            copies[destination], origins[destination] = content, location
    if set(documents) != set(TYPES):
        raise ValueError(f'KAP requires all nine JSON types; missing {sorted(set(TYPES)-set(documents))}')
    data = {}
    for kind, document in documents.items():
        if not isinstance(document, dict) or not isinstance(document.get('data'), list):
            raise ValueError(f'Invalid SharpHound document: {kind}')
        data[kind] = document['data']
    validate_dataset_schema(data)
    for name in ['metadata/Collection.json', 'metadata/Run.json']:
        if name not in copies:
            raise ValueError(f'Missing provenance: {name}')
    collection = json.loads(decoded(copies['metadata/Collection.json']))
    run = json.loads(decoded(copies['metadata/Run.json']))
    if collection.get('Scenario') != 'KAP' or run.get('ConfigurationId') != collection.get('ConfigurationId'):
        raise ValueError('KAP collection/run identity mismatch')
    online, offline, non_windows, errors = set(), set(), set(), []
    for computer in data['computers']:
        name = computer['Properties']['name']
        status = computer.get('Status') or {}
        if status.get('Error') == 'NonWindowsOS':
            non_windows.add(name)
        elif status.get('Connectable') is False:
            offline.add(name)
        for field in ('Sessions', 'PrivilegedSessions', 'RegistrySessions'):
            result = computer.get(field) or {}
            if result.get('FailureReason'):
                errors.append({'computer': name, 'task': field, 'status': result['FailureReason']})
    compstatus = next((v for k, v in copies.items() if k.endswith('compstatus.csv')), None)
    if compstatus:
        for row in csv.DictReader(io.StringIO(decoded(compstatus))):
            if row.get('Task', '').strip() == 'ComputerAvailability' and row.get('Status', '').strip() == 'Success':
                online.add(row['ComputerName'].strip().upper())
    graph = build_multigraph({t: data[t] for t in REQUIRED_TYPES})
    actions = build_action_candidates(graph)
    claims = []
    for action_type, name, claim in [
        ('ASREP_ROAST', 'LAB.ASREP01@AD.RLADPATH.COM', 'AS-REP Roast capability is modeled for LAB.ASREP01'),
        ('KERBEROAST', 'LAB.SVC01@AD.RLADPATH.COM', 'Kerberoast capability is modeled for LAB.SVC01')]:
        if any(a['type'] == action_type and graph.nodes[a['target']].get('name') == name for a in actions.values()):
            claims.append(claim)
    if any(a['type'] == 'ADMIN_ACCESS' for a in actions.values()):
        claims.append('Local administrator relationships are observed')
    # Reachability is checked by the real solver, not inferred from the scenario name.
    from rladpath.env.attack_path_env import AttackPathEnv
    from rladpath.baselines.bfs import check_reachability_bfs
    try:
        env = AttackPathEnv(graph, actions, resolve_node(graph, 'AUTHENTICATED_ATTACKER'),
                            resolve_node(graph, 'RLAD-WIN02.AD.RLADPATH.COM'))
        if check_reachability_bfs(env)[0]:
            claims.append('A modeled path to control RLAD-WIN02 can be evaluated')
    except ValueError:
        pass
    limitations = ['No matched baseline was collected under identical host availability',
                   'Old B0 cannot support an unrestricted global comparison with KAP']
    if errors:
        limitations.append('Session collection contains access-denied or incomplete results')
    limitations += [name + ' was unavailable during collection' for name in sorted(offline)]
    if non_windows:
        limitations.append('Ubuntu is not a Windows SharpHound collection target')
    limitations += ['Pass-the-Hash was not verified', 'Exploit success was not tested', 'This dataset is not an A3 release']
    console = decoded(copies.get('metadata/collector-console.txt', b''))
    methods = re.search(r'Resolved Collection Methods: ([^\r\n]+)', console)
    manifest = {
        'dataset_id': 'A1_KAP_DEMO_01', 'stage': 'A1', 'role': 'combined_demo_candidate', 'scenario': 'KAP',
        'component_scenarios': ['ASREP_ROAST', 'KERBEROAST', 'EXCESSIVE_LOCAL_ADMIN'],
        'source_component_scenarios': collection.get('ComponentScenarios', run.get('ComponentScenarios')),
        'quality_status': 'experimental', 'comparison_validity': 'limited', 'eligible_for_a3': False,
        'collection': {'configuration_id': collection.get('ConfigurationId'),
                       'collector_account': collection.get('CollectorAccount'), 'collector_host': collection.get('CollectorHost'),
                       'sharphound_version': collection.get('SharpHoundFileVersion'),
                       'collection_methods': collection.get('CollectionMethods'),
                       'resolved_collection_methods': methods.group(1).split(', ') if methods else None,
                       'utc_started': collection.get('UtcStarted'), 'utc_completed': collection.get('UtcCompleted'),
                       'exit_code': collection.get('CollectorExitCode'), 'completed': run.get('Completed'),
                       'completeness': 'not_reviewed' if collection.get('DataCompleteness') == 'Not yet reviewed' else collection.get('DataCompleteness'),
                       'source_completeness': collection.get('DataCompleteness')},
        'counts': {**{t: len(data[t]) for t in sorted(TYPES)}, 'total': sum(len(data[t]) for t in TYPES)},
        'availability': {'expected_or_observed_online': sorted(online), 'observed_offline': sorted(offline),
                         'non_windows': sorted(non_windows), 'errors': errors},
        'integrity': {'json_sha256': {Path(p).name: sha(v) for p, v in sorted(copies.items()) if p.startswith('json/')}},
        'source_copies': {p: {'origin': origins[p], 'sha256': sha(v), 'size': len(v)} for p, v in sorted(copies.items())},
        'limitations': limitations, 'allowed_claims': claims + ['KAP provides combined A1 functional validation'],
        'disallowed_claims': ['production enterprise representativeness', 'verified exploit success', 'verified Pass-the-Hash',
                              'unrestricted global comparison with the old B0', 'confirmed compromise of Domain Admin', 'A3 completeness'],
    }
    return copies, manifest


def import_dataset(source, destination=DESTINATION, verify_only=False):
    source, destination = Path(source).resolve(), Path(destination).resolve()
    if source == destination or source in destination.parents or destination in source.parents:
        raise ValueError('Source and normalized destination must be separate')
    before = inventory(source)
    copies, manifest = plan(source)
    manifest_bytes = yaml.safe_dump(manifest, sort_keys=False, allow_unicode=True).encode('utf-8')
    expected = {**copies, 'manifest.yaml': manifest_bytes}
    if destination.exists():
        extras = [p.relative_to(destination).as_posix() for p in destination.rglob('*')
                  if p.is_file() and p.relative_to(destination).as_posix() not in expected]
        if extras:
            raise ValueError(f'Unexpected files in normalized dataset: {extras}')
    # Preflight every existing file before writing any file. Never overwrite conflicting bytes.
    for relative, content in expected.items():
        target = destination / relative
        if target.exists() and (target.is_symlink() or target.read_bytes() != content):
            raise ValueError(f'Normalized copy conflicts with source: {target}')
        if verify_only and not target.is_file():
            raise ValueError(f'Missing normalized copy: {target}')
    if not verify_only:
        with tempfile.TemporaryDirectory(prefix='rladpath_kap_') as temp:
            for relative, content in expected.items():
                target = destination / relative
                if target.exists():
                    continue
                temporary = Path(temp) / relative
                temporary.parent.mkdir(parents=True, exist_ok=True)
                temporary.write_bytes(content)
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(temporary, target)
                if sha(target.read_bytes()) != sha(content):
                    raise ValueError(f'Binary copy checksum mismatch: {target}')
    if any(compare_inventory(before, inventory(source)).values()):
        raise ValueError('KAP source changed during import/verification')
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path)
    parser.add_argument('--verify-only', action='store_true', help='Read-only; writes neither audit nor normalized data')
    args = parser.parse_args()
    sources = source_candidates()
    if args.source:
        chosen = args.source.resolve()
        if not chosen.exists():
            parser.error(f'Source does not exist: {chosen}')
        sources = [chosen, *[p for p in sources if p != chosen]]
    if not sources:
        parser.error('No KAP-demo-01-Collect-* source found')
    records = [{'source': str(p.relative_to(ROOT)) if p.is_relative_to(ROOT) else str(p),
                'classification': 'logical_source' if i == 0 else 'duplicate_source_copy',
                'files': inventory(p)} for i, p in enumerate(sources)]
    audit_before = records
    before_path = AUDIT / 'kap_source_inventory_before.json'
    if before_path.exists():
        previous = json.loads(before_path.read_text())
        left, right = source_records(previous), source_records(records)
        if left != right:
            detail = {key: {'added': sorted(right.get(key, {}).keys()-left.get(key, {}).keys()),
                            'removed': sorted(left.get(key, {}).keys()-right.get(key, {}).keys()),
                            'changed': sorted(p for p in left.get(key, {}).keys() & right.get(key, {}).keys()
                                              if left[key][p] != right[key][p])}
                      for key in left.keys() | right.keys() if left.get(key) != right.get(key)}
            raise ValueError(f'Source inventory differs from recorded before inventory: {detail}')
        audit_before = previous
    elif not args.verify_only:
        AUDIT.mkdir(parents=True, exist_ok=True)
        before_path.write_text(json.dumps(records, indent=2))
    check_duplicates(sources)
    manifest = import_dataset(sources[0], verify_only=args.verify_only)
    after = [{**record, 'files': inventory(p)} for record, p in zip(records, sources)]
    if source_records(after) != source_records(records):
        raise ValueError('KAP source inventory changed: integration failed')
    if not args.verify_only:
        # Preserve the original inventory representation; equality was checked above.
        AUDIT.joinpath('kap_source_inventory_after.json').write_text(json.dumps(audit_before, indent=2))
        AUDIT.joinpath('kap_source_selection.json').write_text(json.dumps(records, indent=2))
    print(f'{"Verified" if args.verify_only else "Imported"}: {sources[0]} -> {DESTINATION}')
    print(f'Raw objects: {manifest["counts"]["total"]}; A1 experimental; comparison limited; eligible_for_a3=false')


if __name__ == '__main__':
    try:
        main()
    except (ValueError, OSError, zipfile.BadZipFile, yaml.YAMLError) as exc:
        print(f'ERROR: {exc}', file=sys.stderr)
        raise SystemExit(1)
