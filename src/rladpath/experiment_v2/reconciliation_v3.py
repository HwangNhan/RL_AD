"""Parser-v3 reconciliation baseline for the controlled V2.2 runtime.

History is immutable. The V2.2 artifacts of 2026-10-24/27 were produced while AdminTo could still be inferred from a
local-group display name; those numbers describe THAT builder and are never an expected value for the parser-v3 runtime.
This module defines how the runtime is checked instead:

* a plan (hashed BEFORE any result exists, hash kept in a sidecar) fixes sources, tasks, seeds, episodes, risk table, Q config,
  thresholds and the hashes of the parser/builder/environment/gate/evaluator code; the only semantic change is that AdminTo
  comes from local-group identity;
* the reconciliation artifact is generated exactly once from that plan, in a directory that cannot overlap history, and is
  sealed (SHA-256 over its body);
* the runtime loader fails closed with a specific code on any provenance mismatch: plan, builder fingerprint, frozen input,
  parser version, artifact hash, purpose, or a missing artifact.
Nothing here reads a historical artifact except to prove it is unchanged and to report differences afterwards.
"""
from __future__ import annotations

import hashlib
import json
import tempfile
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath

import yaml

from rladpath.graph_cache import PARSER_VERSION

ROOT = Path(__file__).resolve().parents[3]
PLAN_PATH = ROOT / 'reconciliation/v2_2_parser_v3_reconciliation_plan_v1.yaml'
SIDECAR_PATH = PLAN_PATH.with_suffix('.sha256')
ARTIFACT_NAME = 'reconciliation_result.json'
PURPOSE = 'runtime_compatibility_v3'
CAUSE = 'removal of name-based AdminTo inference (graph semantics legacy -> parser v3)'


class ReconciliationError(Exception):
    def __init__(self, code, message):
        super().__init__(f'{code}: {message}')
        self.code, self.message = code, message


def sha256_file(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(',', ':'), default=str)


# ------------------------------------------------------------------------------------- plan


def load_plan(plan_path=None, sidecar=None):
    """(plan, plan_sha256). The plan must match the hash recorded in its sidecar before it was used to generate anything."""
    plan_path, sidecar = Path(plan_path or PLAN_PATH), Path(sidecar or SIDECAR_PATH)
    if not plan_path.is_file():
        raise ReconciliationError('plan_missing', f'no plan at {plan_path.name}')
    if not sidecar.is_file():
        raise ReconciliationError('plan_sidecar_missing', f'no recorded hash for {plan_path.name}')
    actual = sha256_file(plan_path)
    if sidecar.read_text(encoding='ascii').strip() != actual:
        raise ReconciliationError('plan_hash_mismatch', 'the plan differs from the hash recorded before generation')
    return yaml.safe_load(plan_path.read_text(encoding='utf-8')), actual


def check_output_dir(output_dir, plan):
    """The output directory may not equal, contain or sit inside any historical location."""
    out = PurePosixPath(str(output_dir).replace('\\', '/'))
    forbidden = [PurePosixPath(p) for p in plan.get('output_must_not_overlap', [])]
    forbidden += [PurePosixPath(p).parent for p in plan['historical_baseline']['artifacts']]
    for place in forbidden:
        shared = min(len(out.parts), len(place.parts))
        if out.parts[:shared] == place.parts[:shared]:
            raise ReconciliationError('output_overlaps_history', f'{output_dir} overlaps {place}')


def validate_plan(plan_path=None, root=ROOT, sidecar=None, check_history=True):
    """Fail closed unless the plan, the builder code, the frozen inputs (and, optionally, the history) are exactly as planned."""
    plan, _ = load_plan(plan_path, sidecar)
    root = Path(root)
    if plan.get('parser_version') != PARSER_VERSION:
        raise ReconciliationError('parser_version_mismatch', f"plan {plan.get('parser_version')} != runtime {PARSER_VERSION}")
    for rel, recorded in plan['code_fingerprints'].items():
        if not (root / rel).is_file() or sha256_file(root / rel) != recorded:
            raise ReconciliationError('builder_fingerprint_mismatch', f'{rel} differs from the planned fingerprint')
    for rel, recorded in plan['frozen_inputs'].items():
        if not (root / rel).is_file() or sha256_file(root / rel) != recorded:
            raise ReconciliationError('frozen_input_changed', f'{rel} differs from the planned frozen input')
    check_output_dir(plan['output_dir'], plan)
    if check_history:
        for rel, recorded in plan['historical_baseline']['artifacts'].items():
            if not (root / rel).is_file() or sha256_file(root / rel) != recorded:
                raise ReconciliationError('historical_artifact_changed', f'{rel} is not the artifact the plan locked')
    return plan


# ------------------------------------------------------------------------------------- sealing and loading


def seal(body):
    body = {k: v for k, v in body.items() if k != 'result_sha256'}
    return {**body, 'result_sha256': hashlib.sha256(_canonical(body).encode('utf-8')).hexdigest()}


def verify_seal(body):
    return body.get('result_sha256') == seal(body)['result_sha256']


def artifact_path(plan, root=ROOT):
    return Path(root) / plan['output_dir'] / ARTIFACT_NAME


def load_artifact(plan_path=None, root=ROOT, sidecar=None, artifact=None):
    """The expected values of the parser-v3 runtime. Fails closed with a provenance error; never falls back to history."""
    plan = validate_plan(plan_path, root=root, sidecar=sidecar, check_history=False)
    _, plan_sha = load_plan(plan_path, sidecar)
    path = Path(artifact) if artifact else artifact_path(plan, root)
    if not path.is_file():
        raise ReconciliationError('artifact_missing', f'no reconciliation artifact at {plan["output_dir"]}')
    try:
        body = json.loads(path.read_text(encoding='utf-8'))
    except ValueError as error:
        raise ReconciliationError('artifact_unreadable', str(error)) from error
    if not verify_seal(body):
        raise ReconciliationError('artifact_hash_mismatch', 'the artifact does not match its own SHA-256')
    if body.get('purpose') != PURPOSE:
        raise ReconciliationError('artifact_purpose_invalid', f"purpose {body.get('purpose')!r} is not {PURPOSE!r}")
    if body.get('parser_version') != PARSER_VERSION:
        raise ReconciliationError('parser_version_mismatch', f"artifact {body.get('parser_version')} != runtime {PARSER_VERSION}")
    if body.get('plan_sha256') != plan_sha:
        raise ReconciliationError('plan_hash_mismatch', 'the artifact was generated under a different plan')
    if body.get('code_fingerprints') != plan['code_fingerprints']:
        raise ReconciliationError('builder_fingerprint_mismatch', 'the artifact was generated with a different builder/evaluator')
    return body


def expected_task(body, task_id):
    try:
        return body['tasks'][task_id]
    except KeyError as error:
        raise ReconciliationError('task_not_in_artifact', f'{task_id} is not in the reconciliation artifact') from error


# ------------------------------------------------------------------------------------- generation


def _num(value):
    return None if value is None else round(float(value), 10)


def project(result, group):
    """What the runtime must reproduce, taken from the analyzer's own result (never from history)."""
    choke = result.get('chokePointComparison')
    return {'group': group, 'policyComparison': result['policyComparison'],
            'qualityGate': {'policyGate': result['qualityGate']['policyGate'], 'discriminative': result['qualityGate'].get('discriminative'),
                            'adaptiveValueGap': result['qualityGate'].get('adaptiveValueGap'),
                            'policySwitchStates': result['qualityGate'].get('policySwitchStates')},
            'training': result.get('training'),
            'seeds': [s['seed'] for s in (result.get('methods', {}).get('q_learning', {}).get('seedValues') or [])],
            'claimScope': result['claimScope'],
            'chokePointComparison': None if choke is None else {
                'groundTruthStatus': choke.get('groundTruthStatus'), 'positiveCount': choke.get('positiveCount'),
                'candidateUniverse': choke.get('candidateUniverse'), 'rollout': choke.get('rollout'),
                'methods': {name: {'metrics': {k: v for k, v in (m.get('metrics') or {}).items()
                                               if k in ('first_positive_rank', 'hit_at_1')}} for name, m in (choke.get('methods') or {}).items()}}}


def historical_view(root, plan):
    """Read-only view of the historical artifacts, used only to REPORT differences after the new numbers exist."""
    files = {Path(p).name: Path(root) / p for p in plan['historical_baseline']['artifacts']}
    view = {}
    confirmation = json.loads(files['confirmation_result.json'].read_text(encoding='utf-8'))
    extension = json.loads(files['extension_result.json'].read_text(encoding='utf-8'))
    for cluster in confirmation.get('clusters', []):
        view[cluster['cluster']] = {'q_over_dp': (cluster.get('gate') or {}).get('means', {}).get('q_over_dp'),
                                    'dp': (cluster.get('exact_values') or {}).get('dp'),
                                    'static_dijkstra': (cluster.get('exact_values') or {}).get('static_dijkstra'),
                                    'gate_pass': (cluster.get('gate') or {}).get('pass')}
    for cluster in extension.get('q_validation', []):
        view[cluster['cluster']] = {'q_over_dp': (cluster.get('gate') or {}).get('means', {}).get('q_over_dp'),
                                    'dp': (cluster.get('exact_values') or {}).get('dp'),
                                    'static_dijkstra': (cluster.get('exact_values') or {}).get('static_dijkstra'),
                                    'gate_pass': (cluster.get('gate') or {}).get('pass')}
    for item in extension.get('choke_validation', []):
        row = view.setdefault(item['task_id'], {})
        row.update(choke_positive_count=len(item.get('positives') or []), choke_universe=item.get('universe_size'),
                   q_first_positive_rank=((item.get('metrics') or {}).get('q_learning') or {}).get('first_positive_rank'))
    return view


def _new_view(task):
    choke = task.get('chokePointComparison') or {}
    methods = choke.get('methods') or {}
    values = task['policyComparison'].get('exactValues') or {}
    return {'q_over_dp': task['policyComparison'].get('qOverDpMean'), 'dp': values.get('dp'), 'static_dijkstra': values.get('staticDijkstra'),
            'gate_pass': task['qualityGate']['policyGate'].get('pass'),
            'choke_positive_count': choke.get('positiveCount') if choke else None, 'choke_universe': choke.get('candidateUniverse') if choke else None,
            'q_first_positive_rank': (methods.get('q_learning') or {}).get('metrics', {}).get('first_positive_rank') if choke else None}


def _differences(historical, tasks):
    out = {}
    for task_id, task in tasks.items():
        new, old = _new_view(task), historical.get(task_id, {})
        row = {}
        for key, value in new.items():
            was = old.get(key)
            same = value == was or (isinstance(value, float) and isinstance(was, (int, float)) and abs(value - was) <= 1e-9)
            row[key] = {'historical': was, 'v3': value, 'changed': not same}
        out[task_id] = row
    return {'cause': CAUSE, 'note': 'historical numbers describe the legacy builder and are reported for comparison only',
            'tasks': out}


def _claims(historical, tasks):
    out = {}
    for task_id, task in tasks.items():
        old = historical.get(task_id, {})
        out[task_id] = {'historical_claim_scope': 'legacy_builder', 'historical_policy_gate_pass': old.get('gate_pass'),
                        'v3_policy_gate_pass': task['qualityGate']['policyGate'].get('pass'),
                        'v3_policy_claim': task['claimScope'].get('policyClaim'), 'v3_choke_claim': task['claimScope'].get('chokePointClaim'),
                        'thresholds_changed': False,
                        'note': 'the v3 claim is whatever the analyzer decided under the unchanged thresholds'}
    return out


class RealRunner:
    """Runs the production controlled analyzer on the planned sources with a graph built by the current parser."""

    def __init__(self, root, plan):
        self.root, self.plan, self.state, self.inputs = Path(root), plan, {}, {}

    def _snapshot_for(self, sha):
        for manifest in sorted((self.root / 'outputs/v2_2/graphs').rglob('manifest.yaml')):
            data = yaml.safe_load(manifest.read_text(encoding='utf-8')) or {}
            if (data.get('integrity') or {}).get('source_zip_sha256') == sha:
                return manifest
        raise ReconciliationError('source_not_found', f'no snapshot with source ZIP {sha[:12]}…')

    def prepare(self, group):
        from rladpath.experiment_v2 import online_v22 as online
        manifest = self._snapshot_for(self.plan['groups'][group]['source_zip_sha256'])
        directory = Path(tempfile.mkdtemp(prefix='recon-'))
        config_path = directory / f'{group}.yaml'
        identity = yaml.safe_load(manifest.read_text(encoding='utf-8'))  # the config must carry the manifest's own identity
        config_path.write_text(yaml.safe_dump({'dataset_id': identity['dataset_id'], 'stage': identity['stage'],
                                               'snapshot_role': identity.get('snapshot_role', 'standalone'),
                                               'dataset_dir': str(manifest.parent / 'json'), 'manifest': str(manifest),
                                               'output_dir': str(directory), 'action_model_version': 'a3-capabilities-v2'}), encoding='utf-8')
        self.state[group] = online.load_graph(config_path, self.root)
        self.inputs[group] = {'snapshot_manifest': manifest.relative_to(self.root).as_posix(), 'snapshot_manifest_sha256': sha256_file(manifest)}

    def analyze(self, task_id, group):
        from rladpath.experiment_v2 import online_v22 as online
        config, graph, actions = self.state[group]
        return online.analyze({'taskId': task_id}, graph, actions, config)


def generate(*, plan_path=None, sidecar=None, root=ROOT, analyze=None, prepare=None, now=None):
    """Generate the artifact exactly once. Validates the plan, the code and the history first; refuses an existing output."""
    root = Path(root)
    plan = validate_plan(plan_path, root=root, sidecar=sidecar)
    _, plan_sha = load_plan(plan_path, sidecar)
    out_dir = root / plan['output_dir']
    if out_dir.exists():
        raise ReconciliationError('output_exists', f'{plan["output_dir"]} already exists; the artifact is generated exactly once')
    runner = None
    if analyze is None:
        runner = RealRunner(root, plan)
        analyze, prepare = runner.analyze, runner.prepare
    tasks = {}
    for group in sorted(plan['groups']):
        if prepare:
            prepare(group)
        for task_id in plan['groups'][group]['tasks']:
            tasks[task_id] = project(analyze(task_id, group), group)
    for rel, recorded in plan['historical_baseline']['artifacts'].items():
        if sha256_file(root / rel) != recorded:
            raise ReconciliationError('historical_artifact_changed', f'{rel} changed during generation')
    history = historical_view(root, plan)
    body = seal({
        'schema': 'v2_2_parser_v3_reconciliation_result_v1', 'purpose': PURPOSE, 'publication_decision': None,
        'note': 'Runtime compatibility baseline for parser v3. Not tuning and not an official replacement.',
        'plan_id': plan['id'], 'plan_sha256': plan_sha,
        'generated_at': now or datetime.now(timezone.utc).isoformat(),
        'parser_version': PARSER_VERSION, 'canonicalisation_policy': plan['canonicalisation_policy'],
        'graph_schema_version': plan['graph_schema_version'], 'action_model_version': plan['action_model_version'],
        'code_fingerprints': plan['code_fingerprints'], 'frozen_inputs': plan['frozen_inputs'],
        'source_zips': {g: v['source_zip_sha256'] for g, v in plan['groups'].items()},
        'inputs': runner.inputs if runner else {},
        'seeds': {g: v['seeds'] for g, v in plan['groups'].items()},
        'episodes_per_seed': {g: v['episodes_per_seed'] for g, v in plan['groups'].items()},
        'choke_rollout_episodes': {g: v['choke_rollout_episodes'] for g, v in plan['groups'].items()},
        'tasks': tasks,
        'differences_vs_historical': _differences(history, tasks),
        'claim_migration': _claims(history, tasks),
        'legacy_baseline_provenance': {'builder_semantics': plan['historical_baseline']['builder_semantics'],
                                       'role': plan['historical_baseline']['role'],
                                       'artifacts_locked_by_plan': plan['historical_baseline']['artifacts']}})
    out_dir.mkdir(parents=True)
    path = out_dir / ARTIFACT_NAME
    temporary = path.with_name(path.name + '.tmp')
    temporary.write_text(json.dumps(body, ensure_ascii=False, indent=1), encoding='utf-8')
    temporary.replace(path)
    return path
