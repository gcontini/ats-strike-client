# ats-strike

Copy a job posting. Get back a tailored two-page CV as a PDF, filed in a
dated folder with the posting, the analysis, the LaTeX source and a log of
what it cost.

`cv` is a single executable. It keeps your CV data on your machine and
sends it, per request, to an [ats-strike server](https://github.com/gcontini/ats-strike/blob/main/doc/server.md) that holds
the model API keys and the LaTeX toolchain — or to several of its pipelines,
each writing its own CV of the same posting. You need no Python, no API key of your own and no
LaTeX install (for the client).

---

## Set it up

1. **Download** the binary for your platform and put it in your data folder —
   `~/cv/`, `C:\cv\`. On Linux: `chmod +x cv`.

2. **Make a server folder** next to it — `v11/`, say — and put your files in
   it. Everything in it is sent to that server, and nothing from anywhere
   else:

   | File | What it is |
   |---|---|
   | `candidate_profile.json` | Everything you have ever done. The models tailor the CV from this — the more complete, the better. **Required.** |
   | `candidate_data.json` | Name, email, phone, LinkedIn, languages, location, education. Merged into the CV and printed as-is; its `name` names your PDFs. **Required.** |
   | `candidate_preferences.md` | What you want from a job, in prose. Scored against each posting. **Required** for analysis. |
   | `resume.tex.jinja` | Your own LaTeX template. Optional — the server's is used otherwise. |
   | `sys_prompt_jd_evaluation.txt`, `sys_prompt_profile_scoring.txt`, `sys_prompt_format_selection.txt`, `sys_prompt_cv_body.txt`, `sys_prompt_cv_duties.txt`, `sys_prompt_validation_body.txt`, `sys_prompt_validation_duties.txt`, `sys_prompt_highlight.txt`, `sys_prompt_letter.txt`, `sys_prompt_analysis.txt` | Your own prompts. Optional, same. |
   | `cv_body_schema.json`, `cv_duties_schema.json` | Your own JSON schemas for the CV body and for an experience, which the writer is shown. Optional, same. |

   Every `.png`, `.jpg` and `.jpeg` at the top of the folder is an image under
   its own file name — the name your template includes it under, so
   `\includegraphics{photo.jpg}` is satisfied by a `photo.jpg` there.
   `candidate_signature.png` is just one such image: the stock template
   includes it, and a blank one is used if you have none. The server keeps its
   own `cache/` in the folder: leave it alone. (These are the v1 pipeline's
   files; `v2` reads its own prompt set.)

   Start from the fictional set in [`examples/candidate/`](../examples/candidate)
   — copy them into your server folder and edit.

3. **Say where the server is**, in `cv.toml` next to the binary — one
   `[servers.<name>]` section per server:

   ```toml
   cover_letter = "no"             # no | yes
   # verbose    = true             # same as -v on every run

   [servers.v11]
   folder  = "v11"                 # the folder above, relative to cv.toml
   url     = "https://ats-strike.example.run.app/v3"
   pipeline = "v1"                 # which of the server's pipelines writes the CV
   token   = "the-bearer-token"    # only if the server requires one

   # Optional, sent to the server as is: what it means is the server's.
   # [servers.v11.settings]
   # pages = 2
   # [servers.v11.settings.extra_body.cv]  # a model role's settings instead
   # temperature = 0.4                     # of all the server's (v1)
   ```

4. **Check it works:**

   ```bash
   cv version                      # each server's version, and whether it talks protocol 3
   cv submit-raw ../examples/posting.txt
   ```

A second pipeline — or another server — is a second section, `[servers.v2]`,
with its own `pipeline`, `url` and `folder` (and `default_server = "v11"` says
which analyses postings); `--server_ver v11 --server_ver v2` then writes one CV
with each. The section name is the
`--server_ver` name and the suffix of that server's PDFs. The full rules are in
[`doc/client.md`](../doc/client.md#configuration).

---

## How it works

`watch`, `clipboard` and `submit` work in `--out` (the current folder by
default), which holds one folder per state. The folder a posting is in is its
state:

```
incoming/  →  analyzed/  →  approved/  →  CV/<day>/
                  │
                  ├── CHECK: PENDING, waiting for your answer
                  └── NO, or you said no  →  discarded/<day>/

not a posting, or a call failed  →  error/<day>/
```

- **`incoming/`**: drop a posting here, as a text file. It is analysed by the
  default server and filed under `analyzed/<Company>_<Title>/`. An analysed job
  folder can be dropped in too — one from `error/`, to retry it.
- **`analyzed/`**: `should_apply` YES goes on to `approved/`, NO to
  `discarded/`. CHECK is shown to you: `y` (or paste the posting URL) = write
  the CV, `n`/`d` = discard, `s` = ask again later, `q` = quit.
- **`approved/`**: each server writes its CV, then the folder goes to `CV/`.

All three run side by side: CVs are written while the next posting is analysed
and while you read the one in front of you. `q` lets the running work finish,
then quits; Ctrl-C stops at once. Either way the next start carries on from the
folders. The full rules are in [`doc/client.md`](../doc/client.md#the-state-folders).

## The modes

### `watch` — drop files into a folder

```bash
cv watch --out ~/applications
```

The state folders, until you quit. With `--yes` nothing is asked, and CHECK
postings wait in `analyzed/` for a run without it. With `--auto-exit` it quits
once nothing is left to do.

### `clipboard` — copy a posting, get a CV

```bash
cv clipboard --out ~/applications
```

`watch`, and each posting you copy is written into `incoming/`. Text that does
not look like a posting is never written anywhere.

On Linux the clipboard needs a helper: `apt install xclip` (X11) or
`wl-clipboard` (Wayland). On Windows and macOS it works as-is.

### `submit` — one file, once

```bash
cv submit posting.txt --out ~/applications
```

Copies `posting.txt` into `incoming/` (the file you name is never moved), then
runs `watch --auto-exit` with the same flags: it exits once the posting is
filed — and whatever else was waiting in the folders.

### `submit-raw` — just the CV, right here

```bash
cv submit-raw posting.txt
cv submit-raw posting.txt -o cv.pdf -o cv.json -o cv.tex
```

The CV and nothing else: no detection, no analysis, no question before
spending, no cover letter, no spreadsheet, no folders. Files land in the
directory you are standing in. One server writes it: the default, or the one
`--server_ver` names. What the server keeps in its folder's `cache/` (the 2.0
server's store) is kept there as by every other command, so a run that ends
before the CV is continued by the next.

`-o` is repeatable and the suffix is the whole instruction — `.pdf` writes the
PDF, `.json` the document, `.tex` the LaTeX. A name you chose is overwritten
without asking. With no `-o` you get one PDF named after the posting
(`posting.txt` → `posting.pdf`), and a second run counts up to `posting_1.pdf`
rather than replacing it.

### `analysis` — just the analysis

```bash
cv analysis --in posting.txt
```

The analysis and nothing else, printed as JSON on stdout — nothing else is, so
it pipes straight into `jq`. The default server makes it, or the one
`--server_ver` names. It needs `candidate_profile.json` and
`candidate_preferences.md` in that server's folder, and costs one model call.

### `render` — compile an edited CV

```bash
cv render ~/applications/CV/26-01-15/Acme_Head_of_IT/v11/cv.json
cv render ~/applications/CV/26-01-15/Acme_Head_of_IT/v2/cv.tex --server_ver v2
```

Give it a `.json` document to render from the content, or a `.tex` to compile
a hand-edit. It goes to the default server (or the `--server_ver` one) with
that server folder's template and images. The PDF lands next to the input.

The `.json` is one flat object: what the model wrote with your own candidate
data already merged in. Edit any of it and re-render; it costs no model call.
A failed render prints the end of the TeX log, which says where.

### `reset` — drop what the server keeps

```bash
cv reset
```

Every CV is a session on the server, kept until the client has saved its
files: run the same posting again after a crash or a lost connection and the
server replays it instead of writing — and charging for — a new one. `reset`
deletes every session the default server still has — or each `--server_ver`
one's — except one still being written, so the next run writes the CV again.

### `version` — which build is this

```bash
cv version
```

Prints `version x.y.z`, then the version of every server in `cv.toml` and
whether it speaks this client's protocol (one that does not makes it exit 1). It answers even when the
configuration is wrong or a server is down: the server line then says it was
not checked. Every `-v`
run prints the first line at startup.

### Switches

| Flag | Applies to | What it does |
|---|---|---|
| `--server_ver NAME` | clipboard, watch, submit, reset | A `[servers.<name>]` section of `cv.toml`; repeatable. Each named one writes its own CV, one after the other; the default still analyses. Default: the default server alone. |
| `--server_ver NAME` | analysis, render, submit-raw | Once: the server to use instead of the default. |
| `--out DIR` | clipboard, watch, submit | The folder holding the state folders. Default: the current folder. |
| `-o FILE` | submit-raw | Where to write one output: `.pdf`, `.json` or `.tex`. Repeatable. |
| `--in FILE` | analysis | The posting to analyse. Required. |
| `--cover-letter no\|yes` | clipboard, watch, submit | Also write a cover letter. Default `no`. |
| `--generate-cv yes\|no` | clipboard, watch, submit | Write the CV. Default `yes`. With `no`, `--cover-letter yes` writes only the letter; otherwise approved postings wait in `approved/`. |
| `--yes` | clipboard, watch, submit | Never ask. Unattended runs spend tokens on their own. CHECK postings wait in `analyzed/` as `PENDING`. |
| `--auto-exit` | watch | Quit once nothing is left to do. `submit` always does. |
| `--no-xlsx` | clipboard, watch, submit | Do not record delivered CVs in the spreadsheet. |
| `--config FILE`, `--data-dir DIR` | all | Use a specific `cv.toml`, or the one in this folder instead of the current one. |
| `-v`, `--verbose` | all | Print `version x.y.z` at startup; while a CV is being written, print what the server reports about each step it finishes — what it produced, tokens, thinking tokens, elapsed — and every line it logs, one per model call. |

`-v`, `--config` and `--data-dir` work on either side of the mode name: `cv -v submit posting.txt`
and `cv submit -v posting.txt` do the same thing.

---

## What you get

```
~/applications/
├── incoming/  analyzed/  approved/      the postings on their way
├── CV/
│   └── 26-01-15/
│       └── Acme_Corp_Head_of_IT/
│           ├── cv_jordan_rivera_head_of_it.pdf       the default server's CV
│           ├── cv_jordan_rivera_head_of_it_v2.pdf    another section's, its name at the end
│           ├── analysis.json            match score, salary, skills, gaps
│           ├── job_description.txt      the posting
│           ├── cover_letter.txt         with --cover-letter
│           ├── log.log                  every step, and each server's own lines
│           ├── v11/                     cv.json (the content), cv.tex, steps/*.json,
│           │                            the images cv.tex includes
│           └── v2/                      the same, from v2
├── discarded/26-01-15/…                 postings you or the analysis said no to
├── error/26-01-15/…                     rejected or failed, with a .log beside it
└── applications.xlsx                    one row per delivered CV
```

To revise a CV: edit `v11/cv.json` and run `cv render` on it.
That costs one LaTeX compile and no model calls. Editing the `.tex` and
rendering that works too, if you would rather work in LaTeX.

The spreadsheet's own header row is the schema — rename, reorder or add
columns in your copy and the rows follow.

`log.log` holds the client's own steps, and every line each server logged for
the job, indented under them with the server's name:

```
2026-01-15T09:30:12 ✍ v11: writing the CV (this takes minutes)...
2026-01-15T09:30:12    jd_evaluation
  v11 2026-01-15T09:30:33+00:00 INFO    [cv.jd_evaluation]   ⏱ [jd_evaluation] deepseek-flash 21.2s | input=1847, thinking=7256, output=832, …
2026-01-15T09:30:33    profile_scoring
…
  v11 2026-01-15T09:35:24+00:00 INFO    [run] Σ 21 model call(s), 961.4s | input=64148, thinking=161200, output=14091
```

One `⏱` line per model call is what it cost; the `Σ` line is the whole run,
failed attempts included.

---

## Troubleshooting

| What you see | What to do |
|---|---|
| `cannot reach the ats-strike server at …` | The server is down or the URL is wrong. `curl <url>/healthz` to check. |
| `401` / `a valid bearer token is required` | The server wants a token: set `token` in its `cv.toml` section. |
| `speaks protocol 2, this client speaks protocol 3` | That server is older (or newer) than this client: update one of them. |
| `file 'candidate_profile.json' is required` | Put it in that server's folder. |
| `no default_server is set in cv.toml` | With more than one server configured, set `default_server = "v11"` (a section name) in `cv.toml`. |
| `no clipboard here: neither DISPLAY nor WAYLAND_DISPLAY…` | Install `xclip` or `wl-clipboard`, or use `watch` instead — it needs no clipboard. |
| `429` / `all job slots are busy` | The server is at capacity. Try again shortly. |
| `✗ not a job description (412 chars, nothing kept)` | What you copied is a fragment, not a posting. Nothing was written or sent anywhere. |
| A posting you wanted lands in `error/` | Read the `.log` beside it: for a CV it holds every line the server logged. Move it back into `incoming/` to retry. |
| You need more than the error line | The job's `log.log` has every line each server logged for it; beyond that, the server's own log has it under the request id the error names. |
| The client died while a CV was being written | Start it again: the posting is still in `approved/`, and the server replays the run instead of writing a new CV. `cv reset` first writes it again. |
| `analyzed/` is not empty when it exits | Those are CHECK postings waiting for your answer: run `watch` without `--yes`. |
