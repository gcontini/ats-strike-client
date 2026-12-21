"""The files of a job folder the stages read and write.

``job_description.txt`` and ``analysis.json`` are what every job folder holds.
The one file this package adds is ``approval_status.txt``: ``PENDING`` while a
CHECK posting waits in ``analyzed/`` for your answer, then what you decided.

A folder that already holds its CV is written like any other: each server is
sent what it stored there, and decides itself to render it rather than write
it again (see :class:`~cv_client.workspace.JobFiles`).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Optional

from ..workspace import ANALYSIS_FILENAME, JD_FILENAME

APPROVAL_FILENAME = "approval_status.txt"
APPROVED = "APPROVED"
DISCARDED = "DISCARDED"
#: A CHECK posting nobody has answered yet.
PENDING = "PENDING"

#: What ``should_apply`` may say.
SHOULD_APPLY = ("YES", "CHECK", "NO")


def problem(folder: Path) -> Optional[str]:
    """Why ``folder`` is not a job folder; ``None`` when it is one."""
    if not (folder / JD_FILENAME).is_file():
        return f"no {JD_FILENAME}"
    try:
        read_analysis(folder)
    except (OSError, ValueError) as exc:
        return f"no valid {ANALYSIS_FILENAME}: {exc}"
    return None


def read_jd(folder: Path) -> str:
    """The posting, whatever bytes it arrived as."""
    return (folder / JD_FILENAME).read_bytes().decode("utf-8", errors="replace")


def read_analysis(folder: Path) -> dict:
    return parse_analysis((folder / ANALYSIS_FILENAME).read_text(encoding="utf-8"))


def parse_analysis(text: str) -> dict:
    """The analysis as the server wrote it. The one field the client acts on,
    ``should_apply``, has to be there."""
    analysis = json.loads(text)
    if not isinstance(analysis, dict) or analysis.get("should_apply") not in SHOULD_APPLY:
        raise ValueError("no should_apply of YES, CHECK or NO")
    return analysis


def write_analysis(folder: Path, analysis: dict) -> None:
    (folder / ANALYSIS_FILENAME).write_text(json.dumps(analysis, indent=2, ensure_ascii=False), encoding="utf-8")


def read_approval(folder: Path) -> Optional[str]:
    """What ``approval_status.txt`` says, stripped and upper-cased; ``None``
    without one (or for a folder that moved on while this looked)."""
    try:
        return (folder / APPROVAL_FILENAME).read_text(encoding="utf-8").strip().upper()
    except (FileNotFoundError, NotADirectoryError):
        return None


def write_approval(folder: Path, decision: str) -> None:
    (folder / APPROVAL_FILENAME).write_text(f"{decision}\n", encoding="utf-8")


__all__ = [
    "APPROVAL_FILENAME",
    "APPROVED",
    "DISCARDED",
    "PENDING",
    "problem",
    "read_jd",
    "read_analysis",
    "parse_analysis",
    "write_analysis",
    "read_approval",
    "write_approval",
]
