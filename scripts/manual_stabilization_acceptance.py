"""Exactly one approved offline manual request through the production HTTP API.

An exclusive marker prevents rerunning this acceptance. No retries of POST, uploads, tuning or AD access.
"""
import hashlib
from http.client import HTTPConnection
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
AUDIT = ROOT / 'outputs/manual_parser_stabilization/20261027_implementation'


def write(name, value):
    (AUDIT / name).write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')


def main():
    report = json.loads((AUDIT / 'graph_diff.json').read_text(encoding='utf-8'))
    assert not report['live_run_blocker'] and report['other_relations_unchanged']
    source = ROOT / report['source_zip']
    source_hash = hashlib.sha256(source.read_bytes()).hexdigest()
    assert source_hash == report['source_zip_sha256']
    payload = {'datasetId': report['dataset_id'], 'entry': report['entry'], 'target': report['target'],
               'goalMode': 'OBJECT_CONTROL', 'horizon': 8}
    before = {'request': payload, 'budget_seconds': 600, 'source_zip_sha256': source_hash,
              'parser_version': report['parser_version'], 'training_policy': report['training_policy'],
              'goal_horizon_source': 'existing UnifiedAnalyzeRequest defaults: OBJECT_CONTROL / horizon 8',
              'prerequisites': 'focused backend/frontend, source locks, A3 integrity, protected hashes and graph diff passed'}
    with (AUDIT / 'live_run_started.json').open('x', encoding='utf-8') as handle:
        json.dump(before, handle, indent=2)
    with socket.socket() as listener:
        listener.bind(('127.0.0.1', 0))
        port = listener.getsockname()[1]
    def request(method, path, body=None):
        connection = HTTPConnection('127.0.0.1', port, timeout=60)
        try:
            connection.request(method, path, body=json.dumps(body) if body is not None else None,
                               headers={'Content-Type': 'application/json'})
            response = connection.getresponse()
            return response.status, json.loads(response.read())
        finally:connection.close()
    summary = {**before, 'post_count': 0, 'api_port': port}
    process = None
    terminal = False
    try:
        with (AUDIT / 'acceptance_server.log').open('xb') as log:
            command = [sys.executable, '-m', 'uvicorn', 'rladpath.api.service:app', '--host', '127.0.0.1',
                       '--port', str(port), '--interface', 'asgi3', '--ws', 'none']
            process = subprocess.Popen(command, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT,
                env={**os.environ, 'PYTHONPATH': str(ROOT / 'src')},
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
            summary['api_pid'] = process.pid
            ready = time.monotonic() + 20
            while True:
                try:
                    code, _ = request('GET', '/api/health')
                    if code == 200:break
                except OSError:pass
                if process.poll() is not None or time.monotonic() > ready:raise RuntimeError('API startup failed')
                time.sleep(.2)
            _, history = request('GET', '/api/analysis/history?limit=100')
            assert not any(row['status'] == 'running' for row in history['runs'])
            summary['post_count'] = 1
            code, started = request('POST', '/api/analysis', payload)
            summary['http_start'] = code
            summary['start_response'] = started
            write('live_run_summary.json', summary)
            if code != 202:raise RuntimeError(f'Admission returned {code}: {started}')
            run_id = started['runId']
            summary['runId'] = run_id
            until = time.monotonic() + 620
            observations = []
            while True:
                code, status = request('GET', '/api/analysis/' + run_id)
                assert code == 200
                observations.append({'elapsed_seconds': status.get('elapsedSeconds'), 'status': status['status'],
                                     'progress': status.get('progress')})
                write('live_progress.json', observations)
                if status['status'] != 'running':
                    terminal = True
                    break
                if time.monotonic() > until:raise RuntimeError('Supervision did not produce a terminal state within budget + grace')
                time.sleep(2)
            summary['terminal'] = status
            if status['status'] == 'completed':
                code, result = request('GET', '/api/analysis/' + run_id + '/result')
                assert code == 200
                summary['result'] = result
            summary['timing'] = json.loads((ROOT / 'outputs/v2_2/api_jobs' / run_id / 'timing.json').read_text()) if (
                ROOT / 'outputs/v2_2/api_jobs' / run_id / 'timing.json').is_file() else None
            summary['source_zip_sha256_after'] = hashlib.sha256(source.read_bytes()).hexdigest()
            assert summary['source_zip_sha256_after'] == source_hash
            # Wait only for the already-owned completed worker to be reaped, never start another run.
            time.sleep(6)
    except Exception as error:
        summary['error'] = f'{type(error).__name__}: {error}'
        raise
    finally:
        # Never stop an API while its worker might still be running. On an uncertain response leave it supervised.
        if process is not None and (terminal or summary['post_count'] == 0):
            process.terminate();process.wait(timeout=10)
            summary['api_stopped'] = True
        else:summary['api_stopped'] = False
        write('live_run_summary.json', summary)
        print(json.dumps({k: summary.get(k) for k in ('runId', 'post_count', 'http_start', 'error', 'api_stopped')}), flush=True)


if __name__ == '__main__':main()
