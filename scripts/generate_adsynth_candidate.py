"""Generate one ADSynth graph with a fixed seed without touching the ADSynth checkout.

The classic `generate` command is driven programmatically (MainMenu.do_setparams / do_generate) from a
temporary working directory, so ADSynth writes only inside that directory. The only change to the
generator input is the `seed` (and `graph_name`) field of a copy of a stock preset. Graph topology
follows the seed; GPO/OU object ids (uuid4) and timestamps are not seed-controlled.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from audit_adsynth_source import DEFAULT_SOURCE, generation_files  # noqa: E402

DRIVER = r'''
import sys
from adsynth.ADSynth import MainMenu
menu = MainMenu()
menu.do_setparams(sys.argv[1])
menu.do_generate("")
'''


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def source_fingerprint(source):
    files = generation_files(source)
    return hashlib.sha256('\n'.join(f"{f['path']}:{f['sha256']}" for f in files).encode()).hexdigest()


def generate(source, preset, seed, out_dir):
    out_dir = Path(out_dir)
    (out_dir / 'source').mkdir(parents=True, exist_ok=True)
    before = source_fingerprint(source)
    params = json.loads(Path(preset).read_text(encoding='utf-8'))
    params['seed'] = int(seed)
    params['graph_name'] = f"{params.get('graph_name', 'adsynth')}_seed{seed}"
    config_path = out_dir / f'generator_config_seed{seed}.json'
    config_path.write_text(json.dumps(params, indent=2), encoding='utf-8')
    command = [sys.executable, '-c', DRIVER, str(config_path)]
    env = {**os.environ, 'PYTHONHASHSEED': '0', 'PYTHONPATH': str(source), 'PYTHONDONTWRITEBYTECODE': '1'}
    with tempfile.TemporaryDirectory() as work:
        (Path(work) / 'generated_datasets').mkdir()
        shutil.copytree(source / 'data', Path(work) / 'data')  # ADSynth reads its name pools from <cwd>/data
        result = subprocess.run(command, cwd=work, env=env, capture_output=True, text=True, encoding='utf-8',
                                errors='replace')
        produced = sorted((Path(work) / 'generated_datasets').glob('*.json'))
        if result.returncode or len(produced) != 1:
            raise RuntimeError(f'generation failed (exit {result.returncode}, {len(produced)} outputs): '
                               f'{result.stderr[-1500:]}')
        target = out_dir / 'source' / produced[0].name
        shutil.copyfile(produced[0], target)
    after = source_fingerprint(source)
    if before != after:
        raise RuntimeError('ADSynth source changed during generation')
    receipt = {'seed': int(seed), 'preset': str(preset), 'preset_sha256': sha256(preset),
               'generator_config': config_path.name, 'generator_config_sha256': sha256(config_path),
               'command': 'python -c <MainMenu.do_setparams(config); MainMenu.do_generate("")> with '
                          'PYTHONHASHSEED=0, cwd=<temp dir>, PYTHONPATH=<ADSynth root>',
               'source_path': str(source), 'source_fingerprint_sha256': after, 'source_unchanged': True,
               'raw_json': target.name, 'raw_json_bytes': target.stat().st_size, 'raw_json_sha256': sha256(target),
               'seed_controls': 'topology and names; uuid4 object ids and timestamps are not seeded'}
    (out_dir / f'generation_receipt_seed{seed}.json').write_text(json.dumps(receipt, indent=2, sort_keys=True),
                                                                 encoding='utf-8')
    return receipt


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument('--source', type=Path, default=DEFAULT_SOURCE)
    parser.add_argument('--preset', type=Path, required=True)
    parser.add_argument('--seed', type=int, required=True)
    parser.add_argument('--out-dir', type=Path, required=True)
    args = parser.parse_args(argv)
    print(json.dumps(generate(args.source, args.preset, args.seed, args.out_dir), indent=2))


if __name__ == '__main__':
    main()
