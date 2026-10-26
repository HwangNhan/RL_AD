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

def free_port(port):
    with socket.socket() as probe:
        try:probe.bind(('127.0.0.1',port))
        except OSError as exc:raise RuntimeError(f'Port {port} is already in use. Keep the existing process or select different --port / --api-port.') from exc

def main():
    parser=argparse.ArgumentParser(description='Start the RL-ADPath interface and Python processor. Ctrl+C stops only processes started here.')
    parser.add_argument('--port',type=int,default=5173)
    parser.add_argument('--api-port',type=int,default=8000)
    parser.add_argument('--open',action='store_true',help='Open the interface in your browser after startup')
    parser.add_argument('--check',action='store_true',help='Check requirements and ports without starting anything')
    args=parser.parse_args()
    children=[];logs=[]
    try:
        if args.port==args.api_port or not all(1<=p<=65535 for p in [args.port,args.api_port]):raise RuntimeError('Choose distinct valid port numbers.')
        node=shutil.which('node')
        if not node:raise RuntimeError('Node.js is not available in PATH.')
        if importlib.util.find_spec('uvicorn') is None:raise RuntimeError('Python dependencies are missing. Install requirements.txt first.')
        vite=ROOT/'frontend/node_modules/vite/bin/vite.js'
        if not vite.is_file():raise RuntimeError('Frontend dependencies are missing. Run npm.cmd install in frontend first.')
        free_port(args.port);free_port(args.api_port)
        if args.check:print('Ready: Python service, frontend dependencies and ports.');return 0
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
        url=f'http://127.0.0.1:{args.port}/overview'
        print(f'RL-ADPath: {url}\nPython processor is ready. Press Ctrl+C to stop both services.\nLogs: {folder}',flush=True)
        if args.open:webbrowser.open(url)
        while all(child.poll() is None for child in children):time.sleep(.5)
        raise RuntimeError(f'A service stopped. See logs: {folder}')
    except KeyboardInterrupt:
        print('\nStopping RL-ADPath services started by this command.');return 0
    except (OSError,RuntimeError) as exc:
        print(str(exc),file=sys.stderr);return 1
    finally:
        for child in reversed(children):
            if child.poll() is None:
                child.terminate()
                try:child.wait(timeout=8)
                except subprocess.TimeoutExpired:child.kill();child.wait(timeout=5)
        for log in logs:log.close()

if __name__=='__main__':raise SystemExit(main())
