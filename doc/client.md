# The client

One executable, eight modes. It keeps your CV data on your machine and sends it,
per request, to the servers that hold the model API keys and the LaTeX
toolchain. No Python, no API key and no LaTeX install of your own.

It talks to any server that speaks [protocol 3](https://github.com/gcontini/ats-strike-contract/blob/main/PROTOCOL.md), and to several of
a server's pipelines: each writes its own CV of the same posting, side by side,
into the same job folder. The client knows nothing about any of them but their
name and where they are: it sends each one its own folder of files and keeps
what it is told to keep.

```text
cv [global options] MODE [mode options]
```

Global options work on either side of the mode name: `cv -v submit
posting.txt` and `cv submit -v posting.txt` do the same thing.

## Which mode

| Mode | What it is for | Asks before spending | Spreadsheet, cover letter |
|---|---|---|---|
| `watch` | postings arriving as files | CHECK postings only (none with `--yes`) | yes, optional |
| `clipboard` | postings you copy | the same | yes, optional |
| `submit` | one file, right now | the same | yes, optional |
| `submit-raw` | just the CV, in the current folder | **no** | no |
| `analysis` | just the analysis, as JSON | **no** | no |
| `render` | a CV you have edited → PDF | no — costs no model call | no |
| `reset` | drop the runs the server still keeps | no — costs no model call | no |
| `version` | which build is this, and the servers' | no | no |

## The state folders

`watch`, `clipboard` and `submit` work in `--out` (the current folder by
default). It holds one folder per state, and **the folder a posting is in is
its state**: there is nothing else to keep in sync, and stopping at any point
loses nothing.

```mermaid
flowchart LR
    IN["<b>incoming/</b><br/>a posting, or a job folder"] -->|"analysed"| AN["<b>analyzed/</b>"]
    IN -->|"not a posting,<br/>or the call failed"| ERR["error/&lt;day&gt;/"]
    AN -->|"YES, or you said y"| AP["<b>approved/</b>"]
    AN -->|"CHECK: PENDING,<br/>waiting for you"| AN
    AN -->|"NO, or you said n"| DISC["discarded/&lt;day&gt;/"]
    AP -->|"written"| CV["CV/&lt;day&gt;/"]
    AP -->|"no server wrote it"| ERR
```

Each of `incoming/`, `analyzed/` and `approved/` has a watcher of its own, on
its own thread, taking what is there one entry at a time, in name order. So the
CVs are written while the next posting is analysed and while you read the one
in front of you. Names starting with `.` are ignored everywhere: that is how a
folder being written is kept out of sight until it is complete.

| Where | What happens |
|---|---|
| `incoming/`, a file | Read as UTF-8 text, whatever its name. Binary, or under 500 or over 30 000 characters: it goes to `error/<day>/` with a `.log` beside it, and nothing is sent. Otherwise the default server analyses it, `analyzed/<Company>_<Title>/` is written with `job_description.txt`, `analysis.json` and `log.log`, and only then is the file deleted. A failed call files it under `error/<day>/` with the server's request id. |
| `incoming/`, a folder | It needs `job_description.txt` and a valid `analysis.json`: then it moves into `analyzed/` as it is, with no model call. Otherwise it goes to `error/<day>/` with a `log.log` inside saying why. |
| `analyzed/` | `should_apply` YES → `approved/`. NO → `discarded/<day>/`. CHECK → it is up to its `approval_status.txt`: none → `PENDING` is written, and you are asked; `APPROVED` → `approved/`; `DISCARDED` → `discarded/<day>/`; `PENDING` → it waits; anything else, or an `analysis.json` that does not validate → `error/<day>/`. |
| `approved/` | Each server that writes this run writes its CV, one after the other; the default server also writes the cover letter, if asked. When at least one wrote, the folder goes to `CV/<day>/` and gets a spreadsheet row (unless it already held a `cv_*.pdf`: a re-render is not a new application); when none did, to `error/<day>/`. |

A move never overwrites: a name already taken gets `_2`, `_3`. Only
`error/<day>/` replaces what has the same name.

**Retrying** is moving a folder: from `error/` back into `incoming/`. A
folder that already holds its CVs (`v11/cv.json`, …) is sent to each server
with what that server stored, and rendered again — one LaTeX compile, no model
call, no new spreadsheet row. To have a CHECK posting written without being
asked, write `APPROVED` into its `approval_status.txt`. `approval_status.txt`
is read for CHECK postings only: a YES or NO posting goes where its analysis
says.

### Your answer

A CHECK posting shows you its text and its analysis, and waits:

```text
y = write the CV (or paste the posting URL), n/d = discard, s = skip, q = quit
> https://jobs.example.com/12345
```

- `y`, or the posting URL: `APPROVED`. The URL is stored in `analysis.json`
  and goes to the spreadsheet.
- `n` or `d`: `DISCARDED`.
- `s`: asked again after the others (with `--auto-exit`: it stays `PENDING`).
- `q`: quit.

Your answer is written into its `approval_status.txt`, and the `analyzed/`
watcher moves the folder. Anything typed before a posting was on screen is
thrown away, so a stray `y` never approves one you have not read, and what the
watchers print is held back until you have answered.

### Stopping

**`q`** works at any time, also when nothing is waiting for you: each watcher
finishes the entry it has started, then the client exits. **Ctrl-C** stops at
once. Either way, everything is in a state folder, and the next start carries
on from there: a posting still in `incoming/` is analysed again, and a CV cut
off half-way, still in `approved/`, is replayed by the server rather than paid
for twice (see [A CV that was interrupted](#a-cv-that-was-interrupted)).

**`--yes`** asks nothing: CHECK postings wait in `analyzed/`, `PENDING`, for
a run without `--yes`.

**`--auto-exit`** quits by itself once nothing is left to do, checked in this
order: `incoming/` is empty, every folder in `analyzed/` is `PENDING` and has
been asked about once (with `--yes`, `PENDING` is enough), and `approved/` is
empty. With `--generate-cv no` and no letter, `approved/` is not waited for.

## The modes

### `watch` — drop files into a folder

```bash
cv watch --out ~/applications
```

The state folders, until you quit. Drop postings (or job folders) into
`incoming/`.

### `clipboard` — copy a posting, get a CV

```bash
cv clipboard --out ~/applications
```

`watch`, and each posting you copy is written into `incoming/` as
`clipboard-<date-time>.txt`. What you copy has to pass the free local check
(500 to 30 000 characters of text), then the default server's posting
detection (one small model call). If either says no, or the call fails,
nothing is written and the line says so. A password or a line of code never
leaves the machine.

The clipboard is read between questions, not while one is on screen: of two
postings copied while you are reading one, only the second is kept.

On Linux the clipboard needs a helper — `apt install xclip` (X11) or
`wl-clipboard` (Wayland) — and a reachable `DISPLAY`/`WAYLAND_DISPLAY`. The
client probes it at startup and stops if it cannot read it. Over SSH, use
`watch`.

### `submit` — one file, once

```bash
cv submit posting.txt --out ~/applications
```

Copies `posting.txt` into `incoming/`, then runs `watch --auto-exit` with the
same flags. The file you name is copied, never moved. Since it is a whole
`watch` run, it also works through whatever else waits in the state folders,
and asks about every `PENDING` posting once (unless `--yes`).

### `submit-raw` — just the CV, right here

```bash
cv submit-raw posting.txt
cv submit-raw posting.txt -o cv.pdf -o cv.json -o cv.tex
```

The CV and nothing else: no detection, no analysis, no question before
spending, no cover letter, no spreadsheet, no folders. Files land in the
directory you are standing in. It is written by the default server, or by the
one `--server_ver` names.

`-o` is repeatable and the suffix is the whole instruction — `.pdf` writes the
PDF, `.json` the `cv.json` the server stored, `.tex` its `cv.tex`. A name you chose is overwritten
without asking, because a name you chose is a name you meant. With no `-o` you
get one PDF named after the posting (`posting.txt` → `posting.pdf`), and a
second run counts up to `posting_1.pdf` rather than replacing it.

### `analysis` — just the analysis

```bash
cv analysis --in posting.txt | jq .should_apply
```

The analysis and nothing else, printed as JSON on stdout — nothing else is,
so it pipes straight into `jq`; failures go to stderr. It is made by the
default server, or by the one `--server_ver` names. That server folder needs
`candidate_profile.json` and `candidate_preferences.md`, and it costs one
model call.

### `render` — compile an edited CV

```bash
cv render ~/applications/CV/26-01-15/Acme_Head_of_IT/v11/cv.json
cv render ~/applications/CV/26-01-15/Acme_Head_of_IT/v2/cv.tex --server_ver v2 --output /tmp/preview.pdf
```

Give it a `.json` document to render from the content, or a `.tex` to compile
a hand-edit: it is sent as `cv.json` or `cv.tex` by its suffix, with the
default section's pipeline and folder (or the `--server_ver` one's), so the
template and the images are the ones it would use today. Only the PDF is kept: it
lands next to the input unless `--output` says otherwise. Costs one LaTeX
compile and no model call. A failed render prints the end of the TeX log,
which says where the LaTeX breaks.

### `reset` — drop what the server keeps

```bash
cv reset
```

Deletes every CV session the default server still has — or each
`--server_ver` one's — whichever of that server's pipelines wrote it, except
one whose CV is still being written, and says how many it deleted (see [A CV that was interrupted](#a-cv-that-was-interrupted)).

### `version` — which build is this

```bash
cv version
```

Prints `version x.y.z`, then asks every server in `cv.toml` for its version
and its protocol, and says whether they can talk: a server on another
protocol is one the client refuses to talk to, and `cv version` exits 1. The
client's line is printed first and never depends on the rest, so it answers
even when the configuration is wrong or a server is down; the server line then
says it was not checked, and the exit code stays 0. Every `--verbose` run
prints the first line at startup, which is what you want in a bug report.

## Several servers

Without `--server_ver`, only the default server writes CVs. With it — once or
more on `watch`, `clipboard` and `submit` — the named servers write one each,
one after the other, and the default still analyses every posting, once:

```bash
cv watch --server_ver v11 --server_ver v2
```

The folder is delivered once every server has finished or failed: to `CV/`
when at least one wrote its CV — the failure is in `log.log` and in the exit
code — and to `error/` when none did. The spreadsheet row points at the
default server's PDF when there is one, else at the first one written.

`analysis`, `render` and `submit-raw` take a single `--server_ver`, which
replaces the default. `reset` takes several; `version` takes none, it checks
them all. A name that is not a section of `cv.toml` stops the client before
anything starts.

## A CV that was interrupted

A CV is a session on the server, named after the pipeline and the posting's
text: the session id is the SHA-256 of the pipeline's name, a newline and the
`job_description.txt`, which the client sends as `X-Request-Id`. While the CV is written the client follows it, printing each
step and storing everything the server sends — each step's result, each line
it logs, what each model call cost, the total, the PDF; once everything is
stored, the client tells the server, which deletes the session. Anything in
between costs nothing:

- **A dropped connection** is picked up again on its own, from the last thing
  received.
- **A client that died** — a closed laptop, Ctrl-C, a crash: start it again
  (the posting is still in `approved/`), or run the same posting with
  `submit-raw`, and the server replays the run from the start, still going or
  already finished, instead of writing a new CV. `↺ … replaying it` says so.
- **`cv reset`** drops those runs, so the next one writes the CV from scratch:
  for when you changed your profile, your template, a prompt or a `[settings]`
  value in between, none of which change the posting's text. A run still being
  written is not dropped.

A session nobody came back for is kept for a day (the server's
`ATS_SESSION_TTL_DAYS`).

## Options

### Global

| Flag | What it does |
|---|---|
| `--config FILE` | Use this `cv.toml` instead of looking for one. |
| `--data-dir DIR` | The folder that holds `cv.toml`. Default: the current folder. |
| `-v`, `--verbose` | Print `version x.y.z` at startup, then what each server reports about each finished step — what it produced, tokens, thinking tokens, elapsed — every line it logs (one per model call, and the `Σ` total), the CV's session id and the `/healthz` attempts. |

### Per mode

| Flag | Modes | What it does |
|---|---|---|
| `--server_ver NAME` | clipboard, watch, submit, reset | A `[servers.<name>]` section of `cv.toml`. Repeatable: each one named writes its own CV (or is reset). Default: the default server. `--server-ver` is the same flag. |
| `--server_ver NAME` | analysis, render, submit-raw | Once: the server to use instead of the default. |
| `--out DIR` | clipboard, watch, submit | The folder holding the state folders and `applications.xlsx`. Default: the current folder. |
| `--cover-letter no\|yes` | clipboard, watch, submit | Also write a cover letter. The default server writes it. Default `no`. |
| `--generate-cv yes\|no` | clipboard, watch, submit | Write the CV. Default `yes`. With `no`, `--cover-letter yes` writes only the letter; otherwise approved postings wait in `approved/`. |
| `--yes` | clipboard, watch, submit | Never ask. Unattended runs spend tokens on their own. CHECK postings wait in `analyzed/`, `PENDING`, for a run without `--yes`. |
| `--auto-exit` | watch | Quit once nothing is left to do (see [Stopping](#stopping)). `submit` always does. |
| `--no-xlsx` | clipboard, watch, submit | Do not record delivered CVs in the spreadsheet. |
| `--in FILE` | analysis | The posting to analyse. Required. |
| `-o FILE` | submit-raw | Write one output here: `.pdf`, `.json` or `.tex`. Repeatable. |
| `--output FILE` | render | Where to write the PDF. Default: beside the input. |

Exit code is `0` when nothing failed, `1` when a posting failed on a server
call, or the client could not start (a missing server folder, an unreachable
server, a bad config).

## Configuration

Your data folder holds the client, its `cv.toml`, the state folders and the
server folders:

```text
gab/                               the data folder: where cv.toml is
  cv(.exe)   cv.toml
  incoming/  analyzed/  approved/  CV/  discarded/  error/  applications.xlsx
  v11/                             a server folder, named by a section of cv.toml
    candidate_profile.json  candidate_data.json  candidate_preferences.md
    candidate_signature.png  sys_prompt_*.txt  resume.tex.jinja  ...
    cache/                         the server's own; sent with every request
  v2/ ...
```

A flag beats `cv.toml`. Nothing is read from a server folder: everything in it
is sent.

### `cv.toml`

Looked for as `--config`, then `$ATS_CONFIG`, then `cv.toml` in `--data-dir`
(the current folder by default).

```toml
default_server = "v11"            # analyses postings, writes the letter; optional with one server
cover_letter = "no"               # no | yes
verbose      = false              # same as -v on every run

[servers.v11]                     # one section per server
folder  = "v11"                   # its server folder, relative to this file
url     = "https://ats-strike.example.run.app/v3"
pipeline = "v1"                   # the server's pipeline that writes this section's CVs
token   = "the-bearer-token"      # only if the server requires one

[servers.v11.settings]            # sent as is; what it means is the server's
pages = 2
[servers.v11.settings.extra_body.cv]   # a v1 setting
temperature = 0.4

[servers.v2]                      # another pipeline of the same server
folder  = "v2"                    # two sections may also share a folder
url     = "https://ats-strike.example.run.app/v3"
pipeline = "v2"
```

A server's name is its section's name, not its folder's: the name
`--server_ver` takes, the suffix of its PDFs and the job sub-folder it stores
in. `folder`, `url` and `pipeline` are required. `pipeline` only matters to
the calls that make a CV: the posting check, the analysis and the letter are
the same whatever it says. Every section is read at start, used or
not: a missing `folder`, `url` or `pipeline`, a folder that does not exist, a
`default_server` or `--server_ver` that names no section, or no default for a
mode that needs one, stops the client before anything starts.

Exactly one server is the default: it analyses every posting, in every
mode, and writes the cover letter. `settings` is forwarded to the server
untouched with every request, so its keys are whatever that server reads. For
pipeline `v1`: `pages` (the page limit the CV must fit, default 2) and
`extra_body.<role>` — what one model role runs on instead of the server's
`models.toml` settings, all of them, not just the keys you set. The v1 roles
are the CV's steps: `jd_evaluation`, `profile_scoring`, `format_selection`,
`cv`, `duties`, `validation`, `highlight`. `extra_body.analysis` and
`extra_body.letter` are read whatever the pipeline. `v2` reads no setting of
its own.

`cv.toml` holds the tokens, so it is git-ignored.

### A server folder

Every file in it is sent with every request to each server whose section
names it, sub-folders included, under its path relative to the folder — and
only that server's folder: nothing is taken from anywhere else, so each one
is self-contained. What a file is for is the server's business; pipeline `v1`,
the analysis and the letter read these (`v2` has its own prompt set):

| File | What it is | Needed |
|---|---|---|
| `candidate_profile.json` | Everything you have ever done. The models tailor the CV from this — the more complete, the better. Its `experiences` each need an `id` and `duties`. | **yes** |
| `candidate_data.json` | Name, email, phone, LinkedIn, languages, location, education. Printed by the template as-is; no model is shown it. Its `name` also names your PDFs. | **yes** |
| `candidate_preferences.md` | What you want from a job, in prose. Scored against each posting. | for analysis |
| `resume.tex.jinja` | Your own LaTeX template. | no — the server's is used |
| `sys_prompt_jd_evaluation.txt`, `sys_prompt_profile_scoring.txt`, `sys_prompt_format_selection.txt`, `sys_prompt_cv_body.txt`, `sys_prompt_cv_duties.txt`, `sys_prompt_validation_body.txt`, `sys_prompt_validation_duties.txt`, `sys_prompt_highlight.txt`, `sys_prompt_letter.txt`, `sys_prompt_analysis.txt` | Your own prompts. | no — same |
| `cv_body_schema.json`, `cv_duties_schema.json` | Your own JSON schemas for the CV body and for an experience: the writer is shown them, so a field you add here and in your template reaches the page. | no — same |
| `*.png`, `*.jpg`, `*.jpeg` | Images, under their own file name — the name your template includes them under. `candidate_signature.png` is just one such image: the stock template includes it, and the server has a blank one if you do not. | no |
| `cache/` | The server's own store: where it keeps things between requests. Leave it alone. | — |

Start from the fictional set in the repository's `examples/candidate/`, and
from `client/cv.toml.example`.

### Environment

| Variable | What it does |
|---|---|
| `ATS_CONFIG` | Path to `cv.toml`. Beaten by `--config`. |

## Job folders

```text
~/applications/
├── incoming/                            postings and job folders to read
├── analyzed/                            analysed; PENDING ones wait for you
├── approved/                            waiting for their CVs
├── CV/
│   └── 26-01-15/
│       └── Acme_Corp_Head_of_IT/
│           ├── cv_jordan_rivera_head_of_it.pdf       the default server's CV
│           ├── cv_jordan_rivera_head_of_it_v2.pdf    any other section's: its name at the end
│           ├── analysis.json            match score, salary, skills, gaps
│           ├── job_description.txt      the posting, whatever the file was called
│           ├── approval_status.txt      your answer, when you were asked
│           ├── cover_letter.txt         with --cover-letter
│           ├── log.log                  every step, and each server's own lines
│           ├── v11/                     what v11 stored: cv.json, cv.tex,
│           │                            steps/*.json, the images cv.tex includes
│           └── v2/                      what v2 stored
├── discarded/26-01-15/…                 postings you or the analysis said no to
├── error/26-01-15/…                     rejected or failed, with a .log beside it
└── applications.xlsx                    one row per delivered posting
```

File names come from `name` in the server folder's `candidate_data.json` and
the analysis' job title, not from the server. Where each thing a server sends
lands, for server `S` with folder `F`:

| What the server sends | Where it goes |
|---|---|
| a log line | `log.log`, as `  S <line>` |
| a step (`cv.json`, `cv.tex`, `steps/…`) | `<job>/S/<name>` |
| the CV | `<job>/cv_<you>_<title>.pdf` for the default server, else `…_S.pdf` |
| a cache file | `F/cache/<name>` |
| a cache log line | appended to `F/cache/log.log` |
| anything this client does not know, or a name that would leave its folder | skipped, with a line in `log.log` |

After the PDF, the server folder's top-level images are copied into `<job>/S/`
too, so `cv.tex` there compiles by hand. A server is sent `job_description.txt`,
`analysis.json` and everything in its own subfolder — which is how a folder
that already holds its CV is rendered rather than written again.

To revise a CV: edit `<job>/v11/cv.json` and run `cv render` on it — one
LaTeX compile, no model calls. Editing the `.tex` and rendering that works
too. The spreadsheet's own header row is the schema: rename, reorder or add
columns in your copy and the rows follow. A column named like a field of the
analysis (`jd_language`, `match_percentage`, ...) is filled from it, as far as the
server sent that field; a column your copy lacks is not added.

`log.log` holds the client's steps, and every line each server logged for the
job — the analysis, the CV as it streamed in, the letter — under the server's
name:

```text
2026-01-15T09:30:12 ✍ v11: writing the CV (this takes minutes)...
2026-01-15T09:30:12    started
2026-01-15T09:30:12    jd_evaluation
  v11 2026-01-15T09:30:33+00:00 INFO    [cv.jd_evaluation]   ⏱ [jd_evaluation] deepseek-flash 21.2s | input=1847, thinking=7256, output=832, …
2026-01-15T09:30:33    profile_scoring
…
  v11 2026-01-15T09:35:24+00:00 INFO    [run] Σ 21 model call(s), 961.4s | input=64148, thinking=161200, output=14091
2026-01-15T09:35:25 v11: CV Path: cv_jordan_rivera_head_of_it.pdf
```

One line per model call is what it cost, and the `Σ` line is the whole run —
failed attempts included. The steps that make several calls make them at
once, so the calls' seconds add up to more than the run took.

`steps/` holds what each step handed the next one, as the server streamed it (here,
pipeline `v1`): the posting's key points, your profile with its scores and the evidence
for them, the format chosen and why, the CV before and after validation, and
the highlighted CV. A CV that failed half-way keeps the steps it finished,
under `error/`.

## What leaves your machine

Per request, to each server: the posting text and, for a job folder, its
`analysis.json` and what that server stored for the job; and every file of
that server's folder — your `candidate_profile.json`,
`candidate_preferences.md`, `candidate_data.json`, every image, prompt and
template you put there, and its `cache/`. So keep nothing in a server folder
you would not send to that server. Whether *the model provider* keeps what it is shown
is between you and whoever runs the server — the same question as with any
hosted model.

**No model is ever shown your `candidate_data.json`.** It is sent because the
server compiles the CV to count its pages, and a page count taken with the
contact block missing is not the page count of the CV you will send; it goes
to the LaTeX template and nowhere else.

Nothing at all is sent for text that fails the local length and binary checks,
so a copied password or a screenful of code never leaves the machine. The
server keeps a CV's session — what the job logged and the finished CV — until
the client has saved the files, or for a day at most, and keeps nothing else.

## Troubleshooting

| What you see | What to do |
|---|---|
| `cannot reach the ats-strike server at …` | The server is down or the URL is wrong. `curl <url>/healthz` to check. |
| `did not come up after 3 attempts` | The server was unreachable on three tries two seconds apart — a cold container may need longer; try again. |
| `401` / `a valid bearer token is required` | The server wants a token: set `token` in its `cv.toml` section. |
| `speaks protocol 2, this client speaks protocol 3` | That server is too old for this client (or too new): update one of them. `cv version` checks without sending anything. |
| `file 'candidate_profile.json' is required` | Put it in that server's folder: the client sends nothing from anywhere else. |
| `no default_server is set in cv.toml` / `default_server v20: no such server` | With more than one server configured, `cv.toml` must name one of their sections in `default_server`. |
| `--server_ver v20: no such server` | The name is a `[servers.<name>]` section of `cv.toml`. |
| `no clipboard here: neither DISPLAY nor WAYLAND_DISPLAY…` | Install `xclip` or `wl-clipboard`, or use `watch`. |
| `429` / `all job slots are busy` | The server is at capacity. Try again shortly. |
| `✗ not a job description (412 chars, nothing kept)` | What you copied is a fragment. Nothing was written or sent anywhere. |
| A posting you wanted lands in `error/` | Read the `.log` beside it. Move it back into `incoming/` to retry. |
| A folder you dropped lands in `error/` | It needs `job_description.txt` and a valid `analysis.json`. The `log.log` inside it says which was missing. |
| You need more than the error line | Its `log.log` has every line each server logged for the job, under the server's name. Beyond that, the server's own log has it under the request id the error names. |
| `analyzed/` is not empty when it exits | Those are CHECK postings waiting for your answer (`approval_status.txt` says `PENDING`): run `watch` without `--yes`. |
| The client died but the job was running | Start it again: the server replays the run instead of writing a new CV. `cv reset` first writes it again. |
