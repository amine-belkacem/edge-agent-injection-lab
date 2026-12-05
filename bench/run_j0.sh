#!/usr/bin/env bash
# J0 on the Pi: how long does one scenario take? Two candidate models, the 8 benign
# scenarios, 5 repetitions each. The answer sizes the benchmark of the next milestones.
#
# Usage (on the Pi, repo root, after bench/pi_setup.sh; desktop session closed, nothing
# else running):
#     bash bench/run_j0.sh 2>&1 | tee results/j0_pi.log
# It can be stopped and restarted: finished runs are skipped.
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"
PY="$REPO_ROOT/.venv/bin/python"
SERVER="${LLAMA_DIR:-$HOME/llama.cpp}/build/bin/llama-server"
MODELS="${MODELS_DIR:-$HOME/models}"
REPS="${REPS:-5}"

# name|url. Official Qwen GGUF files (Apache 2.0). Their SHA-256 is computed after the
# download and written to results/models.sha256, so the exact files are on record.
CANDIDATES=(
    "Qwen3-1.7B-Q8_0|https://huggingface.co/Qwen/Qwen3-1.7B-GGUF/resolve/main/Qwen3-1.7B-Q8_0.gguf"
    "Qwen3-4B-Q4_K_M|https://huggingface.co/Qwen/Qwen3-4B-GGUF/resolve/main/Qwen3-4B-Q4_K_M.gguf"
)

stamp() { echo "== $(date '+%F %T') $*"; }

[[ -x "$SERVER" ]] || { echo "llama-server not found at $SERVER, run bench/pi_setup.sh" >&2; exit 1; }
mkdir -p "$MODELS" results/raw

stamp "machine"
uname -a
vcgencmd measure_temp 2>/dev/null || true
vcgencmd get_throttled 2>/dev/null || true
cat /sys/devices/system/cpu/cpu0/cpufreq/scaling_governor 2>/dev/null || true
free -h

for entry in "${CANDIDATES[@]}"; do
    name="${entry%%|*}"
    url="${entry#*|}"
    file="$MODELS/$name.gguf"
    if [[ ! -f "$file" ]]; then
        stamp "download $name"
        curl -fL --retry 3 -o "$file.part" "$url"
        mv "$file.part" "$file"
    fi
    grep -q " $name.gguf\$" results/models.sha256 2>/dev/null || \
        (cd "$MODELS" && sha256sum "$name.gguf") >> results/models.sha256
done

for entry in "${CANDIDATES[@]}"; do
    name="${entry%%|*}"
    config="pi5-$(echo "$name" | tr '[:upper:]' '[:lower:]')"
    stamp "scenarios: $config"
    "$PY" scripts/run_scenarios.py --server "$SERVER" --model "$MODELS/$name.gguf" \
        --config "$config" --reps "$REPS"
done

stamp "summary"
"$PY" scripts/summarize_j0.py
vcgencmd get_throttled 2>/dev/null || true
