"""The clipboard: each copied posting checked, then written into ``incoming/``."""

from __future__ import annotations

import pytest

from cv_client.stages.feed import ClipboardFeed

from conftest import JD_TEXT


class Clipboard:
    """Each text copied once, then nothing new."""

    def __init__(self, *copied):
        self.copied = list(copied)

    def poll(self):
        return self.copied.pop(0) if self.copied else None


@pytest.fixture
def feed_of(workspace, calls, console):
    return lambda *copied: ClipboardFeed(Clipboard(*copied), calls, workspace.incoming, console)


def test_a_copied_posting_becomes_a_file_in_incoming(feed_of, workspace, api):
    written = feed_of(JD_TEXT).poll()

    assert written.parent == workspace.incoming
    assert written.name.startswith("clipboard-") and written.suffix == ".txt"
    assert written.read_text() == JD_TEXT
    assert api.calls == ["detect"]
    assert [p.name for p in workspace.incoming.iterdir()] == [written.name], "no hidden leftover"


def test_nothing_new_on_the_clipboard_does_nothing(feed_of, api):
    assert feed_of().poll() is None
    assert api.calls == []


def test_text_that_fails_the_free_check_is_never_written_nor_sent(feed_of, workspace, api, capsys):
    assert feed_of("hunter2").poll() is None
    assert api.calls == []
    assert not any(workspace.incoming.iterdir())
    assert "not a job description (7 chars, nothing kept)" in capsys.readouterr().out


def test_text_the_server_says_is_no_posting_is_not_kept(feed_of, workspace, api):
    api.is_jd = False
    assert feed_of(JD_TEXT).poll() is None
    assert not any(workspace.incoming.iterdir())


def test_a_failed_detection_keeps_nothing_and_says_so(feed_of, workspace, api, capsys):
    api.fail_on = "detect"
    assert feed_of(JD_TEXT).poll() is None
    assert not any(workspace.incoming.iterdir())
    out = capsys.readouterr().out
    assert "detect failed" in out and "copy it again" in out


def test_two_postings_copied_in_the_same_second_get_two_files(feed_of, workspace):
    feed = feed_of(JD_TEXT, JD_TEXT + " again")
    first, second = feed.poll(), feed.poll()
    assert first != second
    assert len(list(workspace.incoming.iterdir())) == 2
