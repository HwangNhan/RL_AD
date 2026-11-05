"""rl_release_uat_v1 section 4: READ-ONLY audit of the non-A3 SharpHound ZIPs. No training, no episode, nothing written to the repo
registry: each unique ZIP is imported through the real intake in a throw-away data root, then the path to a start/goal is checked.

    python scripts/r3_probes/rl_release_uat_dataset_audit.py <scratch_dir>           # writes release_uat_v1/uat_dataset_audit.json
    python scripts/r3_probes/rl_release_uat_dataset_audit.py --one <zip> <data_root>  # child: prints one JSON row
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import stat
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'outputs/review3/rl_final_integration_v1/release_uat_v1'
SKIP = ('test_tmp', 'pytest', 'node_modules', '.git/', 'dataset_trash', 'release_uat_v1', 'retired_a3', 'demo/data_root')
PER_ZIP_SECONDS = 240


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def is_a3(rel):
    u = rel.upper()
    return u.startswith('A3/') or 'A3_' in u or '/A3_SNAPSHOTS/' in u


def members(path):
    out, issues = {}, []
    with zipfile.ZipFile(path) as z:
        for i in z.infolist():
            n = i.filename.replace(chr(92), '/')
            if n.startswith('/') or '..' in n.split('/') or stat.S_ISLNK(i.external_attr >> 16):
                issues.append(i.filename)
                continue
            doc = json.loads(z.read(i).decode('utf-8-sig'))
            meta = doc.get('meta') or {}
            out[meta.get('type')] = len(doc.get('data') or [])
            if meta.get('type') == 'domains':
                domain = doc['data'][0]['Properties'].get('name')
                collector = meta.get('collectorversion')
                version = meta.get('version')
    return {'json': out, 'issues': issues, 'domain': domain, 'collector': collector, 'meta_version': version}


def one(zip_path, data_root):
    os.environ['RLADPATH_DATA_ROOT'] = str(Path(data_root).resolve())
    sys.path.insert(0, str(ROOT / 'src'))
    from rladpath.api import service
    from rladpath.env import membership_index
    from rladpath.experiment_v2 import grounded_analysis_v1 as ga
    service.UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
    source = Path(data_root) / Path(zip_path).name
    shutil.copyfile(zip_path, source)
    from rladpath.api.service import _admit_with_retry
    import asyncio
    from time import perf_counter
    dataset_id = asyncio.run(_admit_with_retry(source, perf_counter()))
    _, _, _, graph, actions = service.model(dataset_id)
    row = {'datasetId': dataset_id, 'nodes': graph.number_of_nodes(), 'edges': graph.number_of_edges(), 'actions': len(actions)}
    suggestions = service.scenarios(dataset_id, graph, actions)
    row['suggestions'] = [{k: s.get(k) for k in ('sourceId', 'sourceName', 'targetId', 'targetName', 'goalMode')} for s in suggestions[:5]]
    tasks = []
    with membership_index.fast_membership():
        for s in suggestions[:5]:
            try:
                env, _, sliced, d = ga.build_env(graph, actions, s['sourceId'], s['targetId'], s.get('goalMode') or 'OBJECT_CONTROL', 1)
                tasks.append({'entry': s['sourceId'], 'entryName': s.get('sourceName'), 'target': s['targetId'], 'targetName': s.get('targetName'),
                              'goalMode': s.get('goalMode') or 'OBJECT_CONTROL', 'dStar': d, 'sliceActions': len(sliced)})
            except ga.AnalysisError as e:
                tasks.append({'entry': s['sourceId'], 'target': s['targetId'], 'error': e.code})
    row['verifiedTasks'] = tasks
    print('@@' + json.dumps(row, ensure_ascii=False))


def main(scratch):
    scratch = Path(scratch)
    zips = sorted(p for p in ROOT.rglob('*.zip') if not any(s in p.as_posix() for s in SKIP))
    groups = {}
    for p in zips:
        groups.setdefault(sha(p), []).append(p.relative_to(ROOT).as_posix())
    rows = []
    for digest, paths in groups.items():
        rel = paths[0]
        row = {'sha256': digest, 'paths': paths, 'bytes': (ROOT / rel).stat().st_size, 'a3': any(is_a3(x) for x in paths)}
        try:
            row.update(members(ROOT / rel))
        except (ValueError, zipfile.BadZipFile, UnboundLocalError) as e:
            row['zip_error'] = f'{type(e).__name__}: {e}'
        collector = row.get('collector')
        row['class'] = 'real_sharphound' if collector else 'synthetic_converted_adsynth'
        if row['a3']:
            row['status'] = 'excluded_a3'
        elif row.get('domain') == 'AD.RLADPATH.COM':
            row['status'] = 'excluded_same_lab_as_a3'     # not named A3, but 329/340 objects are those of the A3 baseline
        elif 'ad_r3_sharphound' in rel:
            row['status'] = 'excluded_thesis_dataset'     # the holdout graph: never used for UAT
        else:
            data_root = scratch / digest[:12]
            data_root.mkdir(parents=True, exist_ok=True)
            env = {**os.environ, 'PYTHONDONTWRITEBYTECODE': '1', 'PYTHONIOENCODING': 'utf-8'}
            try:
                r = subprocess.run([sys.executable, __file__, '--one', str(ROOT / rel), str(data_root)], capture_output=True, text=True,
                                   encoding='utf-8', timeout=PER_ZIP_SECONDS, env=env, cwd=str(ROOT))
                line = next((x for x in r.stdout.splitlines() if x.startswith('@@')), None)
                if line:
                    row.update(json.loads(line[2:]))
                    row['status'] = 'importable'
                else:
                    row['status'] = 'import_failed'
                    row['stderr_tail'] = r.stderr[-300:]
            except subprocess.TimeoutExpired:
                row['status'] = f'timeout_{PER_ZIP_SECONDS}s'
            shutil.rmtree(data_root, ignore_errors=True)
        rows.append(row)
        print(rel[-50:], row.get('status'), row.get('nodes'), row.get('edges'), [(t.get('dStar'), t.get('error')) for t in row.get('verifiedTasks', [])], flush=True)
    (OUT / 'uat_dataset_audit.json').write_text(json.dumps(rows, indent=1, ensure_ascii=False), encoding='utf-8')


if __name__ == '__main__':
    if sys.argv[1] == '--one':
        one(sys.argv[2], sys.argv[3])
    else:
        main(sys.argv[1])
