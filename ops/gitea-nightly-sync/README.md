# Nightly Gitea sync

The Mac node hosts a local Gitea and, once a day (03:00 in the lab), mirrors working folders into it. Working folders stay the source of truth. Gitea is the mirror. The GPU node does not run Gitea and does not run a scheduler — the Mac node pulls it read-only.

`sync.sh` is the entry point. It checks that Gitea is up, runs `sync.py`, and prints **one summary line**. Everything else goes to a log.

## Behaviour

1. Read `projects.conf` (see the example file). Each line is a repo, a machine (`mac` or `gpu`), a kind (`git` or `snapshot`), and a source path.
2. `gpu` sources are pulled over SSH into a staging directory. The remote side is only read.
3. The tree is copied into `worktrees/<repo>`, minus obvious heavy or secret-adjacent folders (and any extra excludes you list).
4. If gitleaks is installed, it is run before commit. Hits are removed from the worktree. Only the path is recorded, never the contents.
5. Commit and push **only when something actually changed**.
6. If the source already has git history (`kind=git`), that history is fetched and merged. The source folder is not rewritten.
7. A non-empty `LOCK.md` in the worktree does not block the snapshot. The summary line flags it so a person can look later.

## Configure

Copy `projects.conf.example` to `projects.conf` and point the paths at your machines. Then:

```bash
export GITEA_URL=http://localhost:3000
export GITEA_OWNER=your-gitea-user
export GITEA_CREDENTIAL_FILE=/path/to/credential   # mode 600; never commit this
export WORKTREES_DIR=/path/to/worktrees
export SSH_HOST_GPU=gpu-node                       # only if you have a second machine
./sync.sh
```

Schedule it with cron (the lab uses 03:00):

```
0 3 * * * /path/to/ops/gitea-nightly-sync/sync.sh
```

Gitea itself is the other process that starts automatically after a reboot. The sync job assumes Gitea is already up; if the health check fails, the script exits with a one-line error and does not pretend it succeeded.
