"""Runtime folders for tests that import or start the Nixi server."""

import atexit
import functools
import json
import os
import queue
import shutil
import tempfile
from pathlib import Path


os.environ.setdefault("NIXI_COMMAND_LOG", os.devnull)      # (#298) no test ever locks, pauses, restarts or suspends this computer


@functools.cache
def run_dir():
    """One throwaway runtime folder per test process, removed at exit."""
    run = tempfile.mkdtemp(prefix="nixi-test-run-")
    atexit.register(shutil.rmtree, run, ignore_errors=True)
    return run


def server_env(env, home):
    """Copy a server environment with a runtime folder inside its throwaway home."""
    run = Path(home) / "run"
    run.mkdir(mode=0o700, exist_ok=True)
    return dict(env, XDG_RUNTIME_DIR=str(run), NIXI_VISIT_DIR=str(run / "visit"), NIXI_COMMAND_LOG=str(run / "commands"))      # (never the machine's own /run/nixi-visit)


def check_floor_path(path):
    if not Path(path).resolve().is_relative_to(Path(tempfile.gettempdir()).resolve()):
        raise RuntimeError(f"voice floor is outside a throwaway runtime folder: {path}")


class TurnLines:
    """A fake bridge's reader queue for one turn (#253): its lines answer the prompt, read lazily, then None (stdout ended).
    Nothing is left over from before the prompt, so run_bridge's drain finds it empty."""

    def __init__(self, lines=()):
        self.lines = iter(lines)

    def get(self, *a, **kw):
        line = next(self.lines, None)
        return None if line is None else json.loads(line)

    def get_nowait(self):
        raise queue.Empty
