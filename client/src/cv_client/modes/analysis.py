"""``cv analysis`` — one posting in, its analysis out as JSON. Nothing else.

No detection, no question, no CV: the posting goes straight to the analysis,
by the ``--server_ver`` server or else the default. Everything else it says
goes to stderr, so stdout is only ever the result.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from ..api import CVError
from ..config import Config
from ..joblog import JobLog
from ..ui import fail
from ..workspace import JD_FILENAME
from . import connect


def run(config: Config, jd_file: Path) -> int:
    jd_file = Path(jd_file).expanduser()
    if not jd_file.is_file():
        fail(f"no such file: {jd_file}")

    [server] = config.targets
    calls = connect([server], verbose=config.verbose)[server.name]
    text = jd_file.read_bytes().decode("utf-8", errors="replace")
    job = {JD_FILENAME: text.encode("utf-8")}
    log = JobLog()
    try:
        reply = calls.make(lambda: calls.api.analyze(server.pack(), job, server.settings))
    except CVError as exc:
        calls.failed(log, exc)
        _report(log)
        return 1
    calls.keep_log(log, reply.items)
    if config.verbose:
        _report(log)

    print(json.dumps(reply.analysis, indent=2, ensure_ascii=False), flush=True)
    return 0


def _report(log: JobLog) -> None:
    """What happened, on stderr."""
    if log.lines:
        print("\n".join(log.lines), file=sys.stderr, flush=True)
