"""run_app.py --check: names what is missing, bounds the import probe, never reports Ready after a failed check."""
import socket
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import run_app  # noqa: E402


def _free_ports(n):
    sockets = [socket.socket() for _ in range(n)]
    try:
        for s in sockets:
            s.bind(('127.0.0.1', 0))
        return [s.getsockname()[1] for s in sockets]
    finally:
        for s in sockets:
            s.close()


def test_requirements_declare_every_checked_package():
    declared = {line.split('==')[0].strip().lower() for line in (ROOT / 'requirements.txt').read_text(encoding='utf-8').splitlines()
                if line.strip() and not line.startswith(('#', '-'))}
    assert {pkg.lower() for pkg in run_app.REQUIRED_PYTHON.values()} <= declared
    assert 'psutil' in declared and 'pytest' not in declared  # runtime only; tests in requirements-dev.txt


def test_missing_package_is_named(monkeypatch):
    real = run_app.importlib.util.find_spec
    monkeypatch.setattr(run_app.importlib.util, 'find_spec', lambda name, *a: None if name == 'psutil' else real(name, *a))
    with pytest.raises(RuntimeError, match=r'Missing Python packages: psutil\. Run: python -m pip install -r requirements.txt'):
        run_app.check_python(5)


def test_import_failure_reports_last_error_line(monkeypatch):
    monkeypatch.setattr(run_app.subprocess, 'run', lambda *a, **k: subprocess.CompletedProcess(a, 1, '', 'Traceback\nModuleNotFoundError: x'))
    with pytest.raises(RuntimeError, match='API import check failed: ModuleNotFoundError: x'):
        run_app.check_python(5)


def test_import_probe_timeout_is_reported(monkeypatch):
    def slow(*a, **k):
        raise subprocess.TimeoutExpired(a[0], k['timeout'])
    monkeypatch.setattr(run_app.subprocess, 'run', slow)
    with pytest.raises(RuntimeError, match='did not finish within 7 s'):
        run_app.check_python(7)


def test_real_import_probe_passes_and_verifies_results():
    run_app.check_python(180)  # real subprocess: imports rladpath.api.main, no threads, verify_release() passes


def test_check_never_prints_ready_after_a_failure(monkeypatch, capsys):
    ui, api = _free_ports(2)
    monkeypatch.setattr(run_app, 'check_python', lambda timeout: (_ for _ in ()).throw(RuntimeError('API import check failed: boom')))
    monkeypatch.setattr(sys, 'argv', ['run_app.py', '--check', '--port', str(ui), '--api-port', str(api)])
    assert run_app.main() == 1
    out = capsys.readouterr()
    assert 'Ready' not in out.out
    if (ROOT / 'frontend/node_modules/vite/bin/vite.js').is_file():
        assert 'boom' in out.err  # the Python check ran last and its failure is what the user sees
    else:
        assert 'Frontend dependencies are missing' in out.err


def test_check_reports_ready_only_after_all_checks(monkeypatch, capsys):
    if not (ROOT / 'frontend/node_modules/vite/bin/vite.js').is_file():
        pytest.skip('frontend/node_modules not installed in this workspace')
    ui, api = _free_ports(2)
    calls = []
    monkeypatch.setattr(run_app, 'check_python', lambda timeout: calls.append(timeout))
    monkeypatch.setattr(sys, 'argv', ['run_app.py', '--check', '--port', str(ui), '--api-port', str(api), '--check-timeout', '33'])
    assert run_app.main() == 0
    assert calls == [33] and capsys.readouterr().out.startswith('Ready:')


def test_check_fails_on_busy_port(monkeypatch, capsys):
    if not (ROOT / 'frontend/node_modules/vite/bin/vite.js').is_file():
        pytest.skip('frontend/node_modules not installed in this workspace')
    with socket.socket() as busy:
        busy.bind(('127.0.0.1', 0))
        busy.listen()
        api = busy.getsockname()[1]
        ui = _free_ports(1)[0]
        monkeypatch.setattr(sys, 'argv', ['run_app.py', '--check', '--port', str(ui), '--api-port', str(api)])
        assert run_app.main() == 1
    assert 'already in use' in capsys.readouterr().err
