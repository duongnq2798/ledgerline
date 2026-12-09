#!/usr/bin/env bash
# scripts/deploy_push.sh [REF]  - ship a committed tree to the shared VPS over ssh.
# No GitHub credentials on the VPS: `git archive` is streamed in. Only committed files go.
# Everything the remote side does stays under /root/ledgerline; the only deletions are
# /root/ledgerline/app.new and /root/ledgerline/app.prev (both ours). Installs go into
# /root/ledgerline/.venv, with HOME=/root/ledgerline/home so pip caches stay inside our dir.
set -euo pipefail
REF="${1:-HEAD}"
HOST="${LEDGERLINE_SSH:-ledgerline-vps}"
SHA="$(git rev-parse --verify "$REF^{commit}")"
case "$SHA" in
  *[!0-9a-f]* | "") echo "bad commit id: $SHA" >&2; exit 2 ;;
esac

# Runs on the VPS (kept in single quotes so nothing expands locally). $1 is the commit id.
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

git archive --format=tar.gz "$SHA" | ssh "$HOST" "bash -c $(printf '%q' "$REMOTE") deploy $SHA"
