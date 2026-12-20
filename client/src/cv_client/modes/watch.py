"""``cv watch`` — watch a folder; each posting goes through four stages.

The stages live in :mod:`cv_client.stages`. This checks the folders, builds
the stages — the inbox on the default server, one CV writer per server — and
runs them. ``cv clipboard`` is the same run with one more stage: each posting
you copy is dropped into the inbox (:mod:`cv_client.stages.listener`).
"""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Optional

from ..config import Config
from ..sources.clipboard import NO_CLIPBOARD_HINT, ClipboardSource, clipboard_error
from ..stages.approval import HumanApproval, TerminalReviewer
from ..stages.generation import CvWriter, GenerationWorker
from ..stages.inbox import InputProcessor
from ..stages.listener import Feed
from ..stages.terminal import Console, Keyboard
from ..stages.watcher import Watcher
from ..stages.working import WorkingProcessor
from ..tracking import build_tracker
from ..ui import fail, warn
from ..workspace import Workspace
from . import connect


def run(
    config: Config,
    inbox: Optional[Path],
    out: Path,
    *,
    clipboard: bool = False,
    assume_yes: bool = False,
    track: bool = True,
    new: bool = False,
    auto_exit: bool = False,
) -> int:
    if clipboard:
        problem = clipboard_error()
        if problem:
            fail(f"{problem}\n{NO_CLIPBOARD_HINT}")
    if inbox is None:
        inbox = Path.cwd() / "incoming"
        warn(f"no --in given, watching {inbox}")
        inbox.mkdir(exist_ok=True)
    else:
        inbox = Path(inbox).expanduser().resolve()
        if not inbox.is_dir():
            fail(f"input folder does not exist: {inbox}")
    if not os.access(inbox, os.W_OK):
        # Each posting is deleted once handed over; one that cannot be would
        # be analysed, and paid for, again on every pass.
        fail(f"cannot delete files from {inbox}: the watcher removes each posting it hands over")

    workspace = Workspace(out).ensure()
    if workspace.root == inbox:
        fail("the input folder and the output folder must be different")

    ask = not assume_yes
    console = Console(verbose=config.verbose)
    calls = connect(config.servers(), verbose=config.verbose)
    writer = CvWriter(calls, config, new=new)
    working = WorkingProcessor(workspace, writer, build_tracker(workspace.root, track), console, ask=ask)
    keyboard = Keyboard(sys.stdin)
    reader = InputProcessor(inbox, calls[config.default.name], working, console)
    # The inbox first: it hands a posting over before deleting it, so once it
    # is empty everything it read is already queued where working.idle() looks.
    done = (lambda: reader.idle() and working.idle()) if auto_exit else None
    approval = HumanApproval(working, TerminalReviewer(keyboard), keyboard, console, ask=ask, done=done)
    background = {"inbox": reader}
    if clipboard:
        background["clipboard"] = Feed(ClipboardSource(), inbox, console)
    for server in config.lanes():
        background[f"cv-{server.name}"] = GenerationWorker(working, writer, console, server)
    watcher = Watcher(working, approval.run, background, keyboard, console)

    watched = f"the clipboard and {inbox}" if clipboard else str(inbox)
    print(f"👀 watching {watched}. Output: {workspace.root}", flush=True)
    print(
        "   Drop postings (.txt) or analysed job folders in. "
        "q = let the running work finish, then quit. Ctrl-C = stop now.",
        flush=True,
    )
    if assume_yes:
        print("   --yes: nothing is asked. CHECK postings wait in working/ for a run without --yes.", flush=True)
    if auto_exit:
        print("   --auto-exit: quits by itself once nothing is left to do.", flush=True)
    try:
        return watcher.run()
    except KeyboardInterrupt:
        print(
            "\n⏹ stopped now. Anything in working/ is picked up at the next start, "
            "anything left in the input folder is read again.",
            flush=True,
        )
        return 0
