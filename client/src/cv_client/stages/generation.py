"""Writing a job folder's CV, one server at a time.

:class:`CvWriter` finishes a job folder in place for one server: the PDF at
the top, and in the server's own subfolder everything the server stored as it
streamed in — its CV document, its LaTeX, each step's result, the images the
LaTeX includes — so it renders again later with no model call. The default
server also writes the cover letter.
"""

from __future__ import annotations

from pathlib import Path
from typing import Mapping, Optional, Sequence

from ..api import CVError
from ..config import Config
from ..cvjob import write_cv
from ..joblog import JobLog
from ..servers import Server
from ..workspace import LETTER_FILENAME, JobFiles
from .calls import Calls


class CvWriter:
    """Writes a folder's CV, server by server, beside the others."""

    def __init__(self, calls: Mapping[str, Calls], config: Config) -> None:
        #: Server name -> its calls.
        self.calls = calls
        self.config = config

    def generate(self, folder: Path, server: Server, log: JobLog) -> None:
        """This server's part of a folder: its CV when it is a target, the
        letter when it is the default and one is asked for.

        A failed call is recorded in ``log`` — with every line the server
        logged for it — and raised again for the caller to count.
        """
        calls = self.calls[server.name]
        files = JobFiles(folder, server)
        try:
            if server in self.config.targets and self.config.generate_cv == "yes":
                log.step(f"✍ {server.name}: writing the CV (this takes minutes)...")
                write_cv(
                    calls.api,
                    server,
                    files.outgoing(),
                    say=log.step,
                    store=lambda item: files.store(item, log),
                    verbose=self.config.verbose,
                )
            if server.default and self.config.cover_letter == "yes":
                self._letter(folder, calls, files, log)
        except CVError as exc:
            calls.failed(log, exc)
            raise

    def pdf(self, folder: Path, written: Sequence[str]) -> Optional[Path]:
        """The PDF a spreadsheet row points at: the default server's when
        there is one, else the first written; ``None`` for a letter only."""
        server = self._row_server(folder, written)
        return JobFiles(folder, server).pdf() if server else None

    def generator(self, folder: Path, written: Sequence[str]) -> str:
        """What wrote the PDF the spreadsheet row points at: that server's
        name and the version it runs, ``<name>|<version>``; empty for a
        letter only."""
        server = self._row_server(folder, written)
        return f"{server.name}|{self.calls[server.name].api.server_version}" if server else ""

    def _row_server(self, folder: Path, written: Sequence[str]) -> Optional[Server]:
        if self.config.generate_cv == "no":
            return None
        servers = {server.name: server for server in self.config.servers()}
        default = [self.config.default.name] if self.config.default else []
        for name in default + list(written):
            if name in servers and JobFiles(folder, servers[name]).pdf().is_file():
                return servers[name]
        return None

    @staticmethod
    def _letter(folder: Path, calls: Calls, files: JobFiles, log: JobLog) -> None:
        server = calls.server
        log.step(f"✉ {server.name}: writing the cover letter...")
        letter = calls.make(lambda: calls.api.letter(server.pack(), files.outgoing(), server.settings))
        for item in letter.items:
            files.store(item, log)
        (folder / LETTER_FILENAME).write_text(letter.text, encoding="utf-8")
        log.step(f"Letter Path: {LETTER_FILENAME}")


__all__ = ["CvWriter"]
