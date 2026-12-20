"""clipboard: each posting you copy goes into the inbox, and watch does the rest.

Real threads, a fake server, a clipboard and a keyboard the test drives.
Every wait has a deadline, so a deadlock fails the test instead of hanging it.
"""

from __future__ import annotations

import queue
import threading
import time

import pytest

from cv_client.stages.approval import Answer, HumanApproval
from cv_client.stages.generation import CvWriter, GenerationWorker
from cv_client.stages.inbox import InputProcessor
from cv_client.stages.listener import Feed
from cv_client.stages.terminal import Console, Keyboard
from cv_client.stages.watcher import Watcher
from cv_client.stages.working import WorkingProcessor
from cv_client.tracking import build_tracker

from cv_contracts import Analysed

from conftest import JD_TEXT, FakeApi, analysis, calls_for, envelope, make_job

DEADLINE = 10.0


class Clipboard:
    """A clipboard the test copies into: each copy is new text once."""

    def __init__(self):
        self._copied: queue.Queue = queue.Queue()

    def copy(self, text):
        self._copied.put(text)

    def poll(self):
        try:
            return self._copied.get_nowait()
        except queue.Empty:
            return None


class ByFirstLine(FakeApi):
    """Analyses each posting by its first line: ``<company>|<should_apply>``."""

    def analyze(self, pack, job, settings):
        self._record("analyze")
        company, should_apply = job["job_description.txt"].decode().split("\n", 1)[0].split("|")
        return envelope(Analysed(analysis=analysis(company_name=company, should_apply=should_apply)))


class Approves:
    """Says y to every posting it is shown."""

    def __init__(self):
        self.shown: list = []

    def review(self, jd_text, analysis):
        self.shown.append(analysis["company_name"])
        return Answer("approve")


class Quits:
    """Says q at the first question."""

    def review(self, jd_text, analysis):
        return Answer("quit")


def posting(company, should_apply):
    return f"{company}|{should_apply}\n{JD_TEXT}"


@pytest.fixture
def inbox(tmp_path):
    folder = tmp_path / "in"
    folder.mkdir()
    return folder


def build(api, config, workspace, inbox, keyboard, reviewer, clipboard):
    """What ``cv clipboard`` runs: watch's stages, and the clipboard feeding its inbox."""
    console = Console()
    calls = calls_for(config, {"v11": api})
    writer = CvWriter(calls, config)
    working = WorkingProcessor(workspace, writer, build_tracker(workspace.root, True), console)
    return Watcher(
        working,
        HumanApproval(working, reviewer, keyboard, console, poll_seconds=0.01).run,
        {
            "inbox": InputProcessor(inbox, calls["v11"], working, console, poll_seconds=0.01, settle_seconds=0),
            "clipboard": Feed(clipboard, inbox, console, poll_seconds=0.01),
            "cv": GenerationWorker(working, writer, console, config.default, poll_seconds=0.01),
        },
        keyboard,
        console,
        join_seconds=0.01,
    )


def in_background(watcher):
    result: dict = {}
    thread = threading.Thread(target=lambda: result.update(code=watcher.run()), daemon=True)
    thread.start()
    return thread, result


def wait_until(condition):
    deadline = time.monotonic() + DEADLINE
    while not condition():
        assert time.monotonic() < deadline, "timed out"
        time.sleep(0.01)


def entries(parent):
    return sorted(p.name for p in parent.glob("*/*"))


# --- the feed on its own ------------------------------------------------------------
def test_a_copied_posting_becomes_a_txt_in_the_inbox(inbox):
    feed = Feed(Clipboard(), inbox, Console())
    first, second = feed.take(JD_TEXT), feed.take(JD_TEXT)

    assert first.parent == inbox and first.name.startswith("clipboard-") and first.suffix == ".txt"
    assert first != second, "copied within the same second, still a file each"
    assert first.read_text(encoding="utf-8") == JD_TEXT
    assert sorted(inbox.iterdir()) == sorted([first, second]), "nothing hidden left behind"


def test_text_that_is_not_a_posting_is_never_written(inbox, capsys):
    assert Feed(Clipboard(), inbox, Console()).take("hunter2") is None
    assert not any(inbox.iterdir())
    assert "[clipboard] ✗ not a job description" in capsys.readouterr().out


# --- clipboard end to end -----------------------------------------------------------
def test_copied_postings_go_the_way_watch_sends_them(config, workspace, inbox, typist):
    make_job(workspace.working, "Left_Over", approval="APPROVED")  # an earlier run's: resumed unasked
    clipboard = Clipboard()
    for company, should_apply in (("Yes Corp", "YES"), ("Check Corp", "CHECK"), ("No Corp", "NO")):
        clipboard.copy(posting(company, should_apply))
    clipboard.copy("not a posting")
    reviewer = Approves()

    thread, result = in_background(
        build(ByFirstLine(), config, workspace, inbox, Keyboard(typist), reviewer, clipboard)
    )
    wait_until(lambda: len(entries(workspace.cv)) == 3 and len(entries(workspace.discarded)) == 1)
    typist.type("q")
    thread.join(DEADLINE)

    assert not thread.is_alive()
    assert result["code"] == 0
    assert reviewer.shown == ["Check Corp"], "only CHECK asks"
    assert entries(workspace.cv) == ["Check_Corp_Head_of_IT", "Left_Over", "Yes_Corp_Head_of_IT"]
    assert entries(workspace.discarded) == ["No_Corp_Head_of_IT"]
    assert entries(workspace.error) == [], "what is not a posting is never written"
    assert not any(inbox.iterdir()) and not any(workspace.working.iterdir())


def test_quitting_at_the_question_leaves_the_posting_pending_in_working(config, workspace, inbox, typist):
    clipboard = Clipboard()
    clipboard.copy(posting("Check Corp", "CHECK"))

    thread, result = in_background(build(ByFirstLine(), config, workspace, inbox, Keyboard(typist), Quits(), clipboard))
    thread.join(DEADLINE)

    assert not thread.is_alive(), "q at the question stops it"
    assert result["code"] == 0
    folder = workspace.working / "Check_Corp_Head_of_IT"
    assert (folder / "approval_status.txt").read_text().strip() == "PENDING"
    assert not any(inbox.iterdir())
