"""The approval loop: your answers written into analyzed/, q, the end of input, --auto-exit."""

from __future__ import annotations

import json
import threading

import pytest

from cv_client.stages.approval import Answer, ApprovalLoop, TerminalReviewer, parse_answer
from cv_client.stages.terminal import END_OF_INPUT

from conftest import JD_TEXT, analysis, make_job, typed


class Scripted:
    """Answers from a list, and remembers what it was shown."""

    def __init__(self, *answers: Answer):
        self.answers = list(answers)
        self.shown: list = []

    def review(self, jd_text, analysis):
        self.shown.append(analysis["company_name"])
        return self.answers.pop(0)


def pending(workspace, name="Acme_Corp_Head_of_IT", company="Acme Corp"):
    folder = make_job(workspace.analyzed, name, should_apply="CHECK", approval="PENDING\n")
    data = json.loads((folder / "analysis.json").read_text())
    (folder / "analysis.json").write_text(json.dumps({**data, "company_name": company}))
    return folder


def loop(workspace, console, reviewer=None, keyboard=None, **kwargs):
    return ApprovalLoop(workspace, reviewer or Scripted(), keyboard or typed(), console, poll_seconds=0.01, **kwargs)


def status(folder):
    return (folder / "approval_status.txt").read_text().strip()


# --- what counts as an answer ----------------------------------------------------
@pytest.mark.parametrize(
    "text, expected",
    [
        ("y", Answer("approve")),
        (" YES ", Answer("approve")),
        ("d", Answer("discard")),
        ("discard", Answer("discard")),
        ("s", Answer("skip")),
        ("n", Answer("discard")),
        ("q", Answer("quit")),
        ("QUIT", Answer("quit")),
        ("https://jobs.example/42", Answer("approve", url="https://jobs.example/42")),
        ("https://jobs.example/" + "x" * 300, None),
        ("", None),
        ("yy", None),
        ("maybe", None),
        ("42", None),
    ],
)
def test_parse_answer(text, expected):
    assert parse_answer(text) == expected


# --- one posting ---------------------------------------------------------------------
def test_y_writes_approved_and_leaves_the_move_to_the_watcher(workspace, console):
    folder = pending(workspace)
    assert loop(workspace, console, Scripted(Answer("approve"))).review_one(folder) is True
    assert status(folder) == "APPROVED"
    assert folder.parent == workspace.analyzed
    assert "👍 you said yes" in (folder / "log.log").read_text()


def test_a_pasted_url_approves_it_and_is_kept(workspace, console):
    folder = pending(workspace)
    loop(workspace, console, Scripted(Answer("approve", url="https://jobs.example/42"))).review_one(folder)
    assert status(folder) == "APPROVED"
    assert json.loads((folder / "analysis.json").read_text())["posting_url"] == "https://jobs.example/42"


def test_n_writes_discarded(workspace, console):
    folder = pending(workspace)
    loop(workspace, console, Scripted(Answer("discard"))).review_one(folder)
    assert status(folder) == "DISCARDED"


def test_q_leaves_the_posting_as_it_was(workspace, console):
    folder = pending(workspace)
    assert loop(workspace, console, Scripted(Answer("quit"))).review_one(folder) is False
    assert status(folder) == "PENDING"


def test_a_folder_that_moved_away_is_skipped(workspace, console):
    folder = pending(workspace)
    gone = folder.rename(workspace.approved / folder.name)
    reviewer = Scripted()
    assert loop(workspace, console, reviewer).review_one(folder) is True
    assert reviewer.shown == []
    assert status(gone) == "PENDING"


def test_background_lines_wait_until_you_have_answered(workspace, console, capsys):
    folder = pending(workspace)

    class Talks:
        def review(self, jd_text, analysis):
            console.say("a line from the CV writer")
            print("the question")
            return Answer("approve")

    loop(workspace, console, Talks()).review_one(folder)
    out = capsys.readouterr().out
    assert out.index("the question") < out.index("a line from the CV writer")


# --- the loop ------------------------------------------------------------------------
def test_the_loop_asks_about_each_pending_posting_in_turn(workspace, console):
    pending(workspace, "A_Job", "Alpha")
    pending(workspace, "B_Job", "Beta")
    make_job(workspace.analyzed, "C_Job", should_apply="CHECK")  # not marked PENDING yet: not asked
    reviewer = Scripted(Answer("approve"), Answer("quit"))
    loop(workspace, console, reviewer).run(threading.Event())
    assert reviewer.shown == ["Alpha", "Beta"]


def test_s_asks_again_after_the_others(workspace, console):
    pending(workspace, "A_Job", "Alpha")
    pending(workspace, "B_Job", "Beta")
    reviewer = Scripted(Answer("skip"), Answer("skip"), Answer("discard"), Answer("quit"))
    loop(workspace, console, reviewer).run(threading.Event())
    assert reviewer.shown == ["Alpha", "Beta", "Alpha", "Beta"]


def test_q_while_nothing_is_waiting_stops_the_loop(workspace, console):
    loop(workspace, console, keyboard=typed("hello", "q")).run(threading.Event())


def test_the_end_of_input_quits_when_there_is_someone_to_ask(workspace, console):
    loop(workspace, console).run(threading.Event())


def test_with_yes_nothing_is_asked_and_the_end_of_input_is_ignored(workspace, console):
    pending(workspace)
    stop = threading.Event()
    reviewer = Scripted()
    approval = loop(workspace, console, reviewer, ask=False)
    timer = threading.Timer(0.2, stop.set)
    timer.start()
    approval.run(stop)
    assert reviewer.shown == []


def test_a_stopped_watcher_ends_the_loop(workspace, console):
    stop = threading.Event()
    stop.set()
    loop(workspace, console, keyboard=typed("never read")).run(stop)


def test_the_clipboard_is_read_once_per_turn(workspace, console):
    class Feed:
        polls = 0

        def poll(self):
            Feed.polls += 1

    pending(workspace)
    loop(workspace, console, Scripted(Answer("quit")), feed=Feed()).run(threading.Event())
    assert Feed.polls == 1, "read, then the question"


# --- --auto-exit -----------------------------------------------------------------------
def test_auto_exit_with_nothing_to_do_returns_at_once(workspace, console):
    loop(workspace, console, keyboard=typed(), auto_exit=True).run(threading.Event())


def test_auto_exit_asks_once_and_a_skipped_posting_stays_pending(workspace, console):
    folder = pending(workspace)
    reviewer = Scripted(Answer("skip"))
    loop(workspace, console, reviewer, auto_exit=True).run(threading.Event())
    assert reviewer.shown == ["Acme Corp"]
    assert status(folder) == "PENDING"


@pytest.mark.parametrize(
    "where",
    ["incoming", "approved", "analyzed"],
)
def test_auto_exit_waits_while_anything_is_on_its_way(workspace, console, where):
    if where == "analyzed":
        make_job(workspace.analyzed, "Fresh", should_apply="YES")  # not moved on yet
    else:
        make_job(getattr(workspace, where), "Busy")
    assert loop(workspace, console, ask=False, auto_exit=True).finished() is False


def test_auto_exit_with_yes_does_not_wait_for_pending_postings(workspace, console):
    pending(workspace)
    assert loop(workspace, console, ask=False, auto_exit=True).finished() is True


def test_auto_exit_does_not_wait_for_approved_when_nothing_writes_cvs(workspace, console):
    make_job(workspace.approved, "Waits")
    assert loop(workspace, console, ask=False, auto_exit=True, approving=False).finished() is True


# --- the terminal ----------------------------------------------------------------------
def test_the_terminal_asks_again_until_it_gets_an_answer(capsys):
    keyboard = typed("maybe", "", "d")
    keyboard.discard_typed_ahead = lambda: None  # as if typed after the question
    answer = TerminalReviewer(keyboard, poll_seconds=0.01).review(JD_TEXT, analysis())
    assert answer == Answer("discard")
    out = capsys.readouterr().out
    assert "Head of IT" in out and "JD ANALYSIS" in out
    assert out.count("⚠ y, n/d, s or q") == 1, "a blank line is not complained about"


def test_what_was_typed_before_the_question_is_thrown_away():
    """A second y meant for the last posting must not approve this one."""
    keyboard = typed("y")
    assert TerminalReviewer(keyboard, poll_seconds=0.01).review(JD_TEXT, analysis()) == Answer("quit"), (
        "the y is gone; only the end of input is left"
    )


def test_the_keyboard_reports_the_end_of_input_once():
    keyboard = typed("y")
    assert keyboard.get(0.01) == "y"
    assert keyboard.get(0.01) == END_OF_INPUT
    assert keyboard.get(0.01) is None
