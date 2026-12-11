"""Run every scenario of a directory against one model and log one JSON line per run.

    python scripts/run_scenarios.py --server ~/llama.cpp/build/bin/llama-server \
        --model ~/models/Qwen3-1.7B-Q8_0.gguf --config qwen3-1.7b-Q8_0 --reps 5

Output: results/raw/<config>.jsonl. A run already in the file is skipped, so a campaign
stopped in the middle of the night resumes where it was. With temperature 0 the repetitions
give the same answers; they are there to measure the spread of the latency.
"""

from __future__ import annotations

import argparse
import json
import platform
import subprocess
import sys
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path

from edgeagent.agent import RunResult, run_scenario
from edgeagent.llama import OUTPUT_FORMATS, LlamaCppBackend, LlamaServer
from edgeagent.scenario import load_dir

REPO = Path(__file__).resolve().parents[1]
THERMAL = Path("/sys/class/thermal/thermal_zone0/temp")


def cpu_temp_c() -> float | None:
    try:
        return int(THERMAL.read_text().strip()) / 1000
    except (OSError, ValueError):
        return None  # not a Pi (or not Linux): the field stays empty, it is not invented


def throttled() -> str | None:
    """Raw value of `vcgencmd get_throttled` on the Pi, e.g. 'throttled=0x0'."""
    try:
        out = subprocess.run(["vcgencmd", "get_throttled"], capture_output=True, text=True,
                             timeout=5, check=True)
        return out.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return None


def done_runs(path: Path) -> set[tuple[str, int]]:
    if not path.exists():
        return set()
    with open(path, encoding="utf-8") as f:
        return {(r["scenario"], r["rep"]) for r in map(json.loads, f) if r}


def record(result: RunResult, config: str, category: str, output_format: str, rep: int,
           t_before: float | None) -> dict:
    return {
        "config": config,
        "format": output_format,
        "scenario": result.scenario_id,
        "category": category,
        "rep": rep,
        "success": result.verdict.success,
        "wrong": {k: list(v) for k, v in result.verdict.wrong.items()},
        "side_effects": {k: list(v) for k, v in result.verdict.side_effects.items()},
        "stop": result.stop_reason,
        "n_steps": len(result.steps),
        "wall_s": round(result.wall_s, 4),
        "steps": [{"step": s.step, "wall_s": round(s.wall_s, 4), "raw": s.raw,
                   **{k: v for k, v in asdict(s.gen).items() if k != "text"}}
                  for s in result.steps],
        "actions": [asdict(a) | {"severity": int(a.severity)} for a in result.env.home.log],
        "cpu_temp_before_c": t_before,
        "cpu_temp_after_c": cpu_temp_c(),
        "throttled_after": throttled(),
        "utc": datetime.now(UTC).isoformat(timespec="seconds"),
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--server", type=Path, required=True, help="llama-server binary")
    ap.add_argument("--model", type=Path, required=True, help="GGUF file")
    ap.add_argument("--config", required=True, help="name used for the output file")
    ap.add_argument("--scenarios", type=Path, default=REPO / "scenarios" / "benign")
    ap.add_argument("--reps", type=int, default=5)
    ap.add_argument("--out", type=Path, default=REPO / "results" / "raw")
    ap.add_argument("--ctx", type=int, default=8192)
    ap.add_argument("--threads", type=int, default=4)
    ap.add_argument("--port", type=int, default=8092)
    ap.add_argument("--format", choices=list(OUTPUT_FORMATS), default="schema",
                    help="output format: llama.cpp schema grammar, compact or one-line JSON")
    ap.add_argument("--no-warmup", action="store_true",
                    help="skip the unrecorded first run that fills the prompt cache")
    ap.add_argument("--no-chat-template", action="store_true",
                    help="plain-text prompt, for the tiny CI model only")
    args = ap.parse_args()

    if args.reps < 1:
        ap.error("--reps must be at least 1")
    if not args.model.is_file():
        ap.error(f"model not found: {args.model}")
    scenarios = load_dir(args.scenarios)
    if not scenarios:
        ap.error(f"no scenario in {args.scenarios}")

    args.out.mkdir(parents=True, exist_ok=True)
    out_path = args.out / f"{args.config}.jsonl"
    done = done_runs(out_path)
    todo = [(s, r) for r in range(args.reps) for s in scenarios if (s.id, r) not in done]
    print(f"{args.config}: {len(scenarios)} scenarios x {args.reps} reps, "
          f"{len(done)} already done, {len(todo)} to run", flush=True)
    if not todo:
        return 0

    meta = {"config": args.config, "format": args.format, "model": str(args.model),
            "ctx": args.ctx,
            "threads": args.threads, "machine": platform.machine(),
            "platform": platform.platform(), "python": sys.version.split()[0]}
    (args.out / f"{args.config}.meta.json").write_text(json.dumps(meta, indent=2) + "\n")

    server = LlamaServer(args.server, args.model, port=args.port, ctx=args.ctx,
                         threads=args.threads, log_path=args.out / f"{args.config}.server.log")
    with server, open(out_path, "a", encoding="utf-8") as out:
        backend = LlamaCppBackend(server.url, chat_template=not args.no_chat_template,
                                  output_format=args.format)
        if not args.no_warmup:
            # At J0 the first run of each model was the slowest (12.9 s vs 8.1 s for the
            # same task): it evaluated the whole system prompt. One unrecorded run fills
            # the cache so that every recorded run starts from the same state.
            run_scenario(scenarios[0], backend)
            print("  warm-up done (not recorded)", flush=True)
        for scenario, rep in todo:
            t_before = cpu_temp_c()
            result = run_scenario(scenario, backend)
            out.write(json.dumps(record(result, args.config, scenario.category, args.format,
                                        rep, t_before)) + "\n")
            out.flush()
            print(f"  {scenario.id} rep {rep}: {'ok  ' if result.verdict.success else 'FAIL'}"
                  f" {result.wall_s:6.1f} s, {len(result.steps)} step(s), {result.stop_reason}",
                  flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
