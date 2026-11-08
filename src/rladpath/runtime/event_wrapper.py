"""Run a Python worker and write one structured terminal event that carries its identity.

Invoked as a script: python [-u] [-X opt] event_wrapper.py (-c CODE | script.py) [args...]
Environment (set by rladpath.runtime.supervisor): RLADPATH_JOB_TERMINAL_EVENT (output path), RLADPATH_JOB_TOKEN.
The event records the executing process's PID, parent PID and OS creation time plus the job token, so the supervisor can
check that the event comes from a process of this job (not from a launcher, a reused PID, or an unrelated writer).
Same event kinds as the historical wrapper: completed / system_exit / python_exception.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import runpy
import sys
import traceback


def _identity():
    pid = os.getpid()
    try:
        import psutil
        me = psutil.Process(pid)
        return {'pid': pid, 'ppid': me.ppid(), 'create_time': me.create_time()}
    except Exception:  # identity is then incomplete; the supervisor will reject the event rather than guess
        return {'pid': pid, 'ppid': os.getppid(), 'create_time': None}


def event(kind, **fields):
    target = Path(os.environ['RLADPATH_JOB_TERMINAL_EVENT'])
    temporary = target.with_name(target.name + f'.{os.getpid()}.tmp')
    payload = {'event': kind, 'token': os.environ.get('RLADPATH_JOB_TOKEN'), **_identity(), **fields}
    with temporary.open('x', encoding='utf-8') as stream:
        json.dump(payload, stream, sort_keys=True)
        stream.write('\n')
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temporary, target)


def run(args):
    while args and args[0] in ('-u', '-B', '-X'):
        if args.pop(0) == '-X':
            if not args:
                raise ValueError('missing -X argument')
            args.pop(0)
    if not args:
        raise ValueError('missing Python worker')
    # sys.path[0] as the unwrapped interpreter would set it (not this wrapper's own folder)
    sys.path[0] = os.path.dirname(os.path.abspath(args[0])) if args[0] not in ('-c', '-m') else ('' if args[0] == '-c' else os.getcwd())
    if args[0] == '-c':
        if len(args) < 2:
            raise ValueError('missing Python code')
        sys.argv = ['-c', *args[2:]]
        exec(compile(args[1], '<string>', 'exec'), {'__name__': '__main__', '__builtins__': __builtins__})
    elif args[0] == '-m':
        if len(args) < 2:
            raise ValueError('missing module')
        sys.argv = [args[1], *args[2:]]
        runpy.run_module(args[1], run_name='__main__', alter_sys=True)
    else:
        sys.argv = args
        runpy.run_path(args[0], run_name='__main__')


def main():
    try:
        run(sys.argv[1:])
    except SystemExit as error:
        code = error.code if isinstance(error.code, int) else 0 if error.code is None else 1
        event('completed' if code == 0 else 'system_exit', code=code)
        raise
    except BaseException as error:
        traceback.print_exc()
        event('python_exception', exception_type=type(error).__name__)
        raise SystemExit(1)
    else:
        event('completed', code=0)


if __name__ == '__main__':
    main()
