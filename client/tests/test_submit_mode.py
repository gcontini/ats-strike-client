"""``cv submit``: the file copied into incoming/, then watch --auto-exit."""

from __future__ import annotations

import pytest

from cv_client.modes import submit
from cv_client.stages.approval import ApprovalLoop
from cv_client.stages.watcher import FolderWatcher
from cv_client.workspace import day

from conftest import JD_TEXT


@pytest.fixture(autouse=True)
def fast(api, monkeypatch, typist):
    monkeypatch.setattr(FolderWatcher.__init__, "__kwdefaults__", {"poll_seconds": 0.01})
    monkeypatch.setattr(
        ApprovalLoop.__init__, "__kwdefaults__", {**ApprovalLoop.__init__.__kwdefaults__, "poll_seconds": 0.01}
    )
    monkeypatch.setattr("cv_client.modes.HttpApi", lambda url, **kw: api)
    monkeypatch.setattr("sys.stdin", typist)


@pytest.fixture
def jd(tmp_path):
    path = tmp_path / "posting.txt"
    path.write_text(JD_TEXT, encoding="utf-8")
    return path


def test_the_posting_is_copied_and_watch_runs_until_nothing_is_left(config, jd, workspace, api):
    api.analysis = {**api.analysis, "should_apply": "YES"}
    assert submit.run(config, jd, workspace.root, assume_yes=True) == 0

    assert jd.read_text() == JD_TEXT, "copied, never moved"
    assert [p.name for p in workspace.cv.glob(f"{day()}/*")] == ["Acme_Corp_Head_of_IT"]
    assert api.calls == ["analyze", "create_cv", "events", "acknowledge"]


def test_a_failed_analysis_leaves_the_copy_under_error_and_exits_1(config, jd, workspace, api):
    api.fail_on = "analyze"
    assert submit.run(config, jd, workspace.root, assume_yes=True) == 1
    assert (workspace.error / day() / "posting.txt").read_text() == JD_TEXT


def test_a_name_already_in_incoming_is_not_replaced(config, jd, workspace, api, monkeypatch):
    monkeypatch.setattr(submit.watch, "run", lambda *a, **kw: 0)
    (workspace.incoming / "posting.txt").write_text("an earlier one")
    submit.run(config, jd, workspace.root)
    assert sorted(p.name for p in workspace.incoming.iterdir()) == ["posting.txt", "posting_2.txt"]


def test_a_missing_file_stops_before_anything(config, tmp_path, workspace, api):
    with pytest.raises(SystemExit):
        submit.run(config, tmp_path / "nope.txt", workspace.root)
    assert api.calls == []
