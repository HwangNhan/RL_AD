"""Write configs/v2_2_structural_extension_plan_v1.yaml once (refuses to overwrite). The V2.2 generation plan is not touched."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'src'), str(ROOT / 'scripts')]

from audit_adsynth_source import DEFAULT_SOURCE  # noqa: E402
from generate_adsynth_candidate import source_fingerprint  # noqa: E402
from rladpath.experiment_v2 import overlay_v22, overlay_v22_ext, structural_v22, v21_plan  # noqa: E402

TRACKED = {
    'generator_wrapper': 'scripts/generate_adsynth_candidate.py',
    'generator_source_audit': 'scripts/audit_adsynth_source.py',
    'converter': 'scripts/convert_adsynth_to_sharphound.py',
    'importer': 'src/rladpath/data/snapshot_importer.py',
    'action_model': 'src/rladpath/actions/action_model.py',
    'adaptive_gate': 'src/rladpath/experiment_v2/adaptive_gate.py',
    'environment_v22_and_audit': 'src/rladpath/experiment_v2/v22.py',
    'overlay_base': 'src/rladpath/experiment_v2/overlay_v22.py',
    'overlay_extension': 'src/rladpath/experiment_v2/overlay_v22_ext.py',
    'structural_gate': 'src/rladpath/experiment_v2/structural_v22.py',
    'pilot_tools': 'src/rladpath/experiment_v2/pilot_v22.py',
    'tuning_tools': 'src/rladpath/experiment_v2/tuning_v22.py',
    'q_freeze_module': 'src/rladpath/experiment_v2/qfreeze_v22.py',
    'extension_runner': 'scripts/run_v22_extension.py',
    'risk_table': 'configs/v2_2_action_risk.yaml',
    'risk_freeze': 'configs/v2_2_risk_freeze.yaml',
    'q_config_frozen': 'configs/v2_2_q_config_frozen_v1.yaml',
    'metric_amendment': 'configs/v2_2_pilot_gate_amendment_v1.yaml',
    'v22_config': 'configs/v2_2.yaml',
}
DEVELOPMENT = [2026102701]
HOLDOUT_CANDIDATES = [2026102611, 2026102612]       # reserved, not generated
FORBIDDEN = [2026102411, 2026102412, 2026102413, 2026102414, 2026102501, 2026102502, 2026102503, 2026102504,
             2026102601, 2026102602, 2026102603, 2026102604]


def main():
    preset = DEFAULT_SOURCE / 'adsynth/experiment_params/vul_1k.json'
    templates = json.dumps({k: {**v, 'edges': [list(map(str, e)) for e in v['edges']]} for k, v in overlay_v22_ext.TEMPLATES.items()},
                           sort_keys=True)
    plan = v21_plan.build_plan(
        DEFAULT_SOURCE, source_fingerprint(DEFAULT_SOURCE), preset, DEVELOPMENT, HOLDOUT_CANDIDATES, tracked=TRACKED,
        plan_version='v2_2-structural-extension-plan-v1', forbidden=FORBIDDEN,
        purpose='Three structurally new templates (t4 three routes, t5 late branch, t6 nested switch) on one new stock ADSynth '
                'vul_1k base graph. Gate without Q-learning, then exactly one validation with the frozen Candidate C, then choke '
                'validation. Holdout seeds stay unused.',
        extra={'dataset_class': overlay_v22.DATASET_CLASS, 'templates': sorted(overlay_v22_ext.TEMPLATES),
               'template_definitions_sha256': __import__('hashlib').sha256(templates.encode()).hexdigest(),
               'canonical_tasks_per_template': 1, 'copies_are_not_independent_tasks': True,
               'gate': structural_v22.GATE, 'known_clusters_t1_t3': sorted(structural_v22.KNOWN_CLUSTERS),
               'q_validation_training_seeds': [31, 32, 33, 34, 35], 'q_configuration': 'configs/v2_2_q_config_frozen_v1.yaml',
               'choke_rollout_episodes': 3000,
               'stop_rules': ['gate failure: stop and report before any Q-learning', 'Q failure: report, no retuning, no template change',
                              'no holdout, no official run'],
               'target_kinds': {'t4': 'Tier-0 group', 't5': 'high-value computer (new overlay object, highvalue=true)',
                                't6': 'Tier-0 group (a second one)'},
               'replication_target': 'not used: on the stock graph its dependency slice has ~21,000 actions and neither the exact '
                                     'enumeration (30 s) nor the exact DP (60 s) finishes; recorded as a finding, not worked around.'})
    v21_plan.write_plan(plan, ROOT / 'configs/v2_2_structural_extension_plan_v1.yaml')
    print(plan['plan_sha256'])


if __name__ == '__main__':
    main()
