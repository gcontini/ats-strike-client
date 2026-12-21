"""You, deciding about each PENDING posting in ``analyzed/``, one at a time.

This runs on the main thread, so Ctrl-C lands here and stops everything at
once. ``q`` is the gentle stop: it works at a question and while nothing is
waiting for you, and it lets the posting being analysed and the CV being
written finish first.

    y    write its CV (paste the posting URL instead to keep it too)
    n/d  discard it
    s    skip: ask again after the others (--auto-exit: it stays PENDING)
    q    quit

Your answer is written into the folder's ``approval_status.txt``; the
``analyzed/`` watcher then moves it. In ``clipboard`` the loop also reads the
clipboard, once between one question and the next.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, Optional, Protocol, Set

from ..ui import print_analysis
from ..workspace import LOG_FILENAME, Workspace
from .feed import ClipboardFeed
from .jobfolder import (
    APPROVED,
    DISCARDED,
    PENDING,
    read_analysis,
    read_approval,
    read_jd,
    write_analysis,
    write_approval,
)
from .terminal import END_OF_INPUT, Console, Keyboard, TaggedLog
from .watcher import entries

#: A pasted URL longer than this is a paste gone wrong, not a link.
MAX_URL_CHARS = 300

PROMPT = "y = write the CV (or paste the posting URL), n/d = discard, s = skip, q = quit"
HINT = "⚠ y, n/d, s or q — or paste the posting URL (at most 300 characters)."
IDLE_HINT = "nothing is waiting for you. q = let the running work finish, then quit; Ctrl-C = stop now"


@dataclass(frozen=True)
class Answer:
    """What to do with one posting."""

    action: Literal["approve", "discard", "skip", "quit"]
    url: Optional[str] = None


def parse_answer(text: str) -> Optional[Answer]:
    """One line you typed, or ``None`` for anything that is not an answer.

    Nothing unrecognised is ever read as "approve": a stray keystroke must
    not become a CV job.
    """
    answer = text.strip()
    low = answer.lower()
    if low in ("y", "yes"):
        return Answer("approve")
    if low in ("n", "no", "d", "discard"):
        return Answer("discard")
    if low in ("s", "skip"):
        return Answer("skip")
    if low in ("q", "quit"):
        return Answer("quit")
    if answer.startswith("http") and len(answer) <= MAX_URL_CHARS:
        return Answer("approve", url=answer)
    return None


class Reviewer(Protocol):
    """Shows one posting and returns what you decided."""

    def review(self, jd_text: str, analysis: dict) -> Answer: ...


class TerminalReviewer:
    """The posting and its analysis on screen, your answer from the keyboard."""

    def __init__(self, keyboard: Keyboard, *, poll_seconds: float = 0.5) -> None:
        self.keyboard = keyboard
        self.poll_seconds = poll_seconds

    def review(self, jd_text: str, analysis: dict) -> Answer:
        self.keyboard.discard_typed_ahead()
        print("\n" + "=" * 56, flush=True)
        print(jd_text.strip(), flush=True)
        print_analysis(analysis)
        print(PROMPT, flush=True)
        while True:
            print("> ", end="", flush=True)
            line = self.keyboard.read(self.poll_seconds)
            if line == END_OF_INPUT:
                print(flush=True)
                return Answer("quit")
            answer = parse_answer(line)
            if answer is not None:
                return answer
            if line:
                print(HINT, flush=True)


class ApprovalLoop:
    """The PENDING postings, one at a time, until you quit."""

    def __init__(
        self,
        workspace: Workspace,
        reviewer: Reviewer,
        keyboard: Keyboard,
        console: Console,
        *,
        ask: bool = True,
        feed: Optional[ClipboardFeed] = None,
        auto_exit: bool = False,
        approving: bool = True,
        poll_seconds: float = 1.0,
    ) -> None:
        self.workspace = workspace
        self.reviewer = reviewer
        self.keyboard = keyboard
        self.console = console
        #: False with --yes: nothing is ever asked, only q is listened for.
        self.ask = ask
        #: clipboard: read once per turn of the loop.
        self.feed = feed
        #: --auto-exit: return once nothing is left to do. Each posting is then
        #: asked about once; one you skip stays PENDING.
        self.auto_exit = auto_exit
        #: Whether approved/ is worked through this run (not with --generate-cv
        #: no and no letter): only then does --auto-exit wait for it.
        self.approving = approving
        self.poll_seconds = poll_seconds
        #: Asked about this round: a skipped one comes back after the others.
        self.asked: Set[Path] = set()

    def run(self, stop: threading.Event) -> None:
        """Returns when you quit, when a watcher crashed, or with --auto-exit
        once nothing is left to do."""
        while not stop.is_set():
            if self.feed is not None:
                self.feed.poll()
            if self.auto_exit and self.finished():
                return
            if self.ask:
                folder = self.next_pending()
                if folder is not None:
                    if not self.review_one(folder):
                        return
                    continue
            line = self.keyboard.get(self.poll_seconds)
            if line is None or line == "":
                continue
            if line == END_OF_INPUT:
                if self.ask:
                    return  # nobody left to answer
                continue  # --yes: an unattended run may have no keyboard at all
            if line.lower() in ("q", "quit"):
                return
            self.console.say(IDLE_HINT)

    def next_pending(self) -> Optional[Path]:
        """The first PENDING folder not asked about this round. Once all have
        been, the round starts over — but not with --auto-exit."""
        pending = [folder for folder in entries(self.workspace.analyzed) if read_approval(folder) == PENDING]
        fresh = [folder for folder in pending if folder not in self.asked]
        if not fresh and not self.auto_exit:
            self.asked.clear()
            fresh = pending
        return fresh[0] if fresh else None

    def finished(self) -> bool:
        """Nothing left to do. The folders are looked at in the order postings
        move through them, so one moving on meanwhile is seen where it went."""
        if entries(self.workspace.incoming):
            return False
        for folder in entries(self.workspace.analyzed):
            if read_approval(folder) != PENDING or (self.ask and folder not in self.asked):
                return False
        return not (self.approving and entries(self.workspace.approved))

    def review_one(self, folder: Path) -> bool:
        """Ask about one posting. ``False`` means you quit, and the folder is
        left exactly as it was."""
        try:
            jd_text, analysis = read_jd(folder), read_analysis(folder)
        except (OSError, ValueError):
            return True  # moved, or broken by hand: the analyzed/ watcher deals with it
        self.asked.add(folder)
        with self.console.holding():
            answer = self.reviewer.review(jd_text, analysis)
        if answer.action == "quit":
            return False
        log = TaggedLog(self.console, folder.name)
        if answer.action == "skip":
            log.step("⏭ skipped: stays PENDING" if self.auto_exit else "⏭ skipped: asked again after the others")
            return True
        try:
            if answer.action == "discard":
                write_approval(folder, DISCARDED)
                log.step("👎 you said no")
            else:
                if answer.url:
                    analysis["posting_url"] = answer.url
                    write_analysis(folder, analysis)
                write_approval(folder, APPROVED)
                log.step("👍 you said yes")
            log.append_to(folder / LOG_FILENAME)
        except OSError as exc:
            log.step(f"⚠ it moved while you were reading it: {exc}")
        return True


__all__ = ["Answer", "parse_answer", "Reviewer", "TerminalReviewer", "ApprovalLoop", "PROMPT", "MAX_URL_CHARS"]
