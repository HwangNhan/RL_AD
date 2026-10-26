"""Write configs/v2_2_risk_freeze.yaml once, only if the exact sensitivity check passed."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'src')]

from rladpath.experiment_v2 import freeze_v22  # noqa: E402


def main(sensitivity_dir):
    path = (Path(sensitivity_dir) / 'risk_sensitivity.json').resolve()
    result = json.loads(path.read_text(encoding='utf-8'))
    if not result['pass']:
        raise SystemExit('sensitivity check failed; the risk model is not frozen')
    dev = sorted((ROOT / 'outputs/v2_2/dev').iterdir())[-1] / 'adaptive_gate_audit.json'
    evidence = {'sensitivity_result': path.relative_to(ROOT).as_posix(), 'sensitivity_sha256': freeze_v22.sha256_file(path),
                'sensitivity_checks': result['checks'], 'development_audit': dev.relative_to(ROOT).as_posix(),
                'development_audit_sha256': freeze_v22.sha256_file(dev),
                'central_is_declared_configuration': True, 'profiles_chosen_by_result': False}
    record = freeze_v22.build_freeze(ROOT / 'configs/v2_2.yaml', evidence)
    freeze_v22.write_freeze(record)
    print(record['freeze_sha256'])


if __name__ == '__main__':
    main(sys.argv[1])
