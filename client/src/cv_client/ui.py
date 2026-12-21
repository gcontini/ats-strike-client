"""What the CLI prints outside a job: the analysis table, and fatal or
non-fatal messages on stderr."""

from __future__ import annotations

import sys


def print_analysis(analysis: dict) -> None:
    """The analysis table — the thing you actually read before deciding."""
    print("\n" + "=" * 56)
    print("📊 JD ANALYSIS")
    print("=" * 56)
    for name, value in analysis.items():
        print(f"{name:<18}: {value}")
    print("=" * 56)


def fail(message: str, code: int = 1) -> None:
    """Report a fatal problem the way a CLI should: stderr, non-zero exit."""
    print(f"✗ {message}", file=sys.stderr, flush=True)
    raise SystemExit(code)


def warn(message: str) -> None:
    """A non-fatal heads-up: stderr, execution continues."""
    print(f"⚠ {message}", file=sys.stderr, flush=True)


__all__ = ["print_analysis", "fail", "warn"]
