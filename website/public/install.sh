#!/usr/bin/env bash
# ─────────────────────────────────────────────────────────────────────────────
# PatchPilot — Bootstrap Installer
#
# curl -fsSL https://getpatchpilot.app/install.sh | bash
#   → auto-picks download method; prompts via /dev/tty if a re-install is needed
#
# bash <(curl -fsSL https://getpatchpilot.app/install.sh)
#   → interactive mode (prompts for clone vs tarball)
#
# Or download and run directly:
#   curl -fsSL https://getpatchpilot.app/install.sh -o install-patchpilot.sh
#   chmod +x install-patchpilot.sh
#   ./install-patchpilot.sh
# ─────────────────────────────────────────────────────────────────────────────
set -e

REPO_URL="https://github.com/linit01/patchpilot.git"
RELEASE_API="https://api.github.com/repos/linit01/patchpilot/releases/latest"
INSTALL_DIR="${PATCHPILOT_DIR:-./patchpilot}"

# ── Colors (only when connected to a terminal) ───────────────────────────────
if [ -t 1 ]; then
    RED='\033[0;31m'; GREEN='\033[0;32m'; YELLOW='\033[1;33m'
    BLUE='\033[0;34m'; PURPLE='\033[0;35m'; CYAN='\033[0;36m'; NC='\033[0m'
else
    RED=''; GREEN=''; YELLOW=''; BLUE=''; PURPLE=''; CYAN=''; NC=''
fi

ok()   { printf "${GREEN}✓${NC} %s\n" "$*"; }
err()  { printf "${RED}✗${NC} %s\n" "$*" >&2; }
warn() { printf "${YELLOW}!${NC} %s\n" "$*"; }
info() { printf "${BLUE}ℹ${NC} %s\n" "$*"; }

# ── Detect if stdin is a terminal (interactive) ──────────────────────────────
INTERACTIVE=false
if [ -t 0 ]; then
    INTERACTIVE=true
fi

# ── Banner ────────────────────────────────────────────────────────────────────
printf "${PURPLE}"
cat << "EOF"
    ____        __       __    ____  _ __      __
   / __ \____ _/ /______/ /_  / __ \(_) /___  / /_
  / /_/ / __ `/ __/ ___/ __ \/ /_/ / / / __ \/ __/
 / ____/ /_/ / /_/ /__/ / / / ____/ / / /_/ / /_
/_/    \__,_/\__/\___/_/ /_/_/   /_/_/\____/\__/
EOF
printf "${NC}\n"
printf "${BLUE}Bootstrap Installer — https://getpatchpilot.app${NC}\n\n"

# ── Sanity checks ─────────────────────────────────────────────────────────────
if [ "$(id -u)" -eq 0 ]; then
    err "Please don't run this as root."
    exit 1
fi

command -v curl >/dev/null 2>&1 || { err "curl is required but not installed."; exit 1; }

# ── Existing-directory handling ──────────────────────────────────────────────
# Three cases:
#   1) stdin is a tty           → prompt on stdin (works for direct ./install.sh)
#   2) stdin piped, /dev/tty ok → prompt on /dev/tty (the common `curl | bash`)
#   3) truly headless (CI/SSH)  → safe-fail with guidance
if [ -d "${INSTALL_DIR}" ]; then
    if [ "${INTERACTIVE}" = "true" ]; then
        warn "Directory '${INSTALL_DIR}' already exists."
        printf "${CYAN}Overwrite? [y/N]: ${NC}"
        read -r confirm
        case "${confirm}" in [Yy]*) rm -rf "${INSTALL_DIR}" ;; *) info "Aborted."; exit 0 ;; esac
    elif [ -e /dev/tty ]; then
        warn "Directory '${INSTALL_DIR}' already exists."
        printf "${CYAN}Overwrite? [y/N]: ${NC}" > /dev/tty
        read -r confirm < /dev/tty
        case "${confirm}" in [Yy]*) rm -rf "${INSTALL_DIR}" ;; *) info "Aborted."; exit 0 ;; esac
    else
        err "Directory '${INSTALL_DIR}' already exists. Remove it or set PATCHPILOT_DIR to a different path."
        exit 1
    fi
fi

# ── Detect available tools ────────────────────────────────────────────────────
HAS_GIT=false
HAS_TAR=false
command -v git >/dev/null 2>&1 && HAS_GIT=true
command -v tar >/dev/null 2>&1 && HAS_TAR=true

# ── Choose download method ────────────────────────────────────────────────────
METHOD=""

if [ "${INTERACTIVE}" = "true" ] && [ "${HAS_GIT}" = "true" ] && [ "${HAS_TAR}" = "true" ]; then
    # Interactive — let user choose
    printf "${CYAN}How would you like to download PatchPilot?${NC}\n\n"
    printf "  1) ${GREEN}git clone${NC}        — latest code, easy to update with git pull\n"
    printf "  2) ${BLUE}Release tarball${NC}   — stable release archive, no git required\n\n"
    local_choice=""
    while [ "${local_choice}" != "1" ] && [ "${local_choice}" != "2" ]; do
        printf "${CYAN}Choose [1/2]: ${NC}"
        read -r local_choice
    done
    case "${local_choice}" in
        1) METHOD="clone" ;;
        2) METHOD="tarball" ;;
    esac
elif [ "${HAS_GIT}" = "true" ]; then
    METHOD="clone"
    info "Using git clone"
elif [ "${HAS_TAR}" = "true" ]; then
    METHOD="tarball"
    info "Using release tarball"
else
    err "Neither git nor tar found. Install one and retry."
    exit 1
fi

# ── Download ──────────────────────────────────────────────────────────────────
printf "\n"

if [ "${METHOD}" = "clone" ]; then
    info "Cloning PatchPilot..."
    git clone --depth 1 "${REPO_URL}" "${INSTALL_DIR}"
    ok "Cloned to ${INSTALL_DIR}"
else
    info "Fetching latest release..."

    # Get the tarball URL from GitHub API
    TARBALL_URL=$(curl -fsSL "${RELEASE_API}" 2>/dev/null \
        | grep '"tarball_url"' \
        | head -1 \
        | cut -d '"' -f 4)

    if [ -z "${TARBALL_URL}" ]; then
        # Fallback: use the default branch tarball
        warn "Could not find a release — downloading main branch"
        TARBALL_URL="https://github.com/linit01/patchpilot/archive/refs/heads/main.tar.gz"
    fi

    TMPFILE="$(mktemp /tmp/patchpilot-XXXXXX.tar.gz)"
    trap 'rm -f "${TMPFILE}"' EXIT

    info "Downloading..."
    curl -fsSL -o "${TMPFILE}" "${TARBALL_URL}"

    info "Extracting..."
    mkdir -p "${INSTALL_DIR}"
    tar xzf "${TMPFILE}" --strip-components=1 -C "${INSTALL_DIR}"
    rm -f "${TMPFILE}"
    trap - EXIT

    ok "Extracted to ${INSTALL_DIR}"
fi

# ── Launch installer ──────────────────────────────────────────────────────────
# Dependency installation (Docker Engine, etc.) is handled by install.sh itself.
printf "\n"
info "Launching PatchPilot installer..."
printf "\n"

cd "${INSTALL_DIR}"
chmod +x install.sh
# Forward any flags (e.g. `| bash -s -- --k3s`); default to the web wizard.
if [ "$#" -gt 0 ]; then
    exec ./install.sh "$@"
fi
exec ./install.sh --web
