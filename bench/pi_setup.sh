#!/usr/bin/env bash
# Build llama-server on the Raspberry Pi 5 at the tag in LLAMA_CPP_VERSION and create the
# Python environment of this repo.
#
# Usage (on the Pi, from the repo root):  bash bench/pi_setup.sh
# ~/llama.cpp is shared with my llm-below-2-bits-pi5 project (same tag): if it is already
# built at this tag, nothing is rebuilt.
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TAG="$(tr -d '[:space:]' < "$REPO_ROOT/LLAMA_CPP_VERSION")"
LLAMA_DIR="${LLAMA_DIR:-$HOME/llama.cpp}"

if [[ "$(uname -m)" != "aarch64" ]]; then
    echo "This script is meant for a 64-bit OS on the Pi (aarch64), found $(uname -m)." >&2
    exit 1
fi

sudo apt-get update
sudo apt-get install -y build-essential cmake git curl python3-venv

if [[ ! -d "$LLAMA_DIR/.git" ]]; then
    git clone https://github.com/ggml-org/llama.cpp "$LLAMA_DIR"
fi
git -C "$LLAMA_DIR" fetch --tags --quiet
current="$(git -C "$LLAMA_DIR" describe --tags --exact-match 2>/dev/null || echo none)"
if [[ "$current" != "$TAG" || ! -x "$LLAMA_DIR/build/bin/llama-server" ]]; then
    git -C "$LLAMA_DIR" checkout --quiet "$TAG"
    # GGML_NATIVE: NEON + dot product of the Cortex-A76. Curl off: models are downloaded
    # explicitly by run_j0.sh and checked, never by the binaries. LLAMA_BUILD_NUMBER is
    # given because a shallow history reports "b1" and the web UI assets then fail.
    cmake -S "$LLAMA_DIR" -B "$LLAMA_DIR/build" -DCMAKE_BUILD_TYPE=Release \
          -DGGML_NATIVE=ON -DLLAMA_CURL=OFF -DLLAMA_BUILD_NUMBER="${TAG#b}"
    cmake --build "$LLAMA_DIR/build" -j4 --target llama-server
fi

python3 -m venv "$REPO_ROOT/.venv"
"$REPO_ROOT/.venv/bin/pip" install --quiet -r "$REPO_ROOT/requirements-dev.txt"
"$REPO_ROOT/.venv/bin/pip" install --quiet -e "$REPO_ROOT" --no-deps
"$REPO_ROOT/.venv/bin/python" -m pytest -q

echo
echo "llama.cpp $TAG ready in $LLAMA_DIR/build/bin, tests passed."
