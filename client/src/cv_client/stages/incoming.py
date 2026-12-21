"""``incoming/``: each new posting, analysed and moved to ``analyzed/``.

- A file is read as text. One that fails the free check — binary, too short,
  too long — goes to ``error/`` with nothing sent. Otherwise the default
  server analyses it, ``analyzed/<Company>_<Title>/`` is written, and only
  then is the file deleted: a crash in between costs one more analysis at the
  next start, never the posting.
- A folder must hold ``job_description.txt`` and a valid ``analysis.json`` (an
  earlier job, one from ``error/`` to retry): it is moved to ``analyzed/``
  whole, or to ``error/`` with why.

Nothing here asks the server whether the text is a posting: whatever lands in
``incoming/`` was put there on purpose. The clipboard asks (:mod:`.feed`).
"""

from __future__ import annotations

from pathlib import Path

from cv_contracts import static_jd_guess

from ..api import CVError
from ..workspace import JD_FILENAME, LOG_FILENAME, Workspace, staged_job, unstage
from .calls import Calls
from .filing import to_error
from .jobfolder import problem, write_analysis
from .terminal import Console, TaggedLog


class IncomingStrategy:
    """A new posting, analysed; a job folder, taken as it is."""

    def __init__(self, workspace: Workspace, calls: Calls, console: Console) -> None:
        self.workspace = workspace
        #: The default server's: it analyses every posting.
        self.calls = calls
        self.console = console
        self.failures = 0

    def handle(self, entry: Path) -> None:
        log = TaggedLog(self.console, entry.name)
        if entry.is_dir():
            self._folder(entry, log)
        else:
            self._posting(entry, log)

    def _posting(self, entry: Path, log: TaggedLog) -> None:
        text = entry.read_bytes().decode("utf-8", errors="replace")
        if not static_jd_guess(text):
            log.step(f"✗ not a job description ({len(text)} chars, nothing sent)")
            to_error(self.workspace, entry, log)
            return
        log.step("📊 analyzing the posting...")
        server = self.calls.server
        try:
            reply = self.calls.make(
                lambda: self.calls.api.analyze(server.pack(), {JD_FILENAME: text.encode("utf-8")}, server.settings)
            )
        except CVError as exc:
            self.calls.failed(log, exc)
            self.failures += 1
            to_error(self.workspace, entry, log, failed=True)
            return
        self.calls.keep_log(log, reply.items)
        analysis = reply.analysis
        staged = staged_job(
            self.workspace.analyzed, str(analysis.get("company_name") or ""), str(analysis.get("job_title") or "")
        )
        (staged / JD_FILENAME).write_text(text, encoding="utf-8")
        write_analysis(staged, analysis)
        log.step(f"→ analyzed/ (should_apply is {analysis.get('should_apply')})")
        log.append_to(staged / LOG_FILENAME)
        target = unstage(staged)
        entry.unlink()
        self.console.say(f"[{target.name}] from {entry.name}")

    def _folder(self, entry: Path, log: TaggedLog) -> None:
        why = problem(entry)
        if why is not None:
            log.step(f"✗ {why}")
            to_error(self.workspace, entry, log)
            return
        log.step("→ analyzed/ as it is")
        log.append_to(entry / LOG_FILENAME)
        self.workspace.to_analyzed(entry)


__all__ = ["IncomingStrategy"]
