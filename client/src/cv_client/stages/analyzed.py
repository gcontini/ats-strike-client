"""``analyzed/``: where each analysed posting goes next.

    should_apply YES                        -> approved/
    should_apply NO                         -> discarded/<day>/
    should_apply CHECK, no approval_status  -> approval_status PENDING: waits for you
                       APPROV...            -> approved/
                       DISCARD...           -> discarded/<day>/
                       PENDING              -> stays
                       anything else        -> error/<day>/

``approval_status.txt`` is read for CHECK postings only. You answer through
:mod:`.approval`, which writes it; you can just as well write it by hand.
"""

from __future__ import annotations

from pathlib import Path

from ..workspace import LOG_FILENAME, Workspace
from .filing import to_discarded, to_error
from .jobfolder import APPROVAL_FILENAME, PENDING, read_analysis, read_approval, write_approval
from .terminal import Console, TaggedLog


class AnalyzedStrategy:
    """Moves each analysed posting by its should_apply, or by your answer."""

    def __init__(self, workspace: Workspace, console: Console, *, ask: bool = True) -> None:
        self.workspace = workspace
        self.console = console
        #: False with --yes: what waits for you waits for a run without it.
        self.ask = ask
        #: Nothing here calls a server.
        self.failures = 0

    def handle(self, entry: Path) -> None:
        log = TaggedLog(self.console, entry.name)
        if not entry.is_dir():
            log.step("✗ a loose file in analyzed/, not a job folder")
            to_error(self.workspace, entry, log)
            return
        try:
            should_apply = read_analysis(entry)["should_apply"]
        except (OSError, ValueError) as exc:
            log.step(f"✗ no valid analysis: {exc}")
            to_error(self.workspace, entry, log)
            return
        if should_apply == "YES":
            self._approve(entry, log, "should_apply is YES")
        elif should_apply == "NO":
            log.step("🗑 should_apply is NO")
            to_discarded(self.workspace, entry, log)
        else:
            self._check(entry, log)

    def _check(self, folder: Path, log: TaggedLog) -> None:
        decision = read_approval(folder)
        if decision == PENDING:
            return  # waiting for you
        if decision is None:
            write_approval(folder, PENDING)
            wait = "waiting for you" if self.ask else "waits in analyzed/ for a run without --yes"
            log.step(f"❓ should_apply is CHECK: {wait}")
            log.append_to(folder / LOG_FILENAME)
        elif decision.startswith("APPROV"):
            self._approve(folder, log, "approved")
        elif decision.startswith("DISCARD"):
            log.step("🗑 discarded by you")
            to_discarded(self.workspace, folder, log)
        else:
            log.step(f"✗ {APPROVAL_FILENAME} says {decision!r}")
            to_error(self.workspace, folder, log)

    def _approve(self, folder: Path, log: TaggedLog, why: str) -> None:
        log.step(f"👍 {why}: queued for its CV")
        log.append_to(folder / LOG_FILENAME)
        self.workspace.approve(folder)


__all__ = ["AnalyzedStrategy"]
