"""``approved/``: a CV written, filed and recorded — or failed and kept."""

from __future__ import annotations

import json
from dataclasses import replace

import openpyxl
import pytest
from cv_contracts import Failure, Status

from cv_client.stages.approved import ApprovedStrategy
from cv_client.stages.generation import CvWriter
from cv_client.stages.terminal import Console
from cv_client.tracking import build_tracker
from cv_client.workspace import Artifacts, day

from conftest import (
    KEY_POINTS,
    LOG_LINE,
    NAME,
    PDF,
    TEX,
    FakeApi,
    calls_for,
    document,
    make_job,
    make_server,
)


#: What the example candidate's CV for the Head of IT posting is called.
STEM = Artifacts(NAME, "Head of IT").stem
JOB = "Acme_Corp_Head_of_IT"


def build(config, apis, workspace, console, *, track=True, tracker=None):
    writer = CvWriter(calls_for(config, apis), config)
    return ApprovedStrategy(workspace, writer, tracker or build_tracker(workspace.root, track), console)


@pytest.fixture
def approved(config, api, workspace, console):
    return build(config, {"v11": api}, workspace, console)


def approve_one(workspace, **files):
    return make_job(workspace.approved, JOB, should_apply="YES", **files)


def delivered(workspace):
    return workspace.cv / day() / JOB


def row(workspace):
    sheet = openpyxl.load_workbook(workspace.root / "applications.xlsx").active
    headers = [c.value for c in sheet[1]]
    return dict(zip(headers, [c.value for c in sheet[2]]))


def test_a_cv_is_delivered_with_everything_needed_to_render_it_again(approved, workspace, api):
    folder = approve_one(workspace)
    approved.handle(folder)

    done = delivered(workspace)
    assert sorted(p.name for p in done.iterdir()) == [
        "analysis.json",
        f"{STEM}.pdf",
        "job_description.txt",
        "log.log",
        "v11",
    ]
    assert sorted(p.relative_to(done / "v11").as_posix() for p in (done / "v11").rglob("*") if p.is_file()) == [
        "candidate_signature.png",
        "cv.json",
        "cv.tex",
        "steps/key_points.json",
    ]
    assert (done / f"{STEM}.pdf").read_bytes() == PDF
    assert (done / "v11" / "cv.tex").read_text() == TEX
    assert not folder.exists()
    assert api.calls == ["create_cv", "events", "acknowledge"]
    assert "v11: writing the CV" in (done / "log.log").read_text()


def test_a_generated_cv_gets_a_spreadsheet_row_pointing_at_its_pdf(approved, workspace):
    approved.handle(approve_one(workspace))

    recorded = row(workspace)
    assert (recorded["company_name"], recorded["job_title"]) == ("Acme Corp", "Head of IT")
    assert recorded["cv_path"] == str(delivered(workspace) / f"{STEM}.pdf")
    assert recorded["generator"] == "v11|9.9.9"


def test_a_folder_that_already_held_its_cv_gets_no_new_row(approved, workspace):
    """A re-render, not a new application."""
    approved.handle(approve_one(workspace, **{f"{STEM}.pdf": "old", "v11/cv.json": "{}"}))
    assert delivered(workspace).is_dir()
    assert not (workspace.root / "applications.xlsx").exists()


@pytest.mark.parametrize(
    "mode, cv, expected, letter",
    [
        ("no", "yes", ["create_cv", "events", "acknowledge"], False),
        ("yes", "yes", ["create_cv", "events", "acknowledge", "letter"], True),
        ("yes", "no", ["letter"], True),
    ],
)
def test_cover_letter_modes_decide_what_runs(api, config, workspace, console, mode, cv, expected, letter):
    approved = build(replace(config, cover_letter=mode, generate_cv=cv), {"v11": api}, workspace, console)
    approved.handle(approve_one(workspace))

    done = delivered(workspace)
    assert api.calls == expected
    assert (done / "cover_letter.txt").is_file() is letter
    assert (done / f"{STEM}.pdf").is_file() is (cv == "yes")
    cv_path = row(workspace)["cv_path"]
    if cv == "no":
        assert cv_path is None
    else:
        assert cv_path.endswith(f"{STEM}.pdf")


def test_the_letter_is_sent_the_job_with_its_analysis_and_its_log_kept(api, config, workspace, console):
    approved = build(replace(config, cover_letter="yes", generate_cv="no"), {"v11": api}, workspace, console)
    approved.handle(approve_one(workspace))

    assert sorted(api.seen_job) == ["analysis.json", "job_description.txt"]
    assert (delivered(workspace) / "cover_letter.txt").read_text() == "Dear hiring manager."
    assert "  v11 2026-01-15T09:00:05 INFO    [run] Σ" in (delivered(workspace) / "log.log").read_text()


def test_only_the_default_writes_the_letter(config, servers_dir, workspace, console):
    v05 = make_server(servers_dir, "v05")
    apis = {"v11": FakeApi(), "v05": FakeApi()}
    approved = build(replace(config, targets=(v05,), cover_letter="yes"), apis, workspace, console)
    approved.handle(approve_one(workspace))

    assert apis["v05"].calls == ["create_cv", "events", "acknowledge"]
    assert apis["v11"].calls == ["letter"], "not a target: the letter only"
    done = delivered(workspace)
    assert [p.name for p in done.glob("*.pdf")] == [f"{STEM}_v05.pdf"]
    assert (done / "cover_letter.txt").is_file()


def test_two_servers_write_one_after_the_other_into_one_folder(config, servers_dir, workspace, console, server):
    v05 = make_server(servers_dir, "v05")
    apis = {"v11": FakeApi(), "v05": FakeApi()}
    approved = build(replace(config, targets=(server, v05)), apis, workspace, console)
    approved.handle(approve_one(workspace))

    done = delivered(workspace)
    assert sorted(p.name for p in done.glob("*.pdf")) == [f"{STEM}.pdf", f"{STEM}_v05.pdf"]
    assert (done / "v11" / "cv.json").is_file() and (done / "v05" / "cv.json").is_file()
    assert row(workspace)["cv_path"].endswith(f"{STEM}.pdf"), "the default server's PDF"


def test_one_server_failing_still_delivers_the_other_s_cv(config, servers_dir, workspace, console, server):
    v05 = make_server(servers_dir, "v05")
    apis = {"v11": FakeApi(), "v05": FakeApi(fail_on="create_cv")}
    approved = build(replace(config, targets=(server, v05)), apis, workspace, console)
    approved.handle(approve_one(workspace))

    done = delivered(workspace)
    assert [p.name for p in done.glob("*.pdf")] == [f"{STEM}.pdf"]
    assert "✗ v05: model_output [create_cv]" in (done / "log.log").read_text()
    assert approved.failures == 1


def test_the_server_s_settings_and_folder_are_what_is_sent(api, config, workspace, console, server):
    settings = {"pages": 1, "extra_body": {"cv": {"temperature": 0.7}}}
    (server.folder / "sys_prompt_cv_body.txt").write_text("MY PROMPT")
    config = replace(config, targets=(replace(server, settings=settings),))
    build(config, {"v11": api}, workspace, console).handle(approve_one(workspace))

    assert api.seen_settings == settings
    assert api.seen_pack["sys_prompt_cv_body.txt"] == b"MY PROMPT"
    assert "candidate_signature.png" in api.seen_pack
    assert json.loads(api.seen_pack["candidate_data.json"])["name"] == NAME


def test_each_steps_result_is_kept_under_the_server_s_steps(approved, workspace):
    approved.handle(approve_one(workspace))

    steps = delivered(workspace) / "v11" / "steps"
    assert [p.name for p in steps.iterdir()] == ["key_points.json"]
    assert json.loads((steps / "key_points.json").read_text()) == KEY_POINTS


def test_the_stored_document_is_kept_exactly_as_it_arrived(approved, workspace):
    """One flat object, not read here at all: a server that learns to write
    one more field must not mean a client to upgrade first."""
    approved.handle(approve_one(workspace))
    assert json.loads((delivered(workspace) / "v11" / "cv.json").read_text()) == document()


def test_a_failed_job_is_kept_under_error_with_what_the_server_said(approved, workspace, api):
    api.session = api.session[:3] + [
        ("store", api.session[8][1]),
        ("error", Failure(http_status=502, error="model_output [cv.cv]: cv: no usable reply in 3 attempts")),
    ]
    approved.handle(make_job(workspace.approved, JOB, approval="APPROVED"))

    failed = workspace.error / day() / JOB
    assert sorted(p.name for p in failed.iterdir()) == [
        "analysis.json",
        "approval_status.txt",
        "job_description.txt",
        "log.log",
    ]
    log = (failed / "log.log").read_text()
    assert "model_output [cv.cv]: cv: no usable reply in 3 attempts" in log
    assert f"  v11 {LOG_LINE}" in log, "the server's own lines"
    assert "Σ 1 model call(s)" in log, "what the failed attempts cost"
    assert api.calls[-1] == "acknowledge", "dealt with: the server may drop it"
    assert approved.failures == 1
    assert not (workspace.root / "applications.xlsx").exists()


def test_a_job_the_server_refused_is_kept_under_error(approved, workspace, api):
    api.fail_on = "create_cv"
    approved.handle(approve_one(workspace))

    log = (workspace.error / day() / JOB / "log.log").read_text()
    assert "create_cv failed" in log
    assert "request id: failed-request" in log
    assert approved.failures == 1


def test_a_folder_that_is_not_a_job_goes_to_error_without_a_call(approved, workspace, api):
    approved.handle(make_job(workspace.approved, JOB, with_analysis=False))
    assert (workspace.error / day() / JOB).is_dir()
    assert api.calls == []


def test_a_broken_spreadsheet_costs_a_warning_and_not_the_cv(config, api, workspace, console):
    class Broken:
        def record(self, job_dir, analysis, cv=None, generator=""):
            raise RuntimeError("applications.xlsx has no date column")

    approved = build(config, {"v11": api}, workspace, console, tracker=Broken())
    approved.handle(approve_one(workspace))

    log = (delivered(workspace) / "log.log").read_text()
    assert "could not record this job in applications.xlsx" in log
    assert "has no date column" in log
    assert approved.failures == 0


def test_every_line_the_server_logged_is_in_the_job_log(approved, workspace):
    approved.handle(approve_one(workspace))
    log = (delivered(workspace) / "log.log").read_text()
    assert f"  v11 {LOG_LINE}" in log
    assert "  v11 2026-01-15T09:00:05 INFO    [run] Σ 1 model call(s), 1.2s" in log


def test_each_status_is_reported_and_log_lines_are_not_shown(approved, workspace, capsys):
    """The wait is minutes long; a silent one is indistinguishable from a
    hung one. The log lines are one per model call: kept, not shown."""
    approved.handle(approve_one(workspace))

    out = capsys.readouterr().out
    assert "   jd_evaluation" in out and "   profile_scoring" in out
    assert "tokens used=30" not in out, "that is what --verbose is for"
    assert LOG_LINE not in out


def test_verbose_shows_the_details_and_the_server_s_lines(api, config, workspace, capsys):
    api.session = [
        ("status", Status(status="profile_scoring", detail="12 key points, tokens used=99")),
        *api.session[2:],
    ]
    approved = build(replace(config, verbose=True), {"v11": api}, workspace, Console(verbose=True))
    approved.handle(approve_one(workspace))

    out = capsys.readouterr().out
    assert "tokens used=99" in out and "done, 1 model call, 1 page(s)" in out
    assert f"v11 {LOG_LINE}" in out


def test_tracking_can_be_turned_off(api, config, workspace, console):
    build(config, {"v11": api}, workspace, console, track=False).handle(approve_one(workspace))
    assert not (workspace.root / "applications.xlsx").exists()


def test_a_run_the_server_already_has_is_replayed_and_filed(api, approved, workspace):
    """The same posting again — after a crash, a lost connection — costs
    nothing: the server answers with the session it already has."""
    api.reattached = True
    approved.handle(approve_one(workspace))

    assert len(list(delivered(workspace).glob("cv_*.pdf"))) == 1
    assert "replaying it (cv reset starts over)" in (delivered(workspace) / "log.log").read_text()
