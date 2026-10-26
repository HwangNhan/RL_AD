"""Write configs/v2_1_generation_plan.yaml once (refuses to overwrite)."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'src'), str(ROOT / 'scripts')]

from audit_adsynth_source import DEFAULT_SOURCE  # noqa: E402
from generate_adsynth_candidate import source_fingerprint  # noqa: E402
from rladpath.experiment_v2 import v21_plan  # noqa: E402

DEVELOPMENT = [2026102501, 2026102502, 2026102503, 2026102504]
HOLDOUT_CANDIDATES = [2026102511, 2026102512]


def main():
    preset = DEFAULT_SOURCE / 'adsynth/experiment_params/vul_1k.json'
    plan = v21_plan.build_plan(DEFAULT_SOURCE, source_fingerprint(DEFAULT_SOURCE), preset, DEVELOPMENT, HOLDOUT_CANDIDATES)
    v21_plan.write_plan(plan)
    print(plan['plan_sha256'], plan['adsynth']['source_fingerprint_sha256'])


if __name__ == '__main__':
    main()
