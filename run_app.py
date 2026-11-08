"""Run the local RL-ADPath UI and Python service together; stop both with Ctrl+C."""
import argparse
import importlib.util
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import time
import urllib.request
import webbrowser

ROOT=Path(__file__).resolve().parent

def own_process_tree():
    """Windows: put this process in a job object that kills its members when it closes, so closing the window or a crash leaves no worker behind.
    Children inherit the job. Anywhere else, or if the call is refused, the stop logic below still runs."""
    if os.name!='nt':return None
    import ctypes
    from ctypes import wintypes
    class Basic(ctypes.Structure):
        _fields_=[('PerProcessUserTimeLimit',ctypes.c_int64),('PerJobUserTimeLimit',ctypes.c_int64),('LimitFlags',wintypes.DWORD),('MinimumWorkingSetSize',ctypes.c_size_t),('MaximumWorkingSetSize',ctypes.c_size_t),
                  ('ActiveProcessLimit',wintypes.DWORD),('Affinity',ctypes.c_size_t),('PriorityClass',wintypes.DWORD),('SchedulingClass',wintypes.DWORD)]
    class Io(ctypes.Structure):
        _fields_=[(name,ctypes.c_uint64) for name in ('ReadOperationCount','WriteOperationCount','OtherOperationCount','ReadTransferCount','WriteTransferCount','OtherTransferCount')]
    class Extended(ctypes.Structure):
        _fields_=[('BasicLimitInformation',Basic),('IoInfo',Io),('ProcessMemoryLimit',ctypes.c_size_t),('JobMemoryLimit',ctypes.c_size_t),('PeakProcessMemoryUsed',ctypes.c_size_t),('PeakJobMemoryUsed',ctypes.c_size_t)]
    kernel=ctypes.WinDLL('kernel32',use_last_error=True)
    kernel.CreateJobObjectW.restype=wintypes.HANDLE
    kernel.GetCurrentProcess.restype=wintypes.HANDLE
    kernel.SetInformationJobObject.argtypes=[wintypes.HANDLE,ctypes.c_int,ctypes.c_void_p,wintypes.DWORD]
    kernel.AssignProcessToJobObject.argtypes=[wintypes.HANDLE,wintypes.HANDLE]
    job=kernel.CreateJobObjectW(None,None)
    if not job:return None
    info=Extended();info.BasicLimitInformation.LimitFlags=0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    if not kernel.SetInformationJobObject(job,9,ctypes.byref(info),ctypes.sizeof(info)) or not kernel.AssignProcessToJobObject(job,kernel.GetCurrentProcess()):return None
    return job


def stop_tree(child):
    """terminate() on Windows stops only the named process, which left the reloader's worker holding the port."""
    if child.poll() is not None:return
    if os.name=='nt':
        subprocess.run(['taskkill','/PID',str(child.pid),'/T','/F'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,check=False)
    else:child.terminate()
    try:child.wait(timeout=8)
    except subprocess.TimeoutExpired:child.kill();child.wait(timeout=5)


def free_port(port):
    with socket.socket() as probe:
        try:probe.bind(('127.0.0.1',port))
        except OSError as exc:raise RuntimeError(f'Port {port} is already in use. Keep the existing process or select different --port / --api-port.') from exc

# import name -> pip package (requirements.txt). Checked before anything is started.
REQUIRED_PYTHON={'fastapi':'fastapi','uvicorn':'uvicorn','networkx':'networkx','yaml':'PyYAML','psutil':'psutil'}
# Runs in a separate interpreter: imports the API exactly as uvicorn will, then runs the read-only V4 integrity verifier.
# Importing must not start threads; nothing here trains, spawns a worker, or writes history/cache/evidence.
_IMPORT_PROBE='''import sys,threading
sys.dont_write_bytecode=True
sys.path.insert(0,'src')
import rladpath.api.main as m
assert m.app is not None,'rladpath.api.main.app is None'
extra=[t.name for t in threading.enumerate() if t is not threading.main_thread()]
if extra:raise SystemExit('importing the API started threads: '+', '.join(extra))
from rladpath.api.goal_a_v4_integrity import IntegrityError,verify_release
try:verify_release()
except IntegrityError as e:raise SystemExit('research results integrity failed: '+e.reason)
print('ok')
'''


def check_python(timeout):
    missing=sorted({pkg for module,pkg in REQUIRED_PYTHON.items() if importlib.util.find_spec(module) is None})
    if missing:raise RuntimeError('Missing Python packages: '+', '.join(missing)+'. Run: python -m pip install -r requirements.txt')
    env={**os.environ,'PYTHONDONTWRITEBYTECODE':'1','PYTHONIOENCODING':'utf-8'}
    try:done=subprocess.run([sys.executable,'-c',_IMPORT_PROBE],cwd=ROOT,env=env,capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=timeout,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    except subprocess.TimeoutExpired as exc:raise RuntimeError(f'Importing the API and verifying results did not finish within {timeout} s.') from exc
    if done.returncode!=0 or done.stdout.strip()!='ok':
        detail=(done.stderr.strip().splitlines() or done.stdout.strip().splitlines() or ['no output'])[-1]
        raise RuntimeError(f'API import check failed: {detail}')


def main():
    parser=argparse.ArgumentParser(description='Start the RL-ADPath interface and Python processor. Ctrl+C stops only processes started here.')
    parser.add_argument('--port',type=int,default=5173)
    parser.add_argument('--api-port',type=int,default=8000)
    parser.add_argument('--open',action='store_true',help='Open the interface in your browser after startup')
    parser.add_argument('--check',action='store_true',help='Check dependencies, API import, results integrity and ports without starting anything')
    parser.add_argument('--check-timeout',type=int,default=120,help='Seconds allowed for the API import + integrity check (default 120)')
    args=parser.parse_args()
    children=[];logs=[]
    try:
        if args.port==args.api_port or not all(1<=p<=65535 for p in [args.port,args.api_port]):raise RuntimeError('Choose distinct valid port numbers.')
        node=shutil.which('node')
        if not node:raise RuntimeError('Node.js is not available in PATH.')
        vite=ROOT/'frontend/node_modules/vite/bin/vite.js'
        if not vite.is_file():raise RuntimeError('Frontend dependencies are missing. Run npm.cmd ci in frontend first.')
        free_port(args.port);free_port(args.api_port)
        if args.check:
            check_python(args.check_timeout)
            print('Ready: Python packages, API import, research results integrity, frontend dependencies and ports.');return 0
        if any(importlib.util.find_spec(module) is None for module in REQUIRED_PYTHON):check_python(args.check_timeout)  # names what is missing
        job=own_process_tree()  # kept open for the whole run: closing it is what ends the tree
        from datetime import datetime,timezone
        from uuid import uuid4
        folder=ROOT/'outputs/app_sessions'/(datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'_'+uuid4().hex[:8]);folder.mkdir(parents=True)
        env={**os.environ,'PYTHONDONTWRITEBYTECODE':'1','PYTHONIOENCODING':'utf-8','RLADPATH_API_URL':f'http://127.0.0.1:{args.api_port}'}
        commands=[('python',[sys.executable,'-m','uvicorn','rladpath.api.main:app','--app-dir','src','--reload','--reload-dir','src','--host','127.0.0.1','--port',str(args.api_port)],ROOT),('frontend',[node,str(vite),'--host','127.0.0.1','--port',str(args.port),'--strictPort'],ROOT/'frontend')]
        for name,command,cwd in commands:
            log=(folder/(name+'.log')).open('w',encoding='utf-8');logs.append(log)
            children.append(subprocess.Popen(command,cwd=cwd,env=env,stdout=log,stderr=subprocess.STDOUT,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0)))
        for _ in range(80):
            if any(child.poll() is not None for child in children):raise RuntimeError(f'A service stopped during startup. See logs: {folder}')
            try:
                for url in [f'http://127.0.0.1:{args.api_port}/api/health',f'http://127.0.0.1:{args.port}']:
                    urllib.request.urlopen(url,timeout=1).close()
                break
            except OSError:time.sleep(.25)
        else:raise RuntimeError(f'Startup timed out. See logs: {folder}')
        url=f'http://127.0.0.1:{args.port}/grounded'
        print(f'RL-ADPath: {url}\nPython processor is ready. Press Ctrl+C to stop both services.\nLogs: {folder}',flush=True)
        if args.open:webbrowser.open(url)
        while all(child.poll() is None for child in children):time.sleep(.5)
        raise RuntimeError(f'A service stopped. See logs: {folder}')
    except KeyboardInterrupt:
        print('\nStopping RL-ADPath services started by this command.');return 0
    except (OSError,RuntimeError) as exc:
        print(str(exc),file=sys.stderr);return 1
    finally:
        for child in reversed(children):stop_tree(child)
        for log in logs:log.close()

if __name__=='__main__':raise SystemExit(main())
