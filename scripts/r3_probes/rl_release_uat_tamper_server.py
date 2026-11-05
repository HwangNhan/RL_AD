"""rl_release_uat_v1: backend for the failure cases that need other limits, always over real HTTP.

Same app and worker; only three module settings differ, and only in this process:
  * the evidence manifest is a COPY in the scratch directory with one wrong SHA (the real evidence is never written);
  * the upload byte limit is small, to exercise 413 without sending 128 MiB;
  * the job timeout is small, to exercise the timeout path.

    python scripts/r3_probes/rl_release_uat_tamper_server.py <port> <scratch_dir>
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'src'))

import uvicorn  # noqa: E402

from rladpath.api import grounded_v2_api as gapi  # noqa: E402
from rladpath.api import service  # noqa: E402


def main(port, scratch):
    scratch = Path(scratch)
    manifest = json.loads(gapi.EVIDENCE_MANIFEST.read_text(encoding='utf-8'))
    for record in manifest['files']:
        if record['path'].endswith('main_benchmark.csv'):
            record['sha256'] = '0' * 64
    fake = scratch / 'tampered_evidence_manifest.json'
    fake.write_text(json.dumps(manifest), encoding='utf-8')
    gapi.EVIDENCE_MANIFEST = fake
    service.MAX_UPLOAD_BYTES = 1024
    gapi.TIMEOUT_SECONDS = 0.3
    uvicorn.run(service.app, host='127.0.0.1', port=int(port), log_level='warning')


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
