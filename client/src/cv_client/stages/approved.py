"""``approved/``: each approved posting gets its CV, then goes to ``CV/``.

Every server that writes this run (:meth:`~cv_client.config.Config.lanes`)
takes the folder in turn, one after the other. It is delivered to
``CV/<day>/`` when at least one of them wrote its part, and filed under
``error/<day>/`` when none did. A folder that already held a CV PDF is a
re-render, not a new application: it gets no spreadsheet row.

A CV interrupted half-way stays here, and is picked up again at the next
start: the server replays the run it still has instead of writing a new one.
"""

from __future__ import annotations

from pathlib import Path
from typing import List

from ..api import CVError
from ..config import Config
from ..tracking import TEMPLATE_NAME, Tracker
from ..workspace import LOG_FILENAME, Workspace
from .filing import to_cv, to_error
from .generation import CvWriter
from .jobfolder import problem, read_analysis
from .terminal import Console, TaggedLog


class ApprovedStrategy:
    """Writes each approved folder with every server, then files it."""

    def __init__(self, workspace: Workspace, writer: CvWriter, tracker: Tracker, console: Console) -> None:
        self.workspace = workspace
        self.writer = writer
        self.tracker = tracker
        self.console = console
        self.failures = 0

    @property
    def config(self) -> Config:
        return self.writer.config

    def handle(self, entry: Path) -> None:
        log = TaggedLog(self.console, entry.name)
        why = problem(entry) if entry.is_dir() else "a loose file in approved/, not a job folder"
        if why is not None:
            log.step(f"✗ {why}")
            to_error(self.workspace, entry, log)
            return
        had_pdf = any(entry.glob("cv_*.pdf"))
        written: List[str] = []
        for server in self.config.lanes():
            try:
                self.writer.generate(entry, server, log)
            except CVError:
                self.failures += 1  # in the log already
            else:
                written.append(server.name)
            log.append_to(entry / LOG_FILENAME)
        if not written:
            to_error(self.workspace, entry, log, failed=True)
            return
        delivered = to_cv(self.workspace, entry, log)
        if not had_pdf:
            self._record(delivered, written)

    def _record(self, delivered: Path, written: List[str]) -> None:
        """A new application: one spreadsheet row, pointing at the default
        server's PDF, else the first written."""
        try:
            self.tracker.record(
                delivered,
                read_analysis(delivered),
                self.writer.pdf(delivered, written),
                self.writer.generator(delivered, written),
            )
        except Exception as exc:
            # The CV is delivered and was paid for; a broken or locked
            # spreadsheet is bookkeeping, and must not undo that or stop
            # the thread that writes the next one.
            log = TaggedLog(self.console, delivered.name)
            log.step(f"⚠ could not record this job in {TEMPLATE_NAME}: {exc}")
            log.append_to(delivered / LOG_FILENAME)


__all__ = ["ApprovedStrategy"]
