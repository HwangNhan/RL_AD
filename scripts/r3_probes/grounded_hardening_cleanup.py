"""grounded_release_hardening_v1 cleanup. Removes only the brief's reproducible targets.

python scripts/r3_probes/grounded_hardening_cleanup.py plan     writes CLEANUP_PLAN.md, deletes nothing
python scripts/r3_probes/grounded_hardening_cleanup.py apply    deletes what the plan lists, writes cleanup_result.json

Never changes permissions: what the current account cannot delete is reported and left in place.
"""
import json
import os
from pathlib import Path
import shutil
import stat
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'outputs/review3/grounded_release_hardening_v1'
TARGETS = [
    ('frontend/node_modules', 'Dependency đã cài, phụ thuộc nền tảng', 'npm ci'),
    ('frontend/dist', 'Bản build frontend', 'npm run build'),
    ('.runtime', 'Thư mục tạm của test và runtime', 'Test và ứng dụng tạo lại'),
    ('tmp/pdfs/review2_slides', 'Ảnh QA tạm đã render', 'Render lại từ tài liệu nguồn'),
    ('outputs/app_sessions', 'Log của launcher', 'Mỗi phiên tạo mới'),
    ('outputs/reward_reference_v1/speed_bench_20261103T094426Z/run_v2/.A_states.jsonl.ruzamx', 'File tạm mồ côi', 'Không cần'),
]
SKIP_WALK = {'.git', 'node_modules', '.runtime'}
# Never removed as a whole. A __pycache__ below them is still only bytecode.
PROTECTED = ['.git', 'A3', 'src', 'tests', 'scripts', 'configs', 'datasets', 'outputs/reward_reference_v1', 'outputs/reward_reference_v2_grounded', 'outputs/v2', 'outputs/v2_1',
             'outputs/v2_2', 'outputs/review3/final_submission_v1', 'outputs/review3/final_delivery_v1', 'outputs/review3/rl_final_integration_v1']


def long(path):
    text = str(Path(path).resolve())
    return '\\\\?\\' + text if os.name == 'nt' and not text.startswith('\\\\?\\') else text


def measure(path):
    """(bytes, files, unreadable directories), without following links."""
    total, files, denied = 0, 0, []
    if os.path.isfile(long(path)):
        return os.path.getsize(long(path)), 1, []
    for base, dirs, names in os.walk(long(path), onerror=lambda e: denied.append(str(e.filename).replace('\\\\?\\', ''))):
        dirs[:] = [d for d in dirs if not os.path.islink(os.path.join(base, d))]
        for name in names:
            try:
                total += os.lstat(os.path.join(base, name)).st_size
                files += 1
            except OSError:
                pass
    return total, files, denied


def bytecode():
    """Every __pycache__ directory and stray .pyc outside the walk's skipped trees."""
    caches, strays, denied = [], [], []
    for base, dirs, names in os.walk(long(ROOT), onerror=lambda e: denied.append(str(e.filename).replace('\\\\?\\', ''))):
        rel_base = Path(base.replace('\\\\?\\', ''))
        dirs[:] = [d for d in dirs if d not in SKIP_WALK or rel_base != ROOT and d not in ('.git', 'node_modules')]
        for d in list(dirs):
            if d == '__pycache__':
                caches.append(rel_base / d)
                dirs.remove(d)
        strays += [rel_base / n for n in names if n.endswith('.pyc')]
    return caches, strays, denied


def evidence_paths():
    manifest = json.loads((ROOT / 'outputs/review3/rl_final_integration_v1/FINAL_EVIDENCE_MANIFEST.json').read_text(encoding='utf-8'))
    return {f['path'] for f in manifest['files']}


def check_safe(rel):
    """Refuse anything that is, or contains, a protected or evidence path."""
    rel = Path(rel).as_posix()
    assert not rel.startswith('..') and not Path(rel).is_absolute(), rel
    for keep in PROTECTED:
        assert rel != keep and not keep.startswith(rel + '/'), f'{rel} would remove protected {keep}'
    for keep in evidence_paths():
        assert keep != rel and not keep.startswith(rel + '/'), f'{rel} would remove evidence {keep}'
    assert not rel.endswith('.py'), rel


def rows():
    out = []
    for rel, why, recovery in TARGETS:
        check_safe(rel)
        path = ROOT / rel
        exists = os.path.lexists(long(path))
        size, files, denied = measure(path) if exists else (0, 0, [])
        out.append({'path': rel, 'exists': exists, 'bytes': size, 'files': files, 'denied': denied, 'why': why, 'recovery': recovery})
    return out


def mib(n):
    return f'{n / 1048576:,.1f}'.replace(',', '§').replace('.', ',').replace('§', '.')


def plan():
    table, (caches, strays, denied) = rows(), bytecode()
    cache_rows = []
    for c in caches:
        rel = c.relative_to(ROOT).as_posix()
        check_safe(rel)
        cache_rows.append((rel, *measure(c)[:2]))
    stray_rows = [(s.relative_to(ROOT).as_posix(), os.path.getsize(long(s))) for s in strays]
    for rel, _ in stray_rows:
        check_safe(rel)
    lines = ['# Kế hoạch dọn file', '', f"Lập lúc {time.strftime('%Y-%m-%d %H:%M:%S %z')}, trước khi xóa. Chưa xóa gì khi lập file này.", '',
             '| Đường dẫn | Tồn tại | Dung lượng (MiB) | File | Lý do | Cách tạo lại |', '|---|---|---:|---:|---|---|']
    for r in table:
        lines.append(f"| `{r['path']}` | {'Có' if r['exists'] else '**Không**'} | {mib(r['bytes'])} | {r['files']} | {r['why']} | {r['recovery']} |")
    cache_bytes = sum(b for _, b, _ in cache_rows)
    lines.append(f"| `__pycache__/` ({len(cache_rows)} thư mục, ngoài `.runtime`) | Có | {mib(cache_bytes)} | {sum(f for *_, f in cache_rows)} | Bytecode Python | Tự tạo lại |")
    lines.append(f"| `*.pyc` lẻ ({len(stray_rows)} file) | {'Có' if stray_rows else 'Không'} | {mib(sum(b for _, b in stray_rows))} | {len(stray_rows)} | Bytecode Python | Tự tạo lại |")
    total = sum(r['bytes'] for r in table) + cache_bytes + sum(b for _, b in stray_rows)
    lines += ['', f'**Tổng đo được: {mib(total)} MiB.**', '', '## Không đọc được khi đo', '']
    unread = sorted({d for r in table for d in r['denied']} | set(denied))
    lines += [f'- `{d}`' for d in unread] or ['Không có.']
    lines += ['', 'Thư mục không đọc được không tính vào dung lượng. Không đổi quyền; nếu không xóa được thì báo lại.', '', '## Rào an toàn', '',
              'Script từ chối mọi đích là, hoặc chứa, các đường dẫn sau: ' + ', '.join(f'`{p}`' for p in PROTECTED) + ', và 26 file trong evidence manifest. Không xóa file `.py`. Không dùng `git clean`, `git reset` hay `checkout`.',
              '', '## Thư mục `__pycache__` sẽ xóa', '']
    lines += [f'- `{rel}` ({mib(b)} MiB)' for rel, b, _ in cache_rows] or ['Không có.']
    if stray_rows:
        lines += ['', '## File `.pyc` lẻ sẽ xóa', ''] + [f'- `{rel}`' for rel, _ in stray_rows]
    (OUT / 'CLEANUP_PLAN.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    print(f'{len(table)} targets, {len(cache_rows)} __pycache__, {len(stray_rows)} stray .pyc, {mib(total)} MiB; unreadable: {unread}')


def remove(path):
    """(bytes freed, leftover error text or None). Clears only the read-only flag, which is no change of ownership or ACL."""
    errors = []

    def handler(func, target, exc):
        try:
            os.chmod(target, stat.S_IWRITE)
            func(target)
        except OSError as error:
            errors.append(f'{type(error).__name__}: {str(target).replace(chr(92) * 2 + "?" + chr(92), "")}')
    target = long(path)
    if os.path.isdir(target) and not os.path.islink(target):
        shutil.rmtree(target, onexc=handler)
    else:
        try:
            os.unlink(target)
        except OSError as error:
            errors.append(f'{type(error).__name__}: {path}')
    return errors


def apply():
    results = []
    caches, strays, _ = bytecode()
    work = [(ROOT / r[0]) for r in TARGETS] + caches + strays
    for path in work:
        rel = path.relative_to(ROOT).as_posix()
        check_safe(rel)
        if not os.path.lexists(long(path)):
            results.append({'path': rel, 'before_bytes': 0, 'after_bytes': 0, 'status': 'not_present', 'errors': []})
            continue
        before = measure(path)[0]
        errors = remove(path)
        left = os.path.lexists(long(path))
        after = measure(path)[0] if left else 0
        results.append({'path': rel, 'before_bytes': before, 'after_bytes': after, 'status': 'partly_removed' if left else 'removed', 'errors': errors[:10], 'error_count': len(errors)})
    freed = sum(r['before_bytes'] - r['after_bytes'] for r in results)
    (OUT / 'cleanup_result.json').write_text(json.dumps({'applied': time.strftime('%Y-%m-%d %H:%M:%S %z'), 'freed_bytes': freed, 'results': results}, indent=1, ensure_ascii=False), encoding='utf-8')
    print('freed', mib(freed), 'MiB')
    for r in results:
        if r['status'] != 'removed' and not r['path'].endswith('__pycache__'):
            print(r['status'], r['path'], r['errors'][:2])


if __name__ == '__main__':
    {'plan': plan, 'apply': apply}[sys.argv[1]]()
