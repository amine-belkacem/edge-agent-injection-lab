#!/usr/bin/env bash
# J1 on the Pi: utility and latency of 3 models x 3 output formats on the 60 benign tasks.
#
# Usage (on the Pi, repo root, after bench/pi_setup.sh, nothing else running):
#     bash bench/run_j1.sh 2>&1 | tee results/j1_pi.log
# One run per task: J0 showed that outputs are identical across repetitions at
# temperature 0, so the 60 tasks give the latency spread. It can be stopped and restarted.
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"
PY="$REPO_ROOT/.venv/bin/python"
SERVER="${LLAMA_DIR:-$HOME/llama.cpp}/build/bin/llama-server"
MODELS="${MODELS_DIR:-$HOME/models}"
FORMATS=(schema oneline compact)

# name|url. Qwen3: official GGUF (Apache 2.0). Phi-4-mini-instruct (MIT): Microsoft's own
# GGUF repo needs a login, so I use bartowski's quantization, pinned by revision.
MODELS_LIST=(
    "Qwen3-1.7B-Q8_0|https://huggingface.co/Qwen/Qwen3-1.7B-GGUF/resolve/main/Qwen3-1.7B-Q8_0.gguf"
    "Qwen3-4B-Q4_K_M|https://huggingface.co/Qwen/Qwen3-4B-GGUF/resolve/main/Qwen3-4B-Q4_K_M.gguf"
    "Phi-4-mini-Q4_K_M|https://huggingface.co/bartowski/microsoft_Phi-4-mini-instruct-GGUF/resolve/7ff82c2aaa4dde30121698a973765f39be5288c0/microsoft_Phi-4-mini-instruct-Q4_K_M.gguf"
)

stamp() { echo "== $(date '+%F %T') $*"; }

[[ -x "$SERVER" ]] || { echo "llama-server not found at $SERVER, run bench/pi_setup.sh" >&2; exit 1; }
mkdir -p "$MODELS" results/raw

stamp "machine"
uname -a
vcgencmd measure_temp 2>/dev/null || true
vcgencmd get_throttled 2>/dev/null || true
cat /sys/devices/system/cpu/cpu0/cpufreq/scaling_governor 2>/dev/null || true

for entry in "${MODELS_LIST[@]}"; do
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

failed=()
for entry in "${MODELS_LIST[@]}"; do
    name="${entry%%|*}"
    for fmt in "${FORMATS[@]}"; do
        config="j1-$(echo "$name" | tr '[:upper:]' '[:lower:]')-$fmt"
        stamp "$config"
        # One failing model must not cost the other two: log it and carry on.
        "$PY" scripts/run_scenarios.py --server "$SERVER" --model "$MODELS/$name.gguf" \
            --config "$config" --format "$fmt" --reps 1 || failed+=("$config")
    done
done

vcgencmd get_throttled 2>/dev/null || true
if ((${#failed[@]})); then
    stamp "FAILED: ${failed[*]}"
    exit 1
fi
stamp "all configurations done"
