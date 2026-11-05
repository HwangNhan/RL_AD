"""R3: generate ADSynth graphs over a small parameter grid and measure each one the same way (`r3_dataset_metrics.measure`).

    python scripts/r3_adsynth_sweep.py <ADSynth dir> outputs/review3/ad_medium_v2_params.json outputs/review3/sweep

ADSynth's own code is run unchanged (`python -m adsynth`, commands on stdin, PYTHONUTF8=1), one fresh process per grid point, all with the base file's seed so
that only the swept parameters differ. Each export is moved out of ADSynth's `generated_datasets/` into the sweep folder, measured, and deleted (the params file,
its hash and the export's hash are kept; the structure regenerates from the same params and seed). One JSON line per grid point goes to `sweep.jsonl`.
"""
from __future__ import annotations

import itertools
import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))

from r3_build_graph import sha256  # noqa: E402
from r3_dataset_metrics import measure  # noqa: E402

GRID = {'perc_misconfig_nesting_groups': (0, 2), 'perc_misconfig_permissions': (10, 20, 30), 'perc_misconfig_sessions': (10, 20),
        'perc_misconfig_permissions_on_groups': (5, 10)}


def generate(adsynth, params_path):
    out_dir = adsynth / 'generated_datasets'
    before = set(out_dir.glob('*.json'))
    env = {**os.environ, 'PYTHONUTF8': '1'}
    commands = f'setparams {params_path.resolve()}\ngenerate\nexit\n'
    started = time.perf_counter()
    run = subprocess.run([sys.executable, '-m', 'adsynth'], cwd=adsynth, input=commands, text=True, capture_output=True, env=env, timeout=600)
    new = sorted(set(out_dir.glob('*.json')) - before)
    if run.returncode != 0 or len(new) != 1:
        raise RuntimeError(f'ADSynth failed (code {run.returncode}, new files {len(new)}): {run.stderr[-800:]}')
    return new[0], round(time.perf_counter() - started, 2)


def main(adsynth, base, folder):
    adsynth, folder = Path(adsynth), Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    base_params = json.loads(Path(base).read_text(encoding='utf-8'))
    with open(folder / 'sweep.jsonl', 'a', encoding='utf-8') as log:
        for values in itertools.product(*GRID.values()):
            setting = dict(zip(GRID, values))
            tag = 'n{}_p{}_s{}_g{}'.format(*values)
            params = json.loads(json.dumps(base_params))
            for key, value in setting.items():
                params[key]['Customized'] = value
                params[key]['Low'] = value
            params['graph_name'] = f'r3_sweep_{tag}'
            params_path = folder / f'{tag}_params.json'
            params_path.write_text(json.dumps(params, indent=2, ensure_ascii=False), encoding='utf-8')
            row = {'tag': tag, 'setting': setting, 'seed': params.get('seed'), 'params_sha256': sha256(params_path)}
            try:
                raw, seconds = generate(adsynth, params_path)
                export = folder / f'{tag}.jsonl'
                raw.replace(export)
                row.update(generate_seconds=seconds, metrics=measure(export, inherit=True))
                export.unlink()
            except Exception as error:  # recorded, never hidden
                row['error'] = repr(error)
            log.write(json.dumps(row, ensure_ascii=False, default=str) + '\n')
            log.flush()
            m = row.get('metrics', {})
            print(json.dumps({'tag': tag, 'error': row.get('error'), **{k: m.get(k) for k in (
                'nodes', 'actions', 'privileged_pct', 'eligible_entries', 'regular_reach_pct', 'regular_reach_hist', 'marked_reaching_target',
                'peak_working_set_mib')}}), flush=True)


if __name__ == '__main__':
    main(*sys.argv[1:4])
