"""Write configs/v2_2_generation_plan.yaml once (refuses to overwrite)."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'src'), str(ROOT / 'scripts')]

from audit_adsynth_source import DEFAULT_SOURCE  # noqa: E402
from generate_adsynth_candidate import source_fingerprint  # noqa: E402
from rladpath.experiment_v2 import overlay_v22, v21_plan  # noqa: E402

TRACKED = {
    'generator_wrapper': 'scripts/generate_adsynth_candidate.py',
    'generator_source_audit': 'scripts/audit_adsynth_source.py',
    'converter': 'scripts/convert_adsynth_to_sharphound.py',
    'importer': 'src/rladpath/data/snapshot_importer.py',
    'action_model': 'src/rladpath/actions/action_model.py',
    'adaptive_gate': 'src/rladpath/experiment_v2/adaptive_gate.py',
    'v2_environment': 'src/rladpath/experiment_v2/env_v3.py',
    'v22_environment_and_audit': 'src/rladpath/experiment_v2/v22.py',
    'v22_overlay': 'src/rladpath/experiment_v2/overlay_v22.py',
    'v22_fixtures': 'src/rladpath/experiment_v2/fixtures_v22.py',
    'v22_runner': 'scripts/run_v22_dev.py',
    'v22_config': 'configs/v2_2.yaml',
    'v22_risk_table': 'configs/v2_2_action_risk.yaml',
}
DEVELOPMENT = [2026102601, 2026102602, 2026102603, 2026102604]
HOLDOUT_CANDIDATES = [2026102611, 2026102612]
# Every earlier seed is excluded so no V2.1 development graph and no earlier holdout seed is reused.
FORBIDDEN = [2026102411, 2026102412, 2026102413, 2026102414, 2026102501, 2026102502, 2026102503, 2026102504]


def main():
    preset = DEFAULT_SOURCE / 'adsynth/experiment_params/vul_1k.json'
    plan = v21_plan.build_plan(
        DEFAULT_SOURCE, source_fingerprint(DEFAULT_SOURCE), preset, DEVELOPMENT, HOLDOUT_CANDIDATES, tracked=TRACKED,
        plan_version='v2_2-generation-plan-v1', forbidden=FORBIDDEN,
        purpose='V2.2 controlled adaptive benchmark: stock ADSynth vul_1k base graphs (seed, graph_name only) plus a declared '
                'deterministic overlay. Holdout seeds stay unused until task gate, risk table and Q-learning hyperparameters are locked.',
        extra={'dataset_class': overlay_v22.DATASET_CLASS, 'overlay_templates': sorted(overlay_v22.TEMPLATES),
               'modules_per_template': 2})
    v21_plan.write_plan(plan, ROOT / 'configs/v2_2_generation_plan.yaml')
    print(plan['plan_sha256'])


if __name__ == '__main__':
    main()
