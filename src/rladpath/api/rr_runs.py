"""Read-only API for rr-pipeline-v1 runs (rladpath.experiment_v2.rr_pipeline).

The runs root comes from the environment variable RLADPATH_RR_RUNS_DIR; unset -> 503 (nothing is created or guessed).
A run is served only after rr_pipeline.load_run accepted it: unknown id -> 404, invalid or altered artifact -> 409.
"""
from __future__ import annotations

import os

from fastapi import APIRouter, HTTPException

from rladpath.experiment_v2 import rr_pipeline

router = APIRouter()
ENV_VAR = 'RLADPATH_RR_RUNS_DIR'


@router.get('/api/rr/runs/{run_id}')
def get_rr_run(run_id: str):
    root = os.environ.get(ENV_VAR)
    if not root:
        raise HTTPException(status_code=503, detail=f'{ENV_VAR} is not configured')
    try:
        return rr_pipeline.load_run(root, run_id)
    except rr_pipeline.RunArtifactError as error:
        code = str(error).split(':')[0]
        raise HTTPException(status_code=404 if code in ('run_not_found', 'invalid_run_id') else 409, detail=str(error))
