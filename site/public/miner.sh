#!/usr/bin/env bash
# Set up a Ledgerline miner (Bittensor testnet, netuid 697), or update the one that is here.
#
#   curl -fsSL https://ledgerlinesubnet.com/miner.sh | bash
#
# What this script does, and nothing more:
#   1. checks that this is Linux or macOS;
#   2. gets uv, the Python tool, from https://astral.sh/uv when you do not have it;
#   3. clones https://github.com/duongnq2798/ledgerline into ~/ledgerline, or updates it;
#   4. installs its Python packages into that folder;
#   5. starts `ledgerline start` there, which asks the questions and does the rest.
# It never runs sudo without asking you first. This script does not show, save or send your keys.
#
# Options go after `bash -s --`, for example:
#   curl -fsSL https://ledgerlinesubnet.com/miner.sh | bash -s -- --dry-run
#   --status --dry-run --check-only --yes --register --check --new-model --sample-pages
# Settings from the environment: LEDGERLINE_DIR (default ~/ledgerline), LEDGERLINE_REPO_URL,
# LEDGERLINE_REF (default main).

set -eu

say() { printf '%s\n' "$*"; }
die() { printf '\nerror: %s\n' "$*" >&2; exit 1; }
has() { command -v "$1" >/dev/null 2>&1; }

# A real question needs a real terminal: this script itself arrives on standard input.
terminal() { (: </dev/tty) 2>/dev/null; }

confirm() {
  terminal || return 1
  printf '%s [y/N]: ' "$1" >/dev/tty
  read -r answer </dev/tty || return 1
  case "$answer" in y | Y | yes | Yes) return 0 ;; *) return 1 ;; esac
}

check_system() {
  case "$(uname -s)" in
    Linux | Darwin) ;;
    MINGW* | MSYS* | CYGWIN*)
      die "Windows alone cannot run a miner. Install WSL2 (in PowerShell: wsl --install), then run this same command in its Ubuntu window." ;;
    *) die "this needs Linux, macOS or WSL2. This system says: $(uname -s)" ;;
  esac
  case "$(uname -m)" in
    x86_64 | amd64 | arm64 | aarch64) ;;
    *) die "Bittensor has no packages for this processor ($(uname -m)). It needs a 64-bit Intel, AMD or ARM one." ;;
  esac
  if [ -f /etc/alpine-release ]; then
    die "Bittensor has no packages for Alpine Linux. Use Ubuntu, Debian, Fedora or another glibc system."
  fi
}

get_git() {
  if [ "$(uname -s)" = Darwin ]; then
    xcode-select -p >/dev/null 2>&1 && return 0 # without it, git is only a stub that opens a window
    die "git is missing. Run this, wait for it to finish, then run the same command again: xcode-select --install"
  fi
  has git && return 0
  if has apt-get; then install="apt-get install -y git"
  elif has dnf; then install="dnf install -y git"
  else die "git is missing. Install it with your system's package manager, then run the same command again."
  fi
  if [ "$(id -u)" != 0 ]; then install="sudo $install"; fi
  confirm "git is missing. Install it now with: $install ?" || die "git is missing. Install it with: $install"
  if ! $install </dev/tty; then
    # A new Debian or Ubuntu machine often has no package lists yet.
    update="${install% install *} update"
    has apt-get && confirm "That failed. Get the package lists and try once more, with: $update ?" ||
      die "git did not install. Install it yourself, then run the same command again."
    $update </dev/tty && $install </dev/tty || die "git did not install. Install it yourself, then run the same command again."
  fi
}

get_uv() {
  for uv in "$(command -v uv || true)" "$HOME/.local/bin/uv" "$HOME/.cargo/bin/uv"; do
    if [ -n "$uv" ] && [ -x "$uv" ]; then return 0; fi
  done
  say "Getting uv, the Python tool, from https://astral.sh/uv into ~/.local/bin ..."
  installer=$(mktemp)
  # Saved first and run after, so that a cut download runs nothing.
  curl -fsSL https://astral.sh/uv/install.sh -o "$installer" || { rm -f "$installer"; die "uv could not be downloaded from astral.sh."; }
  env UV_INSTALL_DIR="$HOME/.local/bin" UV_NO_MODIFY_PATH=1 sh "$installer" >/dev/null </dev/null || { rm -f "$installer"; die "uv did not install."; }
  rm -f "$installer"
  uv="$HOME/.local/bin/uv"
  [ -x "$uv" ] || die "uv did not install."
}

# Clone, or move an unchanged clone forward. Never overwrites a file of yours.
get_code() {
  if [ ! -e "$dir" ]; then
    say "Cloning $repo into $dir ..."
    git clone --quiet --filter=blob:none --branch "$ref" "$repo" "$dir" </dev/null || die "the clone failed. Nothing else was changed."
    return 0
  fi
  origin=$(git -C "$dir" config --local --get remote.origin.url 2>/dev/null || true)
  case "$origin" in
    "$repo" | https://github.com/duongnq2798/ledgerline | https://github.com/duongnq2798/ledgerline.git) ;;
    git@github.com:duongnq2798/ledgerline | git@github.com:duongnq2798/ledgerline.git) ;;
    ssh://git@github.com/duongnq2798/ledgerline | ssh://git@github.com/duongnq2798/ledgerline.git) ;;
    *) die "$dir exists and is not a clone of Ledgerline. Nothing was changed. Choose another folder: curl -fsSL https://ledgerlinesubnet.com/miner.sh | LEDGERLINE_DIR=~/ledgerline-miner bash" ;;
  esac
  if [ -n "$(git -C "$dir" status --porcelain --untracked-files=no)" ]; then
    say "$dir has changes of yours: the code is kept as it is, and not updated."
  elif [ "$(git -C "$dir" symbolic-ref --quiet --short HEAD || true)" != "$ref" ]; then
    say "$dir is not on the branch $ref: the code is kept as it is, and not updated."
  elif ! git -C "$dir" fetch --quiet origin "$ref" </dev/null; then
    say "GitHub could not be reached: going on with the code that is here."
  else
    before=$(git -C "$dir" rev-parse --verify --quiet HEAD || true) # none after a clone that was cut off
    if ! git -C "$dir" merge --quiet --ff-only FETCH_HEAD >/dev/null 2>&1; then
      say "$dir has commits of yours: the code is kept as it is, and not updated."
    elif [ "$before" = "$(git -C "$dir" rev-parse HEAD)" ]; then
      say "The code in $dir is up to date."
    else
      say "Updated the code in $dir."
    fi
  fi
}

installed() { [ -x "$dir/.venv/bin/ledgerline" ] && [ -f "$dir/ledgerline/start/flow.py" ]; }

start() {
  if [ -n "$key" ]; then export LEDGERLINE_VLM_API_KEY="$key"; fi
  if terminal; then exec "$dir/.venv/bin/ledgerline" start "$@" </dev/tty; fi
  exec "$dir/.venv/bin/ledgerline" start "$@" </dev/null
}

main() {
  [ -n "${HOME:-}" ] || die "HOME is not set."
  key=${LEDGERLINE_VLM_API_KEY:-}
  unset LEDGERLINE_VLM_API_KEY # only the last step gets it: not git, uv or its installer
  dir=${LEDGERLINE_DIR:-$HOME/ledgerline}
  repo=${LEDGERLINE_REPO_URL:-https://github.com/duongnq2798/ledgerline.git}
  ref=${LEDGERLINE_REF:-main}
  case "$dir" in /*) ;; *) dir="$PWD/$dir" ;; esac
  check_system

  for option in "$@"; do
    case "$option" in
      --status)
        installed || die "there is no miner of this command in $dir yet."
        start "$@" ;;
      --dry-run)
        if installed; then start "$@"; fi
        say "Dry run. Nothing is changed. On this machine the command would:"
        has git || say "  - ask before it installs git"
        has uv || [ -x "$HOME/.local/bin/uv" ] || say "  - get uv from https://astral.sh/uv into ~/.local/bin"
        say "  - clone $repo into $dir"
        say "  - install its Python packages there (uv sync; uv gets Python 3.12 if you have none)"
        say "  - ask for a model key, and test the model on one page"
        say "  - let btcli make a wallet, or use one that you have"
        say "  - score the miner on this machine"
        say "  - keep it running, and check its port from outside"
        say "  - ask for a yes, then register it on testnet netuid 697 and publish its address"
        exit 0 ;;
      --check-only | --yes | --register | --check | --new-model | --sample-pages) ;;
      *) die "unknown option $option. Nothing was changed. The options: --status --dry-run --check-only --yes --register --check --new-model --sample-pages" ;;
    esac
  done

  get_git
  get_uv
  get_code
  [ -f "$dir/ledgerline/start/flow.py" ] ||
    die "the code in $dir is from before this command, and it was not updated (see the line above). Run: git -C \"$dir\" status"
  say "Installing the Python packages (the first time takes a minute or two) ..."
  (cd "$dir" && "$uv" sync --quiet --locked --no-dev --extra chain --extra claude </dev/null) ||
    die "the packages did not install. If uv is old, update it (uv self update), then run the same command again."
  start "$@"
}

# Everything above only defines functions. A download that was cut short does nothing.
{ main "$@"; }
