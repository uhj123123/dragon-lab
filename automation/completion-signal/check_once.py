#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""One-shot scheduled check for a completion signal.

Cheapest check first: look at DONE.txt / FAILED.txt (and their mtimes).
Compare that to a tiny state file from the last run. If nothing changed,
print nothing and exit 0. Only speak when the signal is new or has changed.

This is meant to be cron'd or triggered by an orchestrator. It does not
poll a live log, does not call a model, and does not stay resident.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path


def snapshot(job_dir: Path) -> dict:
    """The cheapest possible picture of the job: which signal, and its mtime."""
    state = {"signal": "none", "mtime": 0, "path": ""}
    for name in ("FAILED.txt", "DONE.txt"):  # FAILED wins if both somehow exist
        path = job_dir / name
        if path.is_file():
            state = {"signal": name, "mtime": int(path.stat().st_mtime), "path": str(path)}
            break
    return state


def load_previous(state_path: Path) -> dict:
    if not state_path.is_file():
        return {}
    try:
        return json.loads(state_path.read_text(encoding="utf-8"))
    except ValueError:
        return {}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--job-dir", default=os.environ.get("JOB_DIR", "."),
                        help="directory that will contain DONE.txt or FAILED.txt")
    parser.add_argument("--state-file", default="",
                        help="defaults to <job-dir>/.last-signal-state")
    args = parser.parse_args()
    job_dir = Path(args.job_dir)
    state_path = Path(args.state_file) if args.state_file else job_dir / ".last-signal-state"

    current = snapshot(job_dir)
    previous = load_previous(state_path)
    if current == previous or (
        current.get("signal") == previous.get("signal")
        and current.get("mtime") == previous.get("mtime")
        and current.get("path") == previous.get("path")
    ):
        # Nothing changed, including "still no signal". Stay silent.
        sys.exit(0)

    state_path.write_text(json.dumps(current) + chr(10), encoding="utf-8")

    if current["signal"] == "none":
        # First time we have noticed the job at all, still running.
        started = job_dir / "started.txt"
        if started.is_file() and not previous:
            print("job started; waiting for a completion signal")
        sys.exit(0)

    text = Path(current["path"]).read_text(encoding="utf-8", errors="replace")
    first = text.strip().splitlines()[0] if text.strip() else current["signal"]
    if current["signal"] == "DONE.txt":
        print("DONE: %s" % first)
        sys.exit(0)
    print("FAILED: %s" % first)
    sys.exit(1)


if __name__ == "__main__":
    main()
