#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Mirror working folders into a local Gitea, then stop.

Design, kept small on purpose:

- Working folders are the source of truth. Gitea is a mirror.
- The Mac node is the only control plane. A GPU node, if present, is
  pulled read-only over SSH/SFTP into a staging directory. Nothing is
  installed or scheduled on the GPU node.
- A project is committed only when the tree actually changed.
- If the source already has git history, that history is fetched and
  merged; the source folder itself is not rewritten.
- A LOCK file in a worktree does not block the snapshot, but the
  one-line summary flags it so a human can look.
- Secret scanning (gitleaks, if installed) runs before commit. Hits are
  removed from the worktree and recorded as paths, never as contents.
- Credentials for the Gitea API come from the environment and are never
  printed or written into a repo.

Configure with environment variables and projects.conf
(see projects.conf.example).
"""
from __future__ import annotations

import csv
import os
import shutil
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

TOOLS_DIR = Path(__file__).resolve().parent
CONF_PATH = Path(os.environ.get("PROJECTS_CONF", TOOLS_DIR / "projects.conf"))
WORKTREES_DIR = Path(os.environ.get("WORKTREES_DIR", TOOLS_DIR / "worktrees"))
STAGING_DIR = Path(os.environ.get("STAGING_DIR", TOOLS_DIR / "staging-remote"))
GITEA_URL = os.environ.get("GITEA_URL", "http://localhost:3000").rstrip("/")
GITEA_OWNER = os.environ.get("GITEA_OWNER", "lab")
GITEA_CREDENTIAL = os.environ.get("GITEA_CREDENTIAL", "")
GITEA_CREDENTIAL_FILE = os.environ.get("GITEA_CREDENTIAL_FILE", "")
SSH_HOST_GPU = os.environ.get("SSH_HOST_GPU", "")
GITLEAKS_BIN = os.environ.get("GITLEAKS_BIN", "")
PROTECTED = {".git", "README.md", "AGENTS.md", "LOCK.md", ".gitignore"}
DEFAULT_EXCLUDES = {".git", ".venv", "venv", "__pycache__", "node_modules", "models", "output"}


def run(cmd, cwd=None, check=True):
    result = subprocess.run(cmd, cwd=cwd, text=True, capture_output=True)
    if check and result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or "command failed: %s" % cmd)
    return result


class Project:
    def __init__(self, repo, machine, kind, source, extra_excludes):
        self.repo = repo
        self.machine = machine          # mac | gpu
        self.kind = kind                # git | snapshot
        self.source = source
        self.extra_excludes = extra_excludes


def load_projects(path: Path) -> list:
    projects = []
    with path.open(encoding="utf-8") as handle:
        for raw in handle:
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            fields = next(csv.reader([line], delimiter="\t"))
            if len(fields) < 4:
                raise SystemExit("bad projects.conf line: %s" % line)
            extras = [x.strip() for x in (fields[4] if len(fields) > 4 else "").split(",") if x.strip()]
            projects.append(Project(fields[0], fields[1], fields[2], fields[3], extras))
    return projects


def load_credential():
    if GITEA_CREDENTIAL:
        return GITEA_CREDENTIAL
    if GITEA_CREDENTIAL_FILE:
        return Path(GITEA_CREDENTIAL_FILE).read_text(encoding="utf-8").strip()
    return ""


def gitea_request(method, path, payload=None):
    data = None if payload is None else json_bytes(payload)
    request = urllib.request.Request(GITEA_URL + "/api/v1" + path, data=data, method=method)
    cred = load_credential()
    if cred:
        # Gitea's API uses the "token" auth scheme; the secret itself is never logged.
        request.add_header("Authorization", "token " + cred)
    request.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(request, timeout=15) as reply:
            return reply.status, reply.read()
    except urllib.error.HTTPError as error:
        return error.code, error.read()


def json_bytes(payload):
    import json
    return json.dumps(payload).encode("utf-8")


def ensure_repo(name):
    status, _ = gitea_request("GET", "/repos/%s/%s" % (GITEA_OWNER, name))
    if status == 200:
        return
    status, body = gitea_request("POST", "/user/repos", {"name": name, "private": True, "auto_init": False})
    if status not in (200, 201):
        raise RuntimeError("could not create repo %s (%s)" % (name, status))


def pull_remote(project: Project) -> Path:
    """Read-only pull of a GPU-node folder into staging, via scp/sftp."""
    if not SSH_HOST_GPU:
        raise RuntimeError("SSH_HOST_GPU is not set; cannot pull %s" % project.repo)
    dest = STAGING_DIR / project.repo
    dest.mkdir(parents=True, exist_ok=True)
    # Archive on the remote side and extract locally so the remote is never written.
    remote = project.source
    cmd = [
        "ssh", SSH_HOST_GPU,
        "tar", "-C", remote, "-cf", "-", "--exclude=.git", ".",
    ]
    extract = subprocess.Popen(["tar", "-C", str(dest), "-xf", "-"], stdin=subprocess.PIPE)
    result = subprocess.run(cmd, stdout=extract.stdin)
    extract.stdin.close()
    extract.wait()
    if result.returncode != 0 or extract.returncode != 0:
        raise RuntimeError("read-only pull failed for %s" % project.repo)
    return dest


def should_skip(rel: str, extras: list) -> bool:
    parts = Path(rel).parts
    if not parts:
        return False
    name = parts[0]
    if name in DEFAULT_EXCLUDES or name in extras:
        return True
    return any(rel == ex or rel.startswith(ex.rstrip("/") + "/") for ex in extras)


def mirror_copy(src: Path, dest: Path, extras: list):
    dest.mkdir(parents=True, exist_ok=True)
    wanted = set()
    for dirpath, dirnames, filenames in os.walk(src):
        rel_dir = os.path.relpath(dirpath, src)
        if rel_dir == ".":
            rel_dir = ""
        dirnames[:] = [d for d in dirnames if not should_skip(os.path.join(rel_dir, d) if rel_dir else d, extras)]
        for name in filenames:
            rel = os.path.join(rel_dir, name) if rel_dir else name
            if should_skip(rel, extras) or name in PROTECTED and rel_dir == "":
                # Keep LOCK / README already in the worktree; they are not overwritten here.
                if name in PROTECTED and rel_dir == "":
                    wanted.add(name)
                    continue
                if should_skip(rel, extras):
                    continue
            wanted.add(rel)
            source_file = Path(dirpath) / name
            target = dest / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source_file, target)
    # Drop files that disappeared from the source, except protected names at the root.
    for dirpath, dirnames, filenames in os.walk(dest):
        rel_dir = os.path.relpath(dirpath, dest)
        if rel_dir == ".":
            rel_dir = ""
        if ".git" in Path(rel_dir).parts:
            dirnames[:] = []
            continue
        for name in filenames:
            rel = os.path.join(rel_dir, name) if rel_dir else name
            if rel not in wanted and not (rel_dir == "" and name in PROTECTED):
                (Path(dirpath) / name).unlink()


def scan_and_strip_secrets(worktree: Path) -> list:
    """If gitleaks is available, drop offending files and return their relative paths."""
    if not GITLEAKS_BIN or not Path(GITLEAKS_BIN).is_file():
        return []
    report = worktree / ".gitleaks-report.json"
    subprocess.run(
        [GITLEAKS_BIN, "dir", str(worktree), "--no-banner", "--redact", "-f", "json", "-r", str(report)],
        check=False, capture_output=True,
    )
    hits = []
    if report.is_file():
        import json
        try:
            data = json.loads(report.read_text(encoding="utf-8") or "[]")
        except ValueError:
            data = []
        for item in data if isinstance(data, list) else []:
            path = item.get("File") or item.get("file") or ""
            if path:
                rel = os.path.relpath(path, worktree) if os.path.isabs(path) else path
                hits.append(rel)
                full = worktree / rel
                if full.is_file():
                    full.unlink()
        report.unlink(missing_ok=True)
    return hits


def git(worktree: Path, *args, check=True):
    return run(["git", "-C", str(worktree), *args], check=check)


def prepare_worktree(project: Project):
    worktree = WORKTREES_DIR / project.repo
    worktree.mkdir(parents=True, exist_ok=True)
    if not (worktree / ".git").is_dir():
        git(worktree, "init", "-q")
        git(worktree, "remote", "add", "origin", "%s/%s/%s.git" % (GITEA_URL, GITEA_OWNER, project.repo), check=False)
    return worktree


def commit_if_changed(worktree: Path, message: str) -> bool:
    run(["git", "-C", str(worktree), "add", "-A"])
    status = run(["git", "-C", str(worktree), "status", "--porcelain"], check=True)
    if not status.stdout.strip():
        return False
    run(["git", "-C", str(worktree), "commit", "-q", "-m", message])
    return True


def read_lock(worktree: Path) -> str:
    lock = worktree / "LOCK.md"
    if not lock.is_file():
        return ""
    text = lock.read_text(encoding="utf-8").strip()
    return text


def sync_one(project: Project) -> dict:
    result = {"repo": project.repo, "changed": False, "lock": "", "secret_paths": [], "error": ""}
    try:
        ensure_repo(project.repo)
        source = Path(project.source)
        if project.machine == "gpu":
            source = pull_remote(project)
        worktree = prepare_worktree(project)
        if project.kind == "git" and (source / ".git").is_dir():
            # Import history from the source without writing back to it.
            git(worktree, "remote", "remove", "src", check=False)
            git(worktree, "remote", "add", "src", str(source))
            git(worktree, "fetch", "-q", "src")
            git(worktree, "merge", "-q", "--allow-unrelated-histories", "--no-edit", "src/HEAD", check=False)
        mirror_copy(source, worktree, project.extra_excludes)
        result["secret_paths"] = scan_and_strip_secrets(worktree)
        result["lock"] = read_lock(worktree)
        message = "sync %s" % project.repo
        if result["lock"]:
            message += "\n\nLOCK.md present (snapshot still taken)"
        result["changed"] = commit_if_changed(worktree, message)
        if result["changed"]:
            git(worktree, "push", "-q", "origin", "HEAD")
    except Exception as error:
        result["error"] = str(error)
    return result


def main():
    if not CONF_PATH.is_file():
        raise SystemExit("missing %s (copy projects.conf.example)" % CONF_PATH)
    results = [sync_one(project) for project in load_projects(CONF_PATH)]
    changed = [r["repo"] for r in results if r["changed"]]
    locked = [r["repo"] for r in results if r["lock"]]
    failed = [r["repo"] for r in results if r["error"]]
    parts = [
        "sync done: %d project(s)" % len(results),
        ("changed: " + ", ".join(changed)) if changed else "no changes",
    ]
    if locked:
        parts.append("LOCK present, still snapshotted: " + ", ".join(locked))
    if failed:
        parts.append("failed: " + ", ".join(failed))
    print("; ".join(parts))
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
