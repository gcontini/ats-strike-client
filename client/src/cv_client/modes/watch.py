"""``cv watch`` — work through the state folders until you quit.

The stages live in :mod:`cv_client.stages`. This builds one folder watcher
each for ``incoming/``, ``analyzed/`` and ``approved/`` — analyses on the
default server, CVs with every server that writes this run — and the
approval loop, and runs them. ``cv clipboard`` is the same run, whose loop
also reads the clipboard (:mod:`cv_client.stages.feed`).
"""

from __future__ import annotations

import sys
from pathlib import Path

from ..config import Config
from ..sources.clipboard import NO_CLIPBOARD_HINT, ClipboardSource, clipboard_error
from ..stages.analyzed import AnalyzedStrategy
from ..stages.approval import ApprovalLoop, TerminalReviewer
from ..stages.approved import ApprovedStrategy
from ..stages.feed import ClipboardFeed
from ..stages.generation import CvWriter
from ..stages.incoming import IncomingStrategy
from ..stages.terminal import Console, Keyboard
from ..stages.watcher import FolderWatcher, Watchers
from ..tracking import build_tracker
from ..ui import fail
from ..workspace import Workspace
from . import connect


def run(
    config: Config,
    out: Path,
    *,
    clipboard: bool = False,
    assume_yes: bool = False,
    track: bool = True,
    auto_exit: bool = False,
) -> int:
    if clipboard:
        problem = clipboard_error()
        if problem:
            fail(f"{problem}\n{NO_CLIPBOARD_HINT}")

    workspace = Workspace(out).ensure()
    ask = not assume_yes
    console = Console(verbose=config.verbose)
    calls = connect(config.servers(), verbose=config.verbose)
    default = calls[config.default.name]
    watchers = {
        "incoming": FolderWatcher(workspace.incoming, IncomingStrategy(workspace, default, console)),
        "analyzed": FolderWatcher(workspace.analyzed, AnalyzedStrategy(workspace, console, ask=ask)),
    }
    # No server writes anything with --generate-cv no and no letter: approved/ waits.
    approving = bool(config.lanes())
    if approving:
        writer = CvWriter(calls, config)
        tracker = build_tracker(workspace.root, track)
        watchers["approved"] = FolderWatcher(workspace.approved, ApprovedStrategy(workspace, writer, tracker, console))
    keyboard = Keyboard(sys.stdin)
    keyboard.start()
    feed = ClipboardFeed(ClipboardSource(), default, workspace.incoming, console) if clipboard else None
    approval = ApprovalLoop(
        workspace,
        TerminalReviewer(keyboard),
        keyboard,
        console,
        ask=ask,
        feed=feed,
        auto_exit=auto_exit,
        approving=approving,
    )

    watched = "the clipboard and " if clipboard else ""
    print(f"👀 watching {watched}{workspace.root}", flush=True)
    print(
        "   Drop postings or job folders into incoming/. q = let the running work finish, then quit. "
        "Ctrl-C = stop now.",
        flush=True,
    )
    if assume_yes:
        print("   --yes: nothing is asked. CHECK postings wait in analyzed/ for a run without --yes.", flush=True)
    if not approving:
        print("   --generate-cv no: approved postings wait in approved/.", flush=True)
    if auto_exit:
        print("   --auto-exit: quits by itself once nothing is left to do.", flush=True)
    try:
        return Watchers(watchers, approval.run, console).run()
    except KeyboardInterrupt:
        print("\n⏹ stopped now. Whatever was interrupted is picked up from its folder at the next start.", flush=True)
        return 0
