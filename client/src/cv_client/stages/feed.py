"""``clipboard``'s way in: each posting you copy, checked and dropped into ``incoming/``.

The free check comes first, so copying a password or a line of code never
writes anything, anywhere, nor reaches the network. Then the default server
says whether the text is a posting at all. What passes both is written into
``incoming/``, and from there on it is a posting like any other.
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Optional, Protocol

from cv_contracts import static_jd_guess

from ..api import CVError
from ..workspace import JD_FILENAME, free
from .calls import Calls
from .terminal import Console, TaggedLog

#: What a copied posting is called in ``incoming/``: in the order it was
#: copied, and never the name of an earlier one filed under ``error/`` the same day.
NAME_FORMAT = "clipboard-%y-%m-%d-%H-%M-%S.txt"


class JDSource(Protocol):
    """Where postings come from."""

    def poll(self) -> Optional[str]:
        """The next new text, or ``None`` if nothing new has arrived."""
        ...


class ClipboardFeed:
    """Each new text from a source that is a posting, written into ``incoming/``."""

    def __init__(self, source: JDSource, calls: Calls, incoming: Path, console: Console) -> None:
        self.source = source
        #: The default server's: it says what is a posting.
        self.calls = calls
        self.incoming = Path(incoming)
        self.console = console

    def poll(self) -> Optional[Path]:
        """Read the source once: the file a new posting became, or ``None``."""
        text = self.source.poll()
        if text is None:
            return None
        log = TaggedLog(self.console, "clipboard")
        if not static_jd_guess(text):
            log.step(f"✗ not a job description ({len(text)} chars, nothing kept)")
            return None
        try:
            detection = self.calls.make(lambda: self.calls.api.detect({JD_FILENAME: text.encode("utf-8")}))
        except CVError as exc:
            self.calls.failed(log, exc)
            log.step("✗ nothing kept: copy it again")
            return None
        if not detection.is_job_description:
            log.step("✗ not a job description (nothing kept)")
            return None
        target = free(self.incoming / datetime.now().strftime(NAME_FORMAT))
        # Hidden while it is written: the watchers skip names starting with ".".
        staged = target.with_name(f".{target.name}")
        staged.write_text(text, encoding="utf-8")
        staged.rename(target)
        log.step(f"📋 copied into incoming/{target.name}")
        return target


__all__ = ["JDSource", "ClipboardFeed"]
