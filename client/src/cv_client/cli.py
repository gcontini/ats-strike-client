"""``cv`` — the command line.

Parses, builds the :class:`Config` (a flag beats ``cv.toml``) and hands over
to a mode. It contains no logic of its own beyond that.
"""

from __future__ import annotations

import argparse
import sys
import tomllib
from pathlib import Path
from typing import List, Optional, Sequence

from . import __version__
from .config import COVER_LETTER_MODES, ConfigError, load_config, server_names
from .modes import analysis as analysis_mode
from .modes import render as render_mode
from .modes import reset as reset_mode
from .modes import version as version_mode
from .modes import submit as submit_mode
from .modes import submit_raw as submit_raw_mode
from .modes import watch as watch_mode
from .ui import fail, warn

EPILOGUE = """\
files:
  cv.toml has a [servers.<name>] section per server: folder, url, token,
  [settings]. The folder holds every file that server is sent:
  candidate_profile.json, candidate_data.json, candidate_preferences.md, and
  any prompt, template or image you want used instead of the server's own.
  The section name is the name --server_ver takes and the suffix its PDFs
  get. The default_server named in cv.toml analyses each posting and writes
  the cover letter.

  --out defaults to the current folder, and the --in of watch and clipboard
  to ./incoming (created if missing). analysis --out defaults to
  <data-dir>/incoming, where watch picks its folders up.

servers:
  Without --server_ver only the default server writes CVs. With it, the named
  servers write one each, side by side, and the default still analyses.

examples:
  cv clipboard --out ~/applications
  cv watch --in ~/Downloads/jds --out ~/applications --cover-letter yes
  cv watch --server_ver v11 --server_ver v05
  cv submit posting.txt --out ~/applications --yes
  cv submit posting.txt analysis.json --out ~/applications
  cv submit-raw posting.txt -o cv.pdf -o cv.json
  cv analysis --in posting.txt --output-format folder
  cv render ~/applications/CV/26-01-15/Acme_Head_of_IT/v11/cv.json
  cv reset

a CV is a session on the server, kept until its files are saved: running the
same posting again replays it instead of paying for a new one. --new writes
it again; reset drops every session the server keeps.
"""


def global_options() -> argparse.ArgumentParser:
    """Flags that work on either side of the mode name.

    ``SUPPRESS`` so an unset flag writes nothing: the subparser's copy must
    not overwrite a value given before the mode name.
    """
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--config", type=Path, default=argparse.SUPPRESS, help="Path to cv.toml.")
    common.add_argument(
        "--data-dir",
        type=Path,
        default=argparse.SUPPRESS,
        help="The folder that holds cv.toml (default: the current folder).",
    )
    common.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        default=argparse.SUPPRESS,
        help="Print what the server reports about each step it finishes, and every line it logs.",
    )
    return common


def available(names: Sequence[str], default: Optional[str]) -> str:
    """The servers ``--server_ver`` can name, for its help text."""
    if not names:
        return " Available: none (no server in cv.toml)."
    listed = ", ".join(f"{name} (default)" if name == default else name for name in names)
    return f" Available: {listed}.".replace("%", "%%")


def add_servers_flag(sub: argparse.ArgumentParser, servers: str) -> None:
    """``--server_ver``, repeatable: the servers that write CVs."""
    sub.add_argument(
        "--server_ver",
        "--server-ver",
        dest="server_ver",
        action="append",
        default=[],
        metavar="NAME",
        help="A [servers.<name>] section of cv.toml. Repeatable. Default: the default server." + servers,
    )


def add_server_flag(sub: argparse.ArgumentParser, servers: str) -> None:
    """``--server_ver``, once: the server to use instead of the default."""
    sub.add_argument(
        "--server_ver",
        "--server-ver",
        dest="server_ver",
        metavar="NAME",
        help="A [servers.<name>] section of cv.toml, used instead of the default." + servers,
    )


def build_parser(names: Sequence[str] = (), default: Optional[str] = None) -> argparse.ArgumentParser:
    """The parser; ``names`` and ``default`` are the servers ``--server_ver``
    lists in its help."""
    servers = available(names, default)
    common = global_options()
    parser = argparse.ArgumentParser(
        prog="cv",
        description="Turn job descriptions into tailored CVs, against ats-strike servers.",
        epilog=EPILOGUE,
        formatter_class=argparse.RawDescriptionHelpFormatter,
        parents=[common],
    )

    modes = parser.add_subparsers(dest="mode", required=True, metavar="MODE")

    def add_new_flag(sub: argparse.ArgumentParser) -> None:
        sub.add_argument(
            "--new",
            action="store_true",
            help="Write the CV again even if the server still has a run "
            "for the same posting (by default it is replayed).",
        )

    def add_job_flags(
        sub: argparse.ArgumentParser, *, yes_help: str = "Submit every valid posting without asking."
    ) -> None:
        sub.add_argument(
            "--out", type=Path, help="Output folder (working/, error/, discarded/, CV/). Default: the current folder."
        )
        sub.add_argument("--cover-letter", choices=COVER_LETTER_MODES, help="Also write a cover letter (default: no).")
        sub.add_argument(
            "--generate-cv",
            "--generate_cv",
            dest="generate_cv",
            choices=("yes", "no"),
            help="Write the CV (default: yes). no: approved postings wait in working/, unless --cover-letter yes.",
        )
        sub.add_argument("--yes", action="store_true", help=yes_help)
        sub.add_argument("--no-xlsx", action="store_true", help="Do not record delivered CVs in applications.xlsx.")
        add_new_flag(sub)
        add_servers_flag(sub, servers)

    for name, help_text in (
        ("clipboard", "Watch the clipboard and a folder for postings."),
        ("watch", "Watch a folder for postings."),
    ):
        watcher = modes.add_parser(name, help=help_text, parents=[common])
        watcher.add_argument(
            "--in",
            dest="inbox",
            type=Path,
            help="Folder to watch for job description files. Default: ./incoming (created if missing).",
        )
        add_job_flags(
            watcher,
            yes_help="Never ask: YES postings get a CV, NO postings are "
            "discarded, CHECK postings wait in working/ for a run "
            "without --yes.",
        )
        if name == "watch":
            watcher.add_argument(
                "--auto-exit",
                action="store_true",
                help="Exit once nothing is left to do: the input folder is empty, every CV is "
                "written, and every CHECK posting was asked about once (s leaves it in working/; "
                "with --yes they all wait there).",
            )

    submit = modes.add_parser("submit", help="Process one job description file.", parents=[common])
    submit.add_argument("jd_file", type=Path, help="The job description to process.")
    submit.add_argument(
        "analysis",
        nargs="?",
        type=Path,
        help="Its analysis.json, if you have one: skip detection and analysis and go straight to the CV.",
    )
    add_job_flags(submit)

    raw = modes.add_parser(
        "submit-raw",
        help="Write one CV into the current folder. Nothing else.",
        parents=[common],
    )
    raw.add_argument("jd_file", type=Path, help="The job description to process.")
    raw.add_argument(
        "-o",
        "--output",
        type=Path,
        action="append",
        default=[],
        metavar="FILE",
        help="Write one output here: .pdf, .json or .tex. Repeatable. "
        "Without it, a PDF named after the job description.",
    )
    add_new_flag(raw)
    add_server_flag(raw, servers)

    analysis = modes.add_parser("analysis", help="Analyse one job description. Nothing else.", parents=[common])
    analysis.add_argument("--in", dest="jd_file", type=Path, required=True, help="The job description to analyse.")
    analysis.add_argument(
        "--output-format",
        choices=analysis_mode.OUTPUT_FORMATS,
        default="json",
        help="json: print the analysis on stdout. folder: write "
        "<Company>_<Title>/ with job_description.txt and analysis.json into "
        "--out, replacing one of the same name. Default: json.",
    )
    analysis.add_argument(
        "--out",
        type=Path,
        help="Where --output-format folder writes. Default: <data-dir>/incoming (created if missing).",
    )
    add_server_flag(analysis, servers)

    render = modes.add_parser("render", help="Compile a cv.json or cv.tex into a PDF.", parents=[common])
    render.add_argument("source", type=Path, help="The .json document or .tex source.")
    render.add_argument("--output", type=Path, help="Where to write the PDF (default: beside the input).")
    add_server_flag(render, servers)

    reset = modes.add_parser("reset", help="Delete every CV session the server still keeps.", parents=[common])
    add_servers_flag(reset, servers)

    modes.add_parser("version", help="Print the version, and every server's.", parents=[common])
    return parser


#: The modes that analyse postings: the default server is needed whatever
#: --server_ver names.
ANALYSING_MODES = ("clipboard", "watch", "submit")


def main(argv: Optional[List[str]] = None) -> int:
    # --config and --data-dir first, so --server_ver's help can list the servers.
    early, _ = global_options().parse_known_args(argv)
    names, default = server_names(getattr(early, "config", None), getattr(early, "data_dir", None))
    args = build_parser(names, default).parse_args(argv)
    flag = lambda name: getattr(args, name, None)  # noqa: E731 — SUPPRESS defaults
    named = flag("server_ver")
    selected = named if isinstance(named, list) else [named] if named else []
    if args.mode == "version":
        # version checks every server cv.toml lists.
        selected = names
    try:
        config = load_config(
            config_file=flag("config"),
            data_dir=flag("data_dir"),
            selected=selected,
            default_needed=args.mode in ANALYSING_MODES,
            overrides={
                "cover_letter": getattr(args, "cover_letter", None),
                "generate_cv": getattr(args, "generate_cv", None),
                "verbose": flag("verbose"),
            },
        )
    except (ConfigError, FileNotFoundError, tomllib.TOMLDecodeError) as exc:
        # Which build you are holding is the one question a broken
        # configuration must not stop you answering.
        if args.mode == "version":
            return version_mode.run(None, str(exc))
        fail(str(exc))

    if args.mode == "version":
        return version_mode.run(config)

    if config.verbose:
        # stderr: analysis prints its JSON on stdout, and nothing else may.
        print(f"version {__version__}", file=sys.stderr)

    try:
        if args.mode == "reset":
            return reset_mode.run(config)
        if args.mode == "render":
            return render_mode.run(config, args.source, output=args.output)
        if args.mode == "submit-raw":
            return submit_raw_mode.run(config, args.jd_file, args.output, new=args.new)
        if args.mode == "analysis":
            out = args.out or (flag("data_dir") or Path.cwd()) / "incoming"
            return analysis_mode.run(config, args.jd_file, out, output_format=args.output_format)

        common = {"assume_yes": args.yes, "track": not args.no_xlsx, "new": args.new}
        out = args.out or Path.cwd()
        if args.mode in ("clipboard", "watch"):
            return watch_mode.run(
                config,
                args.inbox,
                out,
                clipboard=args.mode == "clipboard",
                auto_exit=getattr(args, "auto_exit", False),
                **common,
            )
        return submit_mode.run(config, args.jd_file, out, analysis=args.analysis, **common)
    except ConfigError as exc:
        fail(str(exc))
    except KeyboardInterrupt:
        # watch/clipboard already print their own message and return before
        # this is ever reached; this is the net for submit/submit-raw, which
        # have no loop of their own to catch it in.
        warn("stopped")
        return 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
