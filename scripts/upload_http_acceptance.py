"""HTTP upload acceptance against an isolated test instance (RLADPATH_DATA_ROOT): fresh, then duplicate.

    python scripts/upload_http_acceptance.py BASE ZIP OUT_JSON
"""
import hashlib
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path
from time import perf_counter


def post(base, data, name):
    request = urllib.request.Request(base + '/api/datasets/upload', data=data, method='POST',
                                     headers={'Content-Type': 'application/zip', 'X-Upload-Filename': name})
    started = perf_counter()
    try:
        with urllib.request.urlopen(request, timeout=180) as response:
            return response.status, json.loads(response.read()), round(perf_counter() - started, 3)
    except urllib.error.HTTPError as error:
        body = error.read().decode()
        try:
            return error.code, json.loads(body), round(perf_counter() - started, 3)
        except ValueError:
            return error.code, {'raw': body[:500]}, round(perf_counter() - started, 3)


def main(base, zip_path, out):
    data = Path(zip_path).read_bytes()
    report = {'base': base, 'zip_sha256': hashlib.sha256(data).hexdigest(), 'steps': []}
    status, body, seconds = post(base, data, Path(zip_path).name)
    fresh_id = body.get('id') if isinstance(body, dict) else None
    report['steps'].append({'step': 'fresh_upload', 'status': status, 'seconds': seconds, 'dataset_id': fresh_id,
                            'nodes': body.get('nodeCount') if isinstance(body, dict) else None,
                            'body': body if status >= 400 else None})
    status2, body2, seconds2 = post(base, data, Path(zip_path).name)
    detail = (body2 or {}).get('detail') if isinstance(body2, dict) else None
    report['steps'].append({'step': 'duplicate_upload', 'status': status2, 'seconds': seconds2,
                            'existing_id': (detail or {}).get('datasetId') if isinstance(detail, dict) else None,
                            'body': body2 if status2 not in (409,) else None})
    status3, body3, seconds3 = post(base, b'PK\x03\x04 not a real archive', 'broken.zip')
    report['steps'].append({'step': 'invalid_zip', 'status': status3, 'seconds': seconds3,
                            'detail': str((body3 or {}).get('detail'))[:200]})
    with urllib.request.urlopen(base + '/api/datasets', timeout=60) as response:
        listed = [row['id'] for row in json.loads(response.read())]
    report['registry_after'] = listed
    report['pass'] = (status == 201 and bool(fresh_id) and status2 == 409
                      and report['steps'][1]['existing_id'] == fresh_id and status3 == 422 and listed == [fresh_id])
    Path(out).write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding='utf-8')
    for step in report['steps']:
        print(json.dumps({k: step[k] for k in step if k != 'body'}, ensure_ascii=False))
    print('registry_after', listed, 'PASS' if report['pass'] else 'FAIL')
    return 0 if report['pass'] else 1


if __name__ == '__main__':
    sys.exit(main(*sys.argv[1:4]))
