#!/usr/bin/env bash
# Refresh the Trivy databases with retry and report whether vulnerability scanning can run.
# Needs TRIVY_CACHE_DIR, GITHUB_OUTPUT and GITHUB_ENV. Set WITH_JAVA_DB=true for image scans.
# Each download goes to an empty scratch directory and replaces the cached copy only when it succeeds,
# so an unreachable mirror or an interrupted download never damages a database restored from cache.
# Writes ready=true when a vulnerability DB exists (fresh or cached), otherwise ready=false.
set -euo pipefail

cache="${TRIVY_CACHE_DIR:?TRIVY_CACHE_DIR is required}"
delays="${TRIVY_DB_RETRY_DELAYS:-15,30}"
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
mkdir -p "$cache"

# fetch LABEL TRIVY_FLAG CACHE_SUBDIR
fetch() {
  local tmp status=0
  tmp="$(mktemp -d)"
  python3 "$here/transient.py" --label "$1" --delays "$delays" --attempt-timeout 120 --on-unreachable code -- \
    trivy image "$2" --no-progress --cache-dir "$tmp" || status=$?
  if [ "$status" -eq 0 ] && [ -d "$tmp/$3" ]; then
    rm -rf "${cache:?}/$3"
    mv "$tmp/$3" "$cache/$3"
  elif [ "$status" -eq 75 ]; then
    echo "::warning title=$1::unreachable, keeping the cached copy if there is one"
  elif [ "$status" -ne 0 ]; then
    rm -rf "$tmp"
    exit "$status"
  fi
  rm -rf "$tmp"
}

fetch "Trivy vulnerability DB download" --download-db-only db
if [ -s "$cache/db/trivy.db" ] && [ "${WITH_JAVA_DB:-false}" = true ]; then
  fetch "Trivy Java DB download" --download-java-db-only java-db
fi

if [ -s "$cache/db/trivy.db" ]; then
  # Scans reuse what is on disk; the downloads above are the only network step.
  {
    echo "TRIVY_SKIP_DB_UPDATE=true"
    [ ! -d "$cache/java-db" ] || echo "TRIVY_SKIP_JAVA_DB_UPDATE=true"
  } >> "$GITHUB_ENV"
  echo "ready=true" >> "$GITHUB_OUTPUT"
else
  echo "ready=false" >> "$GITHUB_OUTPUT"
  echo "::warning title=Vulnerability scan skipped::Trivy database is unreachable and no cached copy exists"
  [ -z "${GITHUB_STEP_SUMMARY:-}" ] || echo "- SKIPPED: vulnerability scan, Trivy database unreachable and not cached" >> "$GITHUB_STEP_SUMMARY"
fi
