#!/usr/bin/env bash
# Modal Cloud Gaming — one-step installer for Linux, macOS, WSL and cloud shells.
#
#   bash <(curl -fsSL https://raw.githubusercontent.com/matthijs12310/modal-cloud-gaming/main/install.sh)
#
# Checks for git and uv, offers to install what is missing, gets the repo
# (or uses the folder it runs in), then starts `setup.py`. Extra args go to setup.py.
set -uo pipefail

REPO="matthijs12310/modal-cloud-gaming"
REPO_URL="https://github.com/$REPO.git"
DIR="${MCG_DIR:-modal-cloud-gaming}"
LOG="$(mktemp -t mcg-install.XXXXXX 2>/dev/null || echo /tmp/mcg-install.log)"

# ── look ────────────────────────────────────────────────────────────────────
if [ -t 1 ] && [ -z "${NO_COLOR:-}" ]; then
  G=$'\e[38;5;78m' R=$'\e[38;5;203m' D=$'\e[2m' B=$'\e[1m' N=$'\e[0m' ANSI=1
else
  G='' R='' D='' B='' N='' ANSI=0
fi
ok()   { printf '  %s✓%s %s\n' "$G" "$N" "$*"; }
info() { printf '  %s%s%s\n' "$D" "$*" "$N"; }
die()  { printf '\n  %s✗%s %s\n\n' "$R" "$N" "$*" >&2; exit 1; }
have() { command -v "$1" >/dev/null 2>&1; }

# Prompts read from the terminal, so `curl ... | bash` works too.
if (: </dev/tty) 2>/dev/null; then TTY=/dev/tty; else TTY=""; fi
ask() {
  [ -n "$TTY" ] || return 0  # no terminal: assume yes
  local a
  printf '  %s?%s %s %s(Y/n)%s ' "$D" "$N" "$1" "$D" "$N"
  read -r a <"$TTY" || a=""
  case "$a" in [nN]*) return 1 ;; *) return 0 ;; esac
}

# step "label" cmd...  — run quietly behind a spinner; on error show the tail + log.
step() {
  local label=$1; shift
  local t0=$SECONDS
  "$@" >>"$LOG" 2>&1 &
  local pid=$! i=0 frames=(⠋ ⠙ ⠹ ⠸ ⠼ ⠴ ⠦ ⠧ ⠇ ⠏)
  if [ "$ANSI" = 1 ]; then
    printf '\e[?25l'
    while kill -0 "$pid" 2>/dev/null; do
      printf '\r\e[2K  %s%s%s %s %s%ss%s' "$G" "${frames[i++ % 10]}" "$N" "$label" "$D" $((SECONDS - t0)) "$N"
      sleep 0.08
    done
    printf '\r\e[2K\e[?25h'
  fi
  if wait "$pid"; then
    ok "$label"
    return 0
  fi
  printf '  %s✗%s %s\n\n' "$R" "$N" "$label"
  tail -n 12 "$LOG" | sed 's/^/    /'
  printf '\n    %sFull log:%s %s\n\n' "$D" "$N" "$LOG"
  return 1
}
trap '[ "$ANSI" = 1 ] && printf "\e[?25h"' EXIT

# Install a system package with whatever package manager exists.
pkg_install() {
  local sudo=""
  if [ "$(id -u)" -ne 0 ] && have sudo; then sudo="sudo"; fi
  if   have brew;    then brew install "$1"
  elif have apt-get; then $sudo apt-get update -qq && $sudo apt-get install -y -qq "$1"
  elif have dnf;     then $sudo dnf install -y -q "$1"
  elif have pacman;  then $sudo pacman -S --noconfirm --needed "$1"
  elif have zypper;  then $sudo zypper -n -q install "$1"
  elif have apk;     then $sudo apk add -q "$1"
  else return 1
  fi
}

printf '\n  %s◆%s %sModal Cloud Gaming%s\n\n' "$G" "$N" "$B" "$N"
have curl || die "curl is needed. Install it, then run this again."

# ── 1. project files ────────────────────────────────────────────────────────
if [ -f setup.py ] && [ -f dash_app.py ]; then
  ROOT=$PWD
  ok "Using this folder"
else
  if ! have git; then
    if ask "git is missing. Install it?"; then
      if [ -n "$(command -v sudo)" ] && [ "$(id -u)" -ne 0 ]; then info "May ask for your password (sudo)."; fi
      pkg_install git >>"$LOG" 2>&1 && ok "Installed git" || info "Could not install git. Downloading without it."
    fi
  fi

  if [ -d "$DIR/.git" ] && have git; then
    step "Updating $DIR" git -C "$DIR" pull -q --ff-only || info "Update failed. Using the files you have."
  elif [ -f "$DIR/setup.py" ]; then
    ok "Using $DIR"
  elif have git; then
    if ! GIT_TERMINAL_PROMPT=0 git clone -q "$REPO_URL" "$DIR" >>"$LOG" 2>&1; then
      # Private repo or no access: sign in to GitHub, then try again.
      if have gh; then
        gh auth status >/dev/null 2>&1 || gh auth login -h github.com -p https -w <"${TTY:-/dev/stdin}"
        gh auth setup-git >>"$LOG" 2>&1
        step "Downloading" git clone -q "$REPO_URL" "$DIR" || die "Could not download $REPO_URL"
      else
        info "Sign in to GitHub (username + personal access token)."
        git clone -q "$REPO_URL" "$DIR" <"${TTY:-/dev/stdin}" || die "Could not download $REPO_URL"
        ok "Downloaded"
      fi
    else
      ok "Downloaded"
    fi
  else
    mkdir -p "$DIR"
    step "Downloading" bash -c "curl -fsSL https://github.com/$REPO/archive/refs/heads/main.tar.gz | tar -xz --strip-components=1 -C '$DIR'" \
      || die "Download failed. Install git and run this again."
  fi
  ROOT=$DIR
fi

# ── 2. uv (brings Python + Modal) ───────────────────────────────────────────
for p in "$HOME/.local/bin" "$HOME/.cargo/bin"; do
  [ -x "$p/uv" ] && case ":$PATH:" in *":$p:"*) ;; *) PATH="$p:$PATH" ;; esac
done
if ! have uv; then
  ask "uv is missing (it runs Python + Modal for you). Install it?" \
    || die "uv is needed. See https://docs.astral.sh/uv/"
  step "Installing uv" bash -c "curl -LsSf https://astral.sh/uv/install.sh | sh" || die "Could not install uv."
  PATH="$HOME/.local/bin:$PATH"
  have uv || die "uv installed, but not found. Open a new terminal and run this again."
fi
export PATH

cd "$ROOT" || die "Cannot open $ROOT"
step "Preparing Python + Modal" uv sync -q || die "uv sync failed."

# ── 3. setup ────────────────────────────────────────────────────────────────
export MCG_BOOTSTRAPPED=1
if [ -n "$TTY" ]; then
  uv run -q setup.py ${@+"$@"} <"$TTY"
else
  uv run -q setup.py ${@+"$@"}
fi
rc=$?
[ $rc -eq 0 ] && rm -f "$LOG"
exit $rc
