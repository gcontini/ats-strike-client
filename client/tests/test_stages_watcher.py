"""A folder watched, and the watchers run side by side."""

from __future__ import annotations

import threading

from cv_client.stages.terminal import Console
from cv_client.stages.watcher import FolderWatcher, Watchers


class Records:
    """A strategy that only remembers what it was handed."""

    def __init__(self, *, fail_on=None, failures=0):
        self.handled: list = []
        self.fail_on = fail_on
        self.failures = failures

    def handle(self, entry):
        if entry.name == self.fail_on:
            raise RuntimeError("a bug")
        self.handled.append(entry.name)


def test_each_visible_entry_in_name_order(tmp_path):
    for name in ("b.txt", "a_folder", ".hidden", ".tmp_folder"):
        (tmp_path / name).mkdir() if "folder" in name else (tmp_path / name).write_text("x")
    strategy = Records()
    FolderWatcher(tmp_path, strategy).scan()
    assert strategy.handled == ["a_folder", "b.txt"]


def test_a_missing_folder_is_nothing_to_do(tmp_path):
    strategy = Records()
    FolderWatcher(tmp_path / "nope", strategy).scan()
    assert strategy.handled == []


def test_a_stopped_scan_starts_nothing_new(tmp_path):
    (tmp_path / "a.txt").write_text("x")
    stop = threading.Event()
    stop.set()
    strategy = Records()
    FolderWatcher(tmp_path, strategy).scan(stop)
    assert strategy.handled == []


def test_the_watchers_stop_when_the_foreground_returns(tmp_path):
    (tmp_path / "a.txt").write_text("x")
    strategy = Records()
    seen = threading.Event()

    def foreground(stop):
        seen.wait(5)

    def handle(entry, original=strategy.handle):
        original(entry)
        seen.set()

    strategy.handle = handle
    watchers = Watchers({"one": FolderWatcher(tmp_path, strategy, poll_seconds=0.01)}, foreground, Console())
    assert watchers.run() == 0
    assert "a.txt" in strategy.handled


def test_a_failed_posting_makes_the_exit_code_1(tmp_path):
    watchers = Watchers({"one": FolderWatcher(tmp_path, Records(failures=1))}, lambda stop: None, Console())
    assert watchers.run() == 1


def test_a_crashed_watcher_stops_everything_loudly(tmp_path, capsys):
    (tmp_path / "bad.txt").write_text("x")

    def foreground(stop):
        assert stop.wait(5), "the crash must stop the foreground too"

    watcher = FolderWatcher(tmp_path, Records(fail_on="bad.txt"), poll_seconds=0.01)
    assert Watchers({"incoming": watcher}, foreground, Console()).run() == 1
    out = capsys.readouterr().out
    assert "✗ the incoming watcher stopped" in out and "RuntimeError: a bug" in out
    assert (tmp_path / "bad.txt").exists(), "left where it was"
