"""Deterministic cache identity for the isolated v4 upload mode."""
import hashlib
import json


def cache_key(*,dataset_sha256,model_version,goal,entry,target,config_sha256,source_sha256,horizon_cap,seed,manifest_seed,profile_sha256='FULL_PROFILE',
              contract=None):
    """contract=None reproduces the v1 key exactly; a demo contract dict (version, horizon, greedy versions) is pinned
    in a v2 key, so a result of another contract (e.g. the adaptive H=d*+1 demo) can never be a cache hit."""
    values={'schema':'goal-a-v4-upload-cache-v1','dataset_sha256':dataset_sha256,'model_version':model_version,
            'goal':goal,'entry':entry,'target':target,'config_sha256':config_sha256,'source_sha256':source_sha256,
            'horizon_cap':horizon_cap,'seed':seed,'manifest_seed':manifest_seed,'profile_sha256':profile_sha256}
    if contract is not None:
        values.update(schema='goal-a-v4-upload-cache-v2',demo_contract=dict(contract))
    body=json.dumps(values,sort_keys=True,separators=(',',':'),allow_nan=False).encode('utf8')
    return hashlib.sha256(body).hexdigest()


def classify_termination(exit_code, marker, has_verified_result, error):
    if marker in ('timeout','memory_guard','external_termination'):
        return marker
    if exit_code==0 and has_verified_result:
        return 'completed'
    if exit_code!=0 and isinstance(error,dict) and error.get('code')=='worker_exception':
        return 'python_exception'
    return 'unknown'
