"""``incoming/``: a posting analysed into ``analyzed/``, a job folder moved there."""

from __future__ import annotations

import json

import pytest

from cv_client.stages.incoming import IncomingStrategy
from cv_client.workspace import day

from conftest import JD_TEXT, LOG_LINE, analysis, make_job


JOB = "Acme_Corp_Head_of_IT"


@pytest.fixture
def incoming(workspace, calls, console):
    return IncomingStrategy(workspace, calls, console)


def drop(workspace, name="posting.txt", text=JD_TEXT):
    path = workspace.incoming / name
    path.write_text(text, encoding="utf-8")
    return path


def test_a_posting_is_analysed_into_its_job_folder(incoming, workspace, api):
    posting = drop(workspace)
    incoming.handle(posting)

    folder = workspace.analyzed / JOB
    assert sorted(p.name for p in folder.iterdir()) == ["analysis.json", "job_description.txt", "log.log"]
    assert (folder / "job_description.txt").read_text() == JD_TEXT
    assert json.loads((folder / "analysis.json").read_text()) == analysis()
    assert f"  v11 {LOG_LINE}" in (folder / "log.log").read_text(), "the analysis' own lines"
    assert not posting.exists(), "deleted once its folder is there"
    assert api.calls == ["analyze"], "no detection: what is in incoming/ was put there on purpose"
    assert api.seen_job == {"job_description.txt": JD_TEXT.encode()}


def test_a_job_folder_of_the_same_name_is_never_replaced(incoming, workspace):
    make_job(workspace.analyzed, JOB)
    incoming.handle(drop(workspace))
    assert sorted(p.name for p in workspace.analyzed.iterdir()) == [JOB, f"{JOB}_2"]


def test_text_that_fails_the_free_check_goes_to_error_with_nothing_sent(incoming, workspace, api):
    incoming.handle(drop(workspace, text="too short"))

    failed = workspace.error / day() / "posting.txt"
    assert failed.read_text() == "too short"
    assert "not a job description (9 chars, nothing sent)" in failed.with_name("posting.txt.log").read_text()
    assert api.calls == []
    assert incoming.failures == 0, "a wrong entry is not a failed call"


def test_a_binary_file_goes_to_error(incoming, workspace, api):
    path = workspace.incoming / "cv.pdf"
    path.write_bytes(b"%PDF\x00\x01" * 200)
    incoming.handle(path)
    assert (workspace.error / day() / "cv.pdf").is_file()
    assert api.calls == []


def test_a_failed_analysis_keeps_the_posting_under_error(incoming, workspace, api):
    api.fail_on = "analyze"
    incoming.handle(drop(workspace))

    log = (workspace.error / day() / "posting.txt.log").read_text()
    assert "analyze failed" in log and "request id: failed-request" in log
    assert incoming.failures == 1
    assert not any(workspace.analyzed.iterdir())


def test_a_job_folder_is_moved_as_it_is(incoming, workspace, api):
    folder = make_job(workspace.incoming, "My_Job", **{"v11/cv.json": "{}"})
    incoming.handle(folder)

    moved = workspace.analyzed / "My_Job"
    assert (moved / "v11" / "cv.json").read_text() == "{}", "a CV to render again comes along"
    assert "→ analyzed/ as it is" in (moved / "log.log").read_text()
    assert api.calls == []


@pytest.mark.parametrize(
    "kwargs, why",
    [({"with_analysis": False}, "no valid analysis.json"), ({"should_apply": "MAYBE"}, "no should_apply")],
)
def test_a_folder_that_is_not_a_job_goes_to_error_saying_why(incoming, workspace, kwargs, why):
    incoming.handle(make_job(workspace.incoming, "Broken", **kwargs))
    assert why in (workspace.error / day() / "Broken" / "log.log").read_text()


def test_a_folder_without_its_posting_goes_to_error(incoming, workspace):
    folder = workspace.incoming / "Empty"
    folder.mkdir()
    incoming.handle(folder)
    assert "no job_description.txt" in (workspace.error / day() / "Empty" / "log.log").read_text()
