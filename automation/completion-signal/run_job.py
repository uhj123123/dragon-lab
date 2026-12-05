#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Wrap a long command so it can be left alone.

On success: writes DONE.txt.
On failure: writes FAILED.txt with the exit code and the tail of the log.

    JOB_DIR=/path/to/job  python3 run_job.py  your-command  [args...]
"""
from __future__ import annotations

import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path


def now():
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def main():
    if len(sys.argv) < 2:
        sys.stderr.write("usage: JOB_DIR=/path/to/job python3 run_job.py command [args...]\n")
        sys.exit(2)
    job_dir = Path(os.environ.get("JOB_DIR", "."))
    job_dir.mkdir(parents=True, exist_ok=True)
    done = job_dir / "DONE.txt"
    failed = job_dir / "FAILED.txt"
    log_path = job_dir / "job.log"
    for path in (done, failed):
        if path.is_file():
            path.unlink()
    (job_dir / "started.txt").write_text(now() + chr(10), encoding="utf-8")
    with log_path.open("ab") as log:
        result = subprocess.run(sys.argv[1:], stdout=log, stderr=subprocess.STDOUT)
    if result.returncode == 0:
        done.write_text("finished %s%s" % (now(), chr(10)), encoding="utf-8")
        sys.exit(0)
    tail = ""
    if log_path.is_file():
        lines = log_path.read_text(encoding="utf-8", errors="replace").splitlines()
        tail = chr(10).join(lines[-40:])
    failed.write_text("exit=%s %s%s%s%s" % (result.returncode, now(), chr(10), tail, chr(10)), encoding="utf-8")
    sys.exit(result.returncode)


if __name__ == "__main__":
    main()
