"""ats-strike client: the CLI that turns job descriptions into CV folders.

It holds your data and does the filing; the servers hold the API keys and do
the writing. Nothing here calls a model, and nothing here knows what a
server's files mean: it sends each server its folder and stores what it is
told to store.

- ``cli`` / ``modes`` — what it does: watch, clipboard, submit, submit-raw,
  analysis, render, reset, version.
- ``stages`` — the state folders a posting moves through, a watcher on each,
  and the loop that asks you.
- ``sources`` — the clipboard.
- ``workspace`` — the output tree, every move inside it, and each server's
  files in a job folder.
- ``api`` — the only module that knows HTTP; ``cvjob`` follows a CV session.
- ``config`` / ``servers`` — cv.toml, and the server folders it lists.
- ``tracking`` — applications.xlsx.
- ``joblog`` — log.log, including what each model call cost.
"""

from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("ats-strike-client")
except PackageNotFoundError:  # a source tree that was never installed
    __version__ = "unknown"

__all__ = [
    "api",
    "cli",
    "config",
    "cvjob",
    "joblog",
    "modes",
    "servers",
    "sources",
    "stages",
    "tracking",
    "ui",
    "workspace",
]
