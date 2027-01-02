#!/usr/bin/env bash
# Prove that a running container is not root without running anything inside it, for images without a shell.
# Usage: check-nonroot.sh CONTAINER
# Needs a Docker daemon without user namespaces, like a GitHub-hosted runner: the process UID is read on the host.
# PROC_ROOT (default /proc) is only changed by the tests.
set -euo pipefail

user=$(docker inspect --format '{{.Config.User}}' "$1")
if ! [[ "$user" =~ ^[1-9][0-9]*(:[0-9]+)?$ ]]; then
  echo "::error::image user must be a numeric non-root UID, found '${user}'"
  exit 1
fi
pid=$(docker inspect --format '{{.State.Pid}}' "$1")
[[ "$pid" =~ ^[1-9][0-9]*$ ]]
# Real, effective, saved and filesystem UID must all be the configured one.
uids=$(awk '$1 == "Uid:" { print $2, $3, $4, $5 }' "${PROC_ROOT:-/proc}/$pid/status")
uid=${user%%:*}
if [[ "$uids" != "$uid $uid $uid $uid" ]]; then
  echo "::error::container process runs with UIDs '${uids}', expected ${uid}"
  exit 1
fi
