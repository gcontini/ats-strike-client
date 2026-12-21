"""The three endings: a job's log written, then the job moved into place.

Each strategy files what it is done with through these, so "the log goes in
first, then the move, then one line on the console" is said once.
"""

from __future__ import annotations

from pathlib import Path

from ..workspace import LOG_FILENAME, Workspace
from .terminal import TaggedLog


def to_error(workspace: Workspace, entry: Path, log: TaggedLog, *, failed: bool = False) -> Path:
    """``error/<day>/<name>``, with why: ``log.log`` inside a folder, ``<name>.log``
    beside a file. ``failed``: a call failed, rather than the entry being wrong."""
    if entry.is_dir():
        log.append_to(entry / LOG_FILENAME)
    target = workspace.to_error(entry)
    if target.is_file():
        beside = target.with_name(target.name + ".log")
        beside.unlink(missing_ok=True)  # it explained the file just replaced
        log.append_to(beside)
    log.console.say(f"{'❌ failed' if failed else '⚠ rejected'}: {entry.name} -> {target}")
    return target


def to_discarded(workspace: Workspace, folder: Path, log: TaggedLog) -> Path:
    """``discarded/<day>/<name>``."""
    log.append_to(folder / LOG_FILENAME)
    target = workspace.discard(folder)
    log.console.say(f"🗑 discarded: {folder.name} -> {target}")
    return target


def to_cv(workspace: Workspace, folder: Path, log: TaggedLog) -> Path:
    """``CV/<day>/<name>``."""
    log.append_to(folder / LOG_FILENAME)
    target = workspace.deliver(folder)
    log.console.say(f"✅ delivered: {folder.name} -> {target}")
    return target


__all__ = ["to_error", "to_discarded", "to_cv"]
