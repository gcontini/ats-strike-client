"""``analyzed/``: each analysed posting moved by its should_apply, or by your answer."""

from __future__ import annotations

import pytest

from cv_client.stages.analyzed import AnalyzedStrategy
from cv_client.workspace import day

from conftest import make_job


JOB = "Acme_Corp_Head_of_IT"


@pytest.fixture
def analyzed(workspace, console):
    return AnalyzedStrategy(workspace, console)


def where(workspace):
    """The one place the job folder is now, relative to the root."""
    [found] = [p for p in workspace.root.rglob(JOB) if p.is_dir()]
    return found.relative_to(workspace.root).as_posix()


@pytest.mark.parametrize(
    "should_apply, approval, expected",
    [
        ("YES", None, f"approved/{JOB}"),
        ("NO", None, f"discarded/{day()}/{JOB}"),
        ("CHECK", "APPROVED", f"approved/{JOB}"),
        ("CHECK", "DISCARDED", f"discarded/{day()}/{JOB}"),
        ("CHECK", "discard: too far", f"discarded/{day()}/{JOB}"),
        ("CHECK", "PENDING\n", f"analyzed/{JOB}"),
        ("CHECK", "maybe", f"error/{day()}/{JOB}"),
        # The approval file is read for CHECK postings only.
        ("YES", "DISCARDED", f"approved/{JOB}"),
        ("NO", "APPROVED", f"discarded/{day()}/{JOB}"),
    ],
)
def test_where_a_folder_goes(analyzed, workspace, should_apply, approval, expected):
    analyzed.handle(make_job(workspace.analyzed, JOB, should_apply=should_apply, approval=approval))
    assert where(workspace) == expected


def test_an_unanswered_check_posting_is_marked_pending_and_stays(analyzed, workspace):
    folder = make_job(workspace.analyzed, JOB, should_apply="CHECK")
    analyzed.handle(folder)

    assert (folder / "approval_status.txt").read_text() == "PENDING\n"
    assert "❓ should_apply is CHECK: waiting for you" in (folder / "log.log").read_text()

    analyzed.handle(folder)
    assert (folder / "log.log").read_text().count("❓") == 1, "a pending folder is not logged again"


def test_with_yes_a_check_posting_waits_for_a_run_without_it(workspace, console):
    folder = make_job(workspace.analyzed, JOB, should_apply="CHECK")
    AnalyzedStrategy(workspace, console, ask=False).handle(folder)
    assert "waits in analyzed/ for a run without --yes" in (folder / "log.log").read_text()


def test_an_invalid_analysis_goes_to_error(analyzed, workspace):
    analyzed.handle(make_job(workspace.analyzed, JOB, should_apply="MAYBE"))
    assert "no valid analysis" in (workspace.error / day() / JOB / "log.log").read_text()


def test_a_loose_file_goes_to_error(analyzed, workspace):
    stray = workspace.analyzed / "notes.txt"
    stray.write_text("hello")
    analyzed.handle(stray)
    assert (workspace.error / day() / "notes.txt").is_file()
