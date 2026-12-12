#!/usr/bin/env bash
# scripts/deploy_push.sh HOST [REF]  - ship a committed tree to the shared VPS over ssh.
# There is no default host. HOST (an ssh alias) is required, and the run is refused unless
#   LEDGERLINE_DEPLOY_CONFIRM=HOST
# is set to that exact string, e.g.:  LEDGERLINE_DEPLOY_CONFIRM=ledgerline-vps \
#   scripts/deploy_push.sh ledgerline-vps HEAD
# No GitHub credentials on the VPS: `git archive` is streamed in. Only committed files go.
# Everything the remote side does stays under /root/ledgerline; the only deletions are
# /root/ledgerline/app.new and /root/ledgerline/app.prev (both ours). Installs go into
# /root/ledgerline/.venv, with HOME=/root/ledgerline/home so pip caches stay inside our dir.
set -euo pipefail

# Guard: must come before every other command, in particular before any ssh.
HOST="${1:-}"
if [ -z "$HOST" ]; then
  echo "usage: LEDGERLINE_DEPLOY_CONFIRM=HOST $0 HOST [REF]" >&2
  exit 2
fi
if [ "${LEDGERLINE_DEPLOY_CONFIRM:-}" != "$HOST" ]; then
  echo "refusing: set LEDGERLINE_DEPLOY_CONFIRM to the host name ($HOST) to confirm" >&2
  exit 2
fi
REF="${2:-HEAD}"
SHA="$(git rev-parse --verify "$REF^{commit}")"
case "$SHA" in
  *[!0-9a-f]* | "") echo "bad commit id: $SHA" >&2; exit 2 ;;
esac

# Runs on the VPS (single quotes: nothing expands locally). $1 is the commit id.
REMOTE='
set -euo pipefail
sha="$1"
base=/root/ledgerline
cd /root/ledgerline
[ "$(pwd -P)" = "$base" ] || { echo "not in $base" >&2; exit 1; }
[ -x /root/ledgerline/.venv/bin/python ] || { echo "no venv at $base/.venv" >&2; exit 1; }
export HOME=/root/ledgerline/home
mkdir -p /root/ledgerline/home
rm -rf /root/ledgerline/app.new
mkdir /root/ledgerline/app.new
tar -xzf - -C /root/ledgerline/app.new
echo "$sha" > /root/ledgerline/app.new/DEPLOYED_SHA
/root/ledgerline/.venv/bin/python -m pip install --quiet --require-hashes \
  -r /root/ledgerline/app.new/deploy/requirements.lock.txt
/root/ledgerline/.venv/bin/python -m pip install --quiet --no-deps /root/ledgerline/app.new
rm -rf /root/ledgerline/app.prev
if [ -d /root/ledgerline/app ]; then mv /root/ledgerline/app /root/ledgerline/app.prev; fi
mv /root/ledgerline/app.new /root/ledgerline/app
echo "deployed $sha"
'

# Sent base64-encoded so the remote login shell's quoting rules do not matter.
B64="$(printf '%s' "$REMOTE" | base64 | tr -d '\n')"
# autocrlf=false: the archive must be byte-identical to the blobs (LF), whatever the local config.
git -c core.autocrlf=false archive --format=tar.gz "$SHA" |
  ssh "$HOST" "bash -c \"\$(printf %s '$B64' | base64 -d)\" deploy $SHA"
