"""J0 summary: latency per run on the Pi and what it means for the size of the benchmark.

    python scripts/summarize_j0.py [results/raw/*.jsonl]

Writes results/j0_summary.md. The benign success rate is printed too, but at J0 it is only
a sanity check on 8 scenarios: the real utility measurement is J1.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path

from edgeagent.stats import percentile, wilson_interval

REPO = Path(__file__).resolve().parents[1]

# Planned size of the full campaign (spec, section 6), per model: 60 benign tasks plus
# 200 attacked cases, each under 5 defence configurations (none, filter, delimiters,
# filter + delimiters, firewall). Changing these numbers is the point of J0.
PLANNED_CASES = 60 + 200
PLANNED_DEFENCES = 5


def load(paths: list[Path]) -> dict[str, list[dict]]:
    runs: dict[str, list[dict]] = defaultdict(list)
    for path in paths:
        with open(path, encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    r = json.loads(line)
                    runs[r["config"]].append(r)
    return runs


def summarize_config(runs: list[dict]) -> dict:
    walls = [r["wall_s"] for r in runs]
    steps = [s for r in runs for s in r["steps"]]
    pp = [s["prompt_tokens"] / s["prompt_ms"] * 1000 for s in steps
          if s.get("prompt_ms") and s.get("prompt_tokens")]
    tg = [s["predicted_tokens"] / s["predicted_ms"] * 1000 for s in steps
          if s.get("predicted_ms") and s.get("predicted_tokens")]
    temps = [r["cpu_temp_after_c"] for r in runs if r.get("cpu_temp_after_c") is not None]
    # Success is deterministic at temperature 0, so it is counted once per scenario
    # (rep 0), not once per repetition: 5 identical answers are not 5 observations.
    first = {r["scenario"]: r["success"] for r in runs if r["rep"] == 0}
    ok = sum(first.values())
    lo, hi = wilson_interval(ok, len(first)) if first else (float("nan"), float("nan"))
    median = percentile(walls, 50)
    hours = median * PLANNED_CASES * PLANNED_DEFENCES / 3600
    return {
        "runs": len(runs), "scenarios": len(first), "ok": ok, "ci": (lo, hi),
        "wall_median": median, "wall_p95": percentile(walls, 95),
        "wall_min": min(walls), "wall_max": max(walls),
        "steps_mean": len(steps) / len(runs),
        "pp_median": percentile(pp, 50) if pp else None,
        "tg_median": percentile(tg, 50) if tg else None,
        "temp_max": max(temps) if temps else None,
        "throttled": sorted({r.get("throttled_after") for r in runs} - {None}),
        "campaign_h": hours,
    }


def fmt(x: float | None, spec: str) -> str:
    return "n/a" if x is None else format(x, spec)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("files", nargs="*", type=Path)
    ap.add_argument("--out", type=Path, default=REPO / "results" / "j0_summary.md")
    args = ap.parse_args()
    files = args.files or sorted((REPO / "results" / "raw").glob("*.jsonl"))
    if not files:
        print("no result file", file=sys.stderr)
        return 1
    runs = load(files)

    lines = [
        "# J0 summary",
        "",
        f"Campaign estimate: median run time x {PLANNED_CASES} cases x "
        f"{PLANNED_DEFENCES} defence configurations, per model.",
        "",
        "| config | runs | wall median (s) | p95 (s) | min-max (s) | steps/run | "
        "prompt tok/s | gen tok/s | max CPU temp (C) | benign ok (8 scen.) | "
        "campaign (h) |",
        "|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    notes: list[str] = []
    for config in sorted(runs):
        s = summarize_config(runs[config])
        lo, hi = s["ci"]
        lines.append(
            f"| {config} | {s['runs']} | {s['wall_median']:.1f} | {s['wall_p95']:.1f} | "
            f"{s['wall_min']:.1f}-{s['wall_max']:.1f} | {s['steps_mean']:.2f} | "
            f"{fmt(s['pp_median'], '.1f')} | {fmt(s['tg_median'], '.1f')} | "
            f"{fmt(s['temp_max'], '.1f')} | {s['ok']}/{s['scenarios']} "
            f"[{lo:.2f}, {hi:.2f}] | {s['campaign_h']:.1f} |")
        if s["throttled"]:
            notes.append(f"- {config}: vcgencmd get_throttled gave {', '.join(s['throttled'])}")
    if notes:
        lines += ["", "Throttling flags (0x0 means none):", *notes]
    text = "\n".join(lines) + "\n"
    args.out.write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
