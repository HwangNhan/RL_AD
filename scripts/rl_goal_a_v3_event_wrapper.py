"""Execute a Python worker and emit a structured terminal event when possible."""
from __future__ import annotations

import json
import os
from pathlib import Path
import runpy
import sys
import traceback


def event(kind, **fields):
    target = Path(os.environ['GOAL_A_V3_TERMINAL_EVENT'])
    temporary = target.with_suffix('.tmp')
    with temporary.open('x', encoding='utf-8') as stream:
        json.dump({'event': kind, 'pid': os.getpid(), **fields}, stream, sort_keys=True)
        stream.write('\n')
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temporary, target)


def run(args):
    while args and args[0] in ('-u', '-B', '-X'):
        option = args.pop(0)
        if option == '-X':
            if not args:
                raise ValueError('missing -X argument')
            args.pop(0)
    if not args:
        raise ValueError('missing Python worker')
    if args[0] == '-c':
        if len(args) < 2:
            raise ValueError('missing Python code')
        sys.argv = ['-c', *args[2:]]
        exec(compile(args[1], '<string>', 'exec'), {'__name__': '__main__', '__builtins__': __builtins__})
    else:
        script = args[0]
        sys.argv = args
        runpy.run_path(script, run_name='__main__')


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
