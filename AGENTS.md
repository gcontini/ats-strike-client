# Working in this repository

Rules the code follows. They are not style preferences; each one is here
because breaking it has a cost we have already paid once. They come from the
ats-strike repository, where the client lived until it moved here.

## Shape

- **One job per class.** `HttpApi` speaks HTTP and nothing else. `Workspace`
  owns paths and moves and nothing else. Each state folder's strategy
  (`IncomingStrategy`, `AnalyzedStrategy`, `ApprovedStrategy`) decides where
  an entry of that folder goes next. If you cannot say what a class
  does in one sentence without "and", split it.
- **Depend on protocols, not implementations.** `CVApi`, `JDSource`,
  `Reviewer`, `Tracker` exist so the modes can be tested with no server, no
  terminal and no spreadsheet.
- **The folder is the state.** A posting's state is the folder it is in:
  `incoming/`, `analyzed/`, `approved/`, then `CV/`, `discarded/` or
  `error/`. Nothing else holds it — no queue, no lock, no table to recover at
  startup — and every move is a rename.
- **One-way dependencies:** `client → contracts`. The client never imports the
  server or the pipeline, and talks to them over HTTP only;
  `client/tests/test_architecture.py` enforces it. The contracts package
  imports nothing but pydantic — it is loaded by a frozen executable and has
  to stay cheap.
- **No hidden global state.** Configuration is passed in, not imported.
  Anything cached at module level must be immutable; anything personal must
  not be cached at all.

## Restraint

- **Build what was asked.** No speculative options, no "while we are here".
  A knob nobody asked for is a knob that must be documented, tested and kept
  working.
- **Prefer deleting.** Less surface has consistently been the better answer.
- **Simple over clever.** Each state folder has one `FolderWatcher` on a
  thread of its own, taking one entry at a time; the approval loop, which asks
  you, is on the main thread. A CV takes minutes, and it is written while you
  read the next posting. That is the one concurrency there is: nothing inside
  a watcher runs in parallel, and several servers write one after the other.
- **KISS: this runs for one person, not at scale.** Don't add retries,
  caching layers, queues, connection pools or config knobs to handle load that
  will never arrive.

## Tests

- No test may need an API key, a network or a terminal.
- Fake at the boundary: `CVApi` is a protocol, and the modes run against an
  in-memory one. The real client against real servers is
  ats-integration-tests' job, not this repository's.

## House rules

- `uv` for everything: `uv sync`, `uv run pytest`, `uv lock`.
- `contracts/` is a git submodule, the ats-strike-contract repository, shared
  with the server. Change it there, not as a copy; a change is a commit in
  that repository plus the new pointer here.
- Do not commit or push. Changes are left in the working tree for review.
