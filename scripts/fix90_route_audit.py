"""Read-only route audit: backend route inventory, duplicates, and frontend API calls with no backend route.

    python scripts/fix90_route_audit.py OUT_DIR    -> OUT_DIR/route_inventory.json
"""
from __future__ import annotations

import json
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))

# Any quoted or templated literal starting with /api/ in production frontend code.
API_LITERAL = re.compile(r"""['"`](/api/[^'"`\s]*)""")


def backend_routes():
    from rladpath.api.main import app
    rows = []
    for route in app.routes:
        path = getattr(route, 'path', None)
        if not path:
            continue
        rows.append({'path': path, 'methods': sorted(getattr(route, 'methods', None) or []),
                     'name': getattr(route, 'name', None)})
    return rows


def as_pattern(path):
    """'/api/analysis/{run_id}/result' -> regex that also accepts a frontend `${...}` segment."""
    parts = []
    for segment in path.strip('/').split('/'):
        parts.append(r'[^/]+' if segment.startswith('{') else re.escape(segment))
    return re.compile('^/' + '/'.join(parts) + '$')


def frontend_calls():
    calls = []
    for file in sorted((ROOT / 'frontend/src').rglob('*.ts*')):
        rel = file.relative_to(ROOT).as_posix()
        if '/test/' in rel:
            continue
        for number, line in enumerate(file.read_text(encoding='utf-8').splitlines(), 1):
            for match in API_LITERAL.finditer(line):
                raw = match.group(1)
                # template pieces and query strings are not part of the route
                path = re.sub(r'\$\{[^}]*\}', 'X', raw).split('?')[0].rstrip('/')
                calls.append({'file': rel, 'line': number, 'literal': raw, 'path': path})
    return calls


def main(out_dir):
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    routes = backend_routes()
    counts = Counter((method, row['path']) for row in routes for method in row['methods'])
    duplicates = [{'method': m, 'path': p, 'count': n} for (m, p), n in sorted(counts.items()) if n > 1]
    patterns = [(row['path'], as_pattern(row['path'])) for row in routes if row['path'].startswith('/api/')]
    calls = frontend_calls()
    unmatched = []
    for call in calls:
        # A literal that ends at a template boundary (e.g. '/api/analysis/' + id) is a prefix, not a full path.
        prefix_only = call['literal'].endswith('/') or call['path'].endswith('X') and call['literal'].endswith('}')
        hits = [path for path, pattern in patterns if pattern.match(call['path'])]
        if not hits and prefix_only:
            hits = [path for path, _ in patterns if path.startswith(call['path'].rstrip('X'))]
        if not hits:
            unmatched.append(call)
    report = {'backend_route_count': len(routes), 'api_route_count': len(patterns), 'duplicates': duplicates,
              'frontend_api_literals': len(calls), 'frontend_calls_without_backend_route': unmatched,
              'routes': routes}
    (out / 'route_inventory.json').write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding='utf-8')
    print(f"routes={len(routes)} api={len(patterns)} duplicates={len(duplicates)} "
          f"frontend_literals={len(calls)} unmatched={len(unmatched)}")
    for row in unmatched:
        print(f"  UNMATCHED {row['file']}:{row['line']} {row['literal']}")
    for row in duplicates:
        print(f"  DUPLICATE {row['method']} {row['path']} x{row['count']}")
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1]))
