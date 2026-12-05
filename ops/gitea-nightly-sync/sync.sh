#!/bin/bash
# Nightly (or manual) sync wrapper.
# - Confirm the local Gitea is up.
# - Sync every project in projects.conf.
# - Print one summary line. Details go to a log.
# Schedule with cron, for example:  0 3 * * * /path/to/sync.sh
set -u

TOOLS_DIR="$(cd "$(dirname "$0")" && pwd)"
: "${GITEA_URL:=http://localhost:3000}"
: "${SYNC_LOG:=$TOOLS_DIR/sync.log}"

if ! curl -s -o /dev/null --max-time 5 "$GITEA_URL/api/healthz"; then
  echo "sync failed: Gitea is not responding at $GITEA_URL"
  exit 1
fi

SUMMARY=$(/usr/bin/python3 "$TOOLS_DIR/sync.py" 2>>"$SYNC_LOG" | tee -a "$SYNC_LOG" | tail -1)
SYNC_EXIT=${PIPESTATUS[0]}
echo "$SUMMARY"
exit $SYNC_EXIT
