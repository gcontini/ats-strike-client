"""``cv watch``, end to end: real threads, a fake server, the folders as the state.

Every run has a deadline, so a deadlock fails the test instead of hanging it.
"""

from __future__ import annotations

import threading
from dataclasses import replace

import pytest
from cv_contracts import Analysed

from cv_client.modes import watch
from cv_client.stages.approval import Answer, ApprovalLoop
from cv_client.stages.watcher import FolderWatcher
from cv_client.workspace import day

from conftest import JD_TEXT, FakeApi, analysis, envelope, make_job


DEADLINE = 10.0


class ByFirstLine(FakeApi):
    """Analyses each posting by its first line: ``<company>|<should_apply>``."""

    def analyze(self, pack, job, settings):
        self._record("analyze")
        company, should_apply = job["job_description.txt"].decode().split("\n", 1)[0].split("|")
        return envelope(Analysed(analysis=analysis(company_name=company, should_apply=should_apply)))


class Says:
    """A reviewer giving one answer to every posting it is shown."""

    def __init__(self, action):
        self.action = action
        self.shown: list = []

    def review(self, jd_text, analysis):
        self.shown.append(analysis["company_name"])
        return Answer(self.action)


@pytest.fixture
def api():
    return ByFirstLine()


@pytest.fixture(autouse=True)
def fast(api, monkeypatch, typist):
    """No waiting between looks, the fake server, and a keyboard the test types on."""
    monkeypatch.setattr(FolderWatcher.__init__, "__kwdefaults__", {"poll_seconds": 0.01})
    monkeypatch.setattr(
        ApprovalLoop.__init__, "__kwdefaults__", {**ApprovalLoop.__init__.__kwdefaults__, "poll_seconds": 0.01}
    )
    monkeypatch.setattr("cv_client.modes.HttpApi", lambda url, **kw: api)
    monkeypatch.setattr("sys.stdin", typist)


def drop(workspace, company, should_apply):
    (workspace.incoming / f"{company}.txt").write_text(f"{company}|{should_apply}\n{JD_TEXT}", encoding="utf-8")


def run(config, workspace, **kwargs):
    """``watch.run`` on a thread, with a deadline; its exit code."""
    result: dict = {}
    thread = threading.Thread(target=lambda: result.update(code=watch.run(config, workspace.root, **kwargs)))
    thread.start()
    thread.join(DEADLINE)
    assert not thread.is_alive(), "watch did not stop"
    return result["code"]


def names(parent):
    return sorted(p.name for p in parent.glob(f"{day()}/*"))


def test_unattended_postings_go_where_should_apply_sends_them(config, workspace):
    drop(workspace, "Alpha", "YES")
    drop(workspace, "Beta", "NO")
    drop(workspace, "Gamma", "CHECK")

    assert run(config, workspace, assume_yes=True, auto_exit=True) == 0

    assert names(workspace.cv) == ["Alpha_Head_of_IT"]
    assert names(workspace.discarded) == ["Beta_Head_of_IT"]
    [waiting] = workspace.analyzed.iterdir()
    assert waiting.name == "Gamma_Head_of_IT"
    assert (waiting / "approval_status.txt").read_text() == "PENDING\n"
    assert not any(workspace.incoming.iterdir()) and not any(workspace.approved.iterdir())


def test_a_check_posting_you_approve_gets_its_cv(config, workspace, monkeypatch):
    reviewer = Says("approve")
    monkeypatch.setattr(watch, "TerminalReviewer", lambda keyboard: reviewer)
    drop(workspace, "Gamma", "CHECK")

    assert run(config, workspace, auto_exit=True) == 0

    assert reviewer.shown == ["Gamma"]
    assert names(workspace.cv) == ["Gamma_Head_of_IT"]
    assert (workspace.cv / day() / "Gamma_Head_of_IT" / "approval_status.txt").read_text() == "APPROVED\n"


def test_a_job_folder_dropped_in_goes_the_same_way(config, workspace):
    make_job(workspace.incoming, "Retry", should_apply="CHECK", approval="APPROVED")
    assert run(config, workspace, assume_yes=True, auto_exit=True) == 0
    assert names(workspace.cv) == ["Retry"]


def test_without_a_cv_to_write_approved_postings_wait(config, workspace, api):
    drop(workspace, "Alpha", "YES")
    assert run(replace(config, generate_cv="no"), workspace, assume_yes=True, auto_exit=True) == 0
    assert [p.name for p in workspace.approved.iterdir()] == ["Alpha_Head_of_IT"]
    assert api.calls == ["analyze"]


def test_a_failed_cv_makes_the_exit_code_1(config, workspace, api):
    api.fail_on = "create_cv"
    drop(workspace, "Alpha", "YES")
    assert run(config, workspace, assume_yes=True, auto_exit=True) == 1
    assert names(workspace.error) == ["Alpha_Head_of_IT"]


def test_q_stops_the_watch(config, workspace, typist):
    typist.type("q")
    assert run(config, workspace) == 0
