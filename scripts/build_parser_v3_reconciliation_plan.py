"""Write the parser-v3 reconciliation plan and its sidecar hash. Run ONCE, BEFORE the reconciliation artifact is generated.

The plan is a compatibility baseline for the runtime under `sharphound-loader-v3`; it is not tuning and not an official
replacement. Nothing in it is chosen after seeing a result: sources, tasks, seeds, episodes, risk table, Q config and
thresholds are the ones already frozen, and the only semantic change is that AdminTo comes from local-group identity.
Usage: python scripts/build_parser_v3_reconciliation_plan.py
"""
import hashlib
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))

from rladpath.data import source_booleans  # noqa: E402
from rladpath.experiment_v2 import controlled_v22 as reg  # noqa: E402
from rladpath.experiment_v2 import online_v22 as online  # noqa: E402
from rladpath.graph_cache import GRAPH_SCHEMA_VERSION, PARSER_VERSION  # noqa: E402

PLAN = ROOT / 'reconciliation/v2_2_parser_v3_reconciliation_plan_v1.yaml'
SIDECAR = PLAN.with_suffix('.sha256')
OUTPUT_DIR = 'outputs/v2_2_parser_v3_reconciliation/PV3_RECON_V1'

CODE = ['src/rladpath/graph/capability_graph.py', 'src/rladpath/graph_cache.py', 'src/rladpath/data/source_booleans.py',
        'src/rladpath/actions/action_model.py', 'src/rladpath/env/attack_path_env.py', 'src/rladpath/env/security_aware_env.py',
        'src/rladpath/experiment_v2/env_v3.py', 'src/rladpath/experiment_v2/adaptive_gate.py', 'src/rladpath/experiment_v2/v22.py',
        'src/rladpath/experiment_v2/tuning_v22.py', 'src/rladpath/experiment_v2/pilot_v22.py', 'src/rladpath/experiment_v2/online_v22.py',
        'src/rladpath/experiment_v2/controlled_v22.py', 'src/rladpath/evaluation/choke_point_ground_truth.py',
        'src/rladpath/training/q_trainer.py']
FROZEN = ['configs/v2_2.yaml', 'configs/v2_2_risk_freeze.yaml', 'configs/v2_2_action_risk.yaml', 'configs/v2_2_q_config_frozen_v1.yaml',
          'configs/v2_2_pilot_gate_amendment_v1.yaml', 'configs/v2_2_tuning_plan_v1.yaml', 'configs/v2_2_structural_extension_plan_v1.yaml',
          'configs/evaluation/v2_2_controlled_demo_tasks.json']
HISTORICAL = ['outputs/v2_2/tuning/20261024T092558Z/confirmation_result.json', 'outputs/v2_2/extension/20261024T100057Z/extension_result.json',
              'outputs/v2_2/V2_2_VERDICT.json']


def sha(path):
    return hashlib.sha256((ROOT / path).read_bytes()).hexdigest()


def main():
    if PLAN.exists() or SIDECAR.exists():
        raise SystemExit('the plan already exists; it is written once and never regenerated')
    registry = reg.load_registry()
    groups = {}
    for group in registry['datasets']:
        _, qf, _, plan, seeds = online.verify_frozen(group)
        groups[group['group']] = {'source_zip_sha256': group['source_zip_sha256'], 'seeds': seeds,
                                  'tasks': [t['task_id'] for t in group['tasks']],
                                  'episodes_per_seed': qf['q_learning']['episodes'], 'choke_rollout_episodes': plan.get('choke_rollout_episodes')}
    body = {
        'id': 'v2_2_parser_v3_reconciliation_plan_v1',
        'purpose': 'runtime_compatibility_v3: a compatibility baseline for the controlled V2.2 runtime under parser v3. '
                   'Not tuning, not an official replacement, no publication decision.',
        'publication_decision': None,
        'parser_version': PARSER_VERSION, 'canonicalisation_policy': source_booleans.POLICY_VERSION,
        'graph_schema_version': GRAPH_SCHEMA_VERSION, 'action_model_version': 'a3-capabilities-v2',
        'only_semantic_change': 'AdminTo is created only from local-group identity (ObjectIdentifier), never from a display name',
        'unchanged': ['source ZIP SHA-256', 'task ids', 'seeds', 'episodes', 'risk table', 'Q configuration', 'gate thresholds',
                      'evaluator', 'environment', 'adaptive gate'],
        'rules': ['no task or seed is changed after a result is seen', 'no retuning if a gate or claim changes',
                  'a gate or claim that no longer holds is reported as a failure/diagnostic, never adjusted',
                  'the artifact is generated exactly once; the output directory must not exist'],
        'groups': groups,
        'code_fingerprints': {p: sha(p) for p in CODE},
        'frozen_inputs': {p: sha(p) for p in FROZEN},
        'historical_baseline': {
            'builder_semantics': 'legacy: AdminTo inferred from local-group display names (the capability_graph before identity-only AdminTo)',
            'role': 'immutable history; never an expected value for the parser-v3 runtime',
            'artifacts': {p: sha(p) for p in HISTORICAL}},
        'output_dir': OUTPUT_DIR,
        'output_must_not_overlap': ['outputs/v2_2', 'outputs/v2_1', 'outputs/v2_3'],
    }
    PLAN.parent.mkdir(parents=True, exist_ok=True)
    text = yaml.safe_dump(body, sort_keys=True, allow_unicode=True)
    PLAN.write_text(text, encoding='utf-8', newline='\n')
    SIDECAR.write_text(hashlib.sha256(PLAN.read_bytes()).hexdigest() + '\n', encoding='ascii')
    print(SIDECAR.read_text().strip())


if __name__ == '__main__':
    main()
