"""``cv analysis``: one posting in, its analysis out, nothing else."""

from __future__ import annotations

import json
from dataclasses import replace

import pytest

from cv_client import cli
from cv_client.modes import analysis as analysis_mode

from conftest import JD_TEXT, LOG_LINE, FakeApi, analysis, make_server, write_cv_toml


@pytest.fixture
def posting(tmp_path):
    jd = tmp_path / "posting.txt"
    jd.write_text(JD_TEXT)
    return jd


@pytest.fixture
def apis(api, monkeypatch):
    """Each server's fake, by its URL: the mode's own HttpApi, replaced."""
    by_url = {"http://v11.invalid": api, "http://v05.invalid": FakeApi()}
    monkeypatch.setattr("cv_client.modes.HttpApi", lambda url, **kw: by_url[url])
    return by_url


def test_json_goes_to_stdout_and_nothing_is_detected(posting, config, api, apis, tmp_path, capsys):
    assert analysis_mode.run(config, posting) == 0

    assert json.loads(capsys.readouterr().out) == analysis()
    assert api.calls == ["analyze"]
    assert api.seen_job == {"job_description.txt": JD_TEXT.encode()}


def test_the_server_folder_is_what_is_sent(posting, config, server, api, apis, tmp_path):
    (server.folder / "sys_prompt_analysis.txt").write_text("MY PROMPT")
    analysis_mode.run(config, posting)

    assert api.seen_pack["sys_prompt_analysis.txt"] == b"MY PROMPT"


def test_server_ver_is_used_and_the_default_never_is(posting, config, servers_dir, api, apis, tmp_path):
    v05 = make_server(servers_dir, "v05")
    analysis_mode.run(replace(config, targets=(v05,)), posting)

    assert apis["http://v05.invalid"].calls == ["analyze"]
    assert api.calls == []


def test_a_missing_posting_stops_before_the_server(config, api, apis, tmp_path):
    with pytest.raises(SystemExit):
        analysis_mode.run(config, tmp_path / "nope.txt")
    assert api.calls == []


def test_a_failure_is_reported_on_stderr_with_its_request(posting, config, api, apis, tmp_path, capsys):
    api.fail_on = "analyze"
    assert analysis_mode.run(config, posting) == 1

    captured = capsys.readouterr()
    assert captured.out == ""
    assert "analyze failed" in captured.err
    assert "request id: failed-request" in captured.err


def test_the_server_s_log_lines_show_on_stderr_with_verbose_only(posting, config, apis, tmp_path, capsys):
    analysis_mode.run(config, posting)
    assert LOG_LINE not in capsys.readouterr().err
    analysis_mode.run(replace(config, verbose=True), posting)
    assert f"  v11 {LOG_LINE}" in capsys.readouterr().err


def test_only_the_result_goes_to_stdout(posting, servers_dir, server, apis, tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("ATS_CONFIG", raising=False)
    write_cv_toml(servers_dir, ["v11"])

    assert cli.main(["analysis", "--in", str(posting), "--data-dir", str(servers_dir), "-v"]) == 0

    captured = capsys.readouterr()
    assert json.loads(captured.out) == analysis(), "only the result on stdout"
    assert captured.err.startswith("version "), "-v says which build on stderr"


def test_server_ver_on_the_command_line(posting, servers_dir, server, apis, tmp_path, monkeypatch, capsys):
    make_server(servers_dir, "v05")
    write_cv_toml(servers_dir, ["v11", "v05"])

    assert cli.main(["analysis", "--in", str(posting), "--data-dir", str(servers_dir), "--server-ver", "v05"]) == 0
    assert apis["http://v05.invalid"].calls == ["analyze"]
    assert apis["http://v11.invalid"].calls == []
