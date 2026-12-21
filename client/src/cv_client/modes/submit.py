"""``cv submit`` — one file into ``incoming/``, then ``cv watch --auto-exit``.

The file you name is copied, never moved. It goes the way every posting does,
and so does whatever else is waiting in the folders: the run ends once
nothing is left to do.
"""

from __future__ import annotations

import shutil
from pathlib import Path

from ..config import Config
from ..ui import fail
from ..workspace import Workspace, free
from . import watch


def run(config: Config, jd_file: Path, out: Path, *, assume_yes: bool = False, track: bool = True) -> int:
    jd_file = Path(jd_file).expanduser()
    if not jd_file.is_file():
        fail(f"no such file: {jd_file}")
    incoming = Workspace(out).ensure().incoming
    target = free(incoming / jd_file.name)
    # Hidden while it is copied: the watchers skip names starting with ".".
    staged = target.with_name(f".{target.name}")
    shutil.copyfile(jd_file, staged)
    staged.rename(target)
    print(f"📥 {jd_file} -> {target}", flush=True)
    return watch.run(config, out, assume_yes=assume_yes, track=track, auto_exit=True)
