"""Worker of the Automatic dataset overview (contract goal-a-v4-dataset-overview-v1). Runs in its own supervised process.

Per-pair results are written (atomically) to the shared pair store before the next pair starts, so a crash, a guard
kill or a cancel never loses finished pairs, and a resume continues from the first pair without a stored result. The
final overview.json is written only after its aggregate; its digest marker is written last.
"""
import json
from pathlib import Path
import sys
import time
import traceback

from rladpath.env.goal_a_v4.facts import facts_from_sharphound

from .grounded_v4_api import _object_digest, _write_json
from .grounded_v4_sharphound_policy import tolerate_dangling_base_containment
from . import grounded_v4_overview as ov


def load_facts(dataset_path, dataset_id):
    data = json.loads(Path(dataset_path).read_text(encoding='utf8'))
    if data['datasetSha256'] != dataset_id or data['loadedSha256'] != _object_digest(data['loaded']):
        raise ValueError('uploaded dataset digest mismatch')
    view, warnings = tolerate_dangling_base_containment(data['loaded'])
    return facts_from_sharphound(view), warnings, data


def stored_records(scope, store, dataset_id):
    return {(p['entry'], p['target']): store.get(ov.pair_key(dataset_id, p['entry'], p['target'], scope['profile']))
            for p in scope['pairs']}


def finalize(directory, request, scope, store, run, warnings):
    directory = Path(directory)
    agg = ov.aggregate(scope, stored_records(scope, store, request['dataset_id']))
    state = ov.run_state(run, agg)
    value = {'overviewContract': ov.OVERVIEW_CONTRACT, 'overviewId': request['overview_id'], 'datasetSha256': request['dataset_id'],
             'state': state, 'run': run, 'aggregate': agg, 'topologyWarnings': warnings,
             'pairBudget': request['pair_budget'], 'runBudget': request['run_budget'],
             'scope': {k: v for k, v in scope.items() if k != 'pairs'}, 'finishedAt': time.time()}
    _write_json(directory / 'overview.json', value)
    _write_json(directory / 'overview.sha256.json', {'sha256': _object_digest(value)})
    _write_json(directory / 'state.json', {'state': state, 'run': run})
    return value


def execute(request, directory):
    directory = Path(directory)
    _write_json(directory / 'progress.json', {'stage': 'parsing'})
    facts, warnings, _ = load_facts(request['dataset_path'], request['dataset_id'])
    scope = ov.build_scope(facts, dataset_sha256=request['dataset_id'], user_scope=request.get('user_scope'))
    _write_json(directory / 'scope.json', scope)
    store = ov.PairStore(request['pair_store'], _write_json)
    cancel = lambda: (directory / 'cancel.json').exists()     # noqa: E731

    def progress(value):
        _write_json(directory / 'progress.json', {**value, 'updated': time.time()})
    run = ov.run_overview(facts, scope, dataset_sha256=request['dataset_id'], store=store,
                          pair_budget=request['pair_budget'], run_budget=request['run_budget'], cancel=cancel, progress=progress)
    value = finalize(directory, request, scope, store, run, warnings)
    progress({'stage': 'complete', 'state': value['state']})
    return value


def main():
    request_path = Path(sys.argv[1])
    directory = request_path.parent
    try:
        execute(json.loads(request_path.read_text(encoding='utf8')), directory)
    except Exception as error:
        traceback.print_exc()
        _write_json(directory / 'error.json', {'code': 'worker_exception', 'error_type': type(error).__name__, 'message': str(error)[:300]})
        raise


if __name__ == '__main__':
    main()
