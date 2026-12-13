#!/usr/bin/env bash
# Send a deployment request over SSH, retrying only when the connection was never established.
# Usage: ssh-request.sh REQUEST_FILE RESULT_FILE -- SSH_ARGS...
# A failure after the connection exists (the host may already be acting on the request) is never retried.
# Environment: SSH_RETRY_DELAYS (default "20 40"), seconds between attempts.
set -euo pipefail

request=$1
result=$2
shift 2
[ "${1:-}" = "--" ] && shift

read -r -a delays <<< "${SSH_RETRY_DELAYS:-20 40}"
err=$(mktemp)
trap 'rm -f "$err"' EXIT

attempt=1
while :; do
  status=0
  ssh "$@" < "$request" > "$result" 2> "$err" || status=$?
  cat "$err" >&2
  [ "$status" -eq 0 ] && exit 0
  # Exit 255 plus "connect to host" means TCP never connected, so the host received nothing.
  if [ "$status" -ne 255 ] || [ -s "$result" ] || ! grep -qE '^ssh: connect to host .*(Connection timed out|Connection refused|No route to host|Network is unreachable|Operation timed out)' "$err"; then
    exit "$status"
  fi
  if [ "$attempt" -gt "${#delays[@]}" ]; then
    echo "::error title=Deployment host unreachable::could not connect after $attempt attempts"
    exit "$status"
  fi
  echo "::notice title=Deployment host unreachable::attempt $attempt could not connect, retrying in ${delays[$((attempt - 1))]}s"
  sleep "${delays[$((attempt - 1))]}"
  attempt=$((attempt + 1))
done
