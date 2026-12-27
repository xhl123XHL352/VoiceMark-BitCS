"""Run the unmodified acceptance procedure with a direct CPython process on Windows."""
from pathlib import Path
import os
import subprocess
import sys

def main():
    root = Path(__file__).resolve().parent / 'VoiceMark'
    py = Path(sys.executable)
    env = dict(os.environ)
    if os.name == 'nt' and sys.prefix != sys.base_prefix:
        # Keep the original PID check and bypass the extra venv launcher.
        libs = Path(sys.prefix) / 'Lib' / 'site-packages'
        py = Path(sys._base_executable)
        if not libs.is_dir() or not py.is_file():
            raise SystemExit('Use a standard CPython venv or the portable runtime.')
        env.update(PYTHONNOUSERSITE='1', PYTHONPATH=str(libs))
    args = [str(py), '-B', '-X', 'utf8', 'client/acceptance.py', '--device', 'cpu']
    return subprocess.call(args + sys.argv[1:], cwd=root, env=env)

if __name__ == '__main__':
    raise SystemExit(main())
