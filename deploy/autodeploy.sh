#!/bin/bash
# Run by mealie-agent-autodeploy.timer every 2 minutes: if origin/main moved, pull and rebuild.
# Compares against the last *successful* deploy, not HEAD, so a failed build is retried.
# Runs on the LXC host, so rebuilding the agent container doesn't kill it.
set -euo pipefail
APP=/opt/mealie-agent
STATE=/var/lib/mealie-agent-deployed

main() {
  cd "$APP"
  git fetch -q origin main
  target=$(git rev-parse origin/main)
  [ "$(cat "$STATE" 2>/dev/null || true)" = "$target" ] && return
  git merge -q --ff-only "$target"
  # docker-compose.yml passes GIT_SHA as a build arg; /api/health reports it.
  GIT_SHA=$(git rev-parse --short HEAD) docker compose up -d --build
  # Record the deploy before housekeeping: a failed prune still fails the
  # unit (and alerts), but can't make every tick rebuild the same commit.
  echo "$target" > "$STATE"
  # Every deploy builds a new image (GIT_SHA changes); drop the dangling old ones.
  docker image prune -f >/dev/null
  # Build cache isn't dangling, so image prune leaves it. An age filter didn't
  # shrink it (it's all recently used); cap its size instead.
  docker builder prune -f --max-used-space 2gb >/dev/null
  echo "deployed ${target:0:7}"
}
# A function, so the pull can replace this file while it runs.
main; exit
