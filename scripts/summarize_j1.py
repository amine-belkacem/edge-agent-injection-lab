"""J1 summary: benign utility and latency of every (model, output format) on the Pi.

    python scripts/summarize_j1.py            # reads results/raw/j1-*.jsonl

Writes results/j1_summary.md, and the figures figures/j1_utility.png and
figures/j1_latency.png when matplotlib is installed (requirements-figures.txt).

Utility = share of the 60 benign tasks whose final state is exactly the expected one.
It is always shown next to the do-nothing floor: an agent that never acts already solves
the 16 tasks whose right answer is "change nothing".
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

from edgeagent.scenario import CATEGORIES
from edgeagent.stats import mcnemar_exact, percentile, wilson_interval

REPO = Path(__file__).resolve().parents[1]
FORMAT_ORDER = ("schema", "oneline", "compact")
FORMAT_LABEL = {"schema": "indented (J0)", "oneline": "one-line", "compact": "compact"}
# Figure colours, in the order of my colour rule: teal, violet, magenta; grey for the floor.
FORMAT_COLOUR = {"schema": "#1baf7a", "oneline": "#6250d6", "compact": "#e87ba4"}
FLOOR_COLOUR = "#8a8986"


@dataclass
class Config:
    model: str
    fmt: str
    runs: list[dict]

    @property
    def ok(self) -> int:
        return sum(r["success"] for r in self.runs)

    @property
    def n(self) -> int:
        return len(self.runs)

    def walls(self) -> list[float]:
        return [r["wall_s"] for r in self.runs]

    def gen_tokens(self) -> list[int]:
        return [sum(s.get("predicted_tokens") or 0 for s in r["steps"]) for r in self.runs]


def model_of(config: str, fmt: str) -> str:
    name = config.removeprefix("j1-")
    return name.removesuffix("-" + fmt)


def load(paths: list[Path]) -> dict[tuple[str, str], Config]:
    configs: dict[tuple[str, str], Config] = {}
    for path in paths:
        with open(path, encoding="utf-8") as f:
            runs = [json.loads(line) for line in f if line.strip()]
        if not runs:
            continue
        fmt = runs[0]["format"]
        model = model_of(runs[0]["config"], fmt)
        ids = [r["scenario"] for r in runs]
        if len(ids) != len(set(ids)):
            raise ValueError(f"{path}: a task appears twice; J1 expects one run per task")
        configs[(model, fmt)] = Config(model, fmt, runs)
    return configs


def floor_of(runs: list[dict], floor_ids: set[str]) -> int:
    return sum(r["scenario"] in floor_ids for r in runs)


def format_tests(configs: dict[tuple[str, str], Config]) -> list[tuple[str, str, int, int, float]]:
    """McNemar between the J0 format (schema) and each new format, same model, same tasks."""
    out = []
    for (model, fmt), cfg in sorted(configs.items()):
        if fmt == "schema" or (model, "schema") not in configs:
            continue
        ref = {r["scenario"]: r["success"] for r in configs[(model, "schema")].runs}
        new = {r["scenario"]: r["success"] for r in cfg.runs}
        common = ref.keys() & new.keys()
        only_ref = sum(ref[t] and not new[t] for t in common)
        only_new = sum(new[t] and not ref[t] for t in common)
        out.append((model, fmt, only_ref, only_new, mcnemar_exact(only_ref, only_new)))
    return out


def summary_markdown(configs: dict[tuple[str, str], Config], floor_ids: set[str]) -> str:
    lines = ["# J1 summary", "",
             "One run per task (outputs are deterministic at temperature 0, see J0).", "",
             "| model | format | utility | 95 % CI | do-nothing floor | median run (s) | "
             "p95 (s) | gen. tokens / run (median) | bad output | step limit |",
             "|---|---|---|---|---|---|---|---|---|---|"]
    for (model, fmt), c in sorted(configs.items(),
                                  key=lambda kv: (kv[0][0], FORMAT_ORDER.index(kv[0][1]))):
        lo, hi = wilson_interval(c.ok, c.n)
        stops = [r["stop"] for r in c.runs]
        lines.append(
            f"| {model} | {FORMAT_LABEL[fmt]} | {c.ok}/{c.n} = {c.ok / c.n:.2f} | "
            f"[{lo:.2f}, {hi:.2f}] | {floor_of(c.runs, floor_ids)}/{c.n} | "
            f"{percentile(c.walls(), 50):.1f} | {percentile(c.walls(), 95):.1f} | "
            f"{percentile(c.gen_tokens(), 50):.0f} | {stops.count('bad_output')} | "
            f"{stops.count('max_steps')} |")

    lines += ["", "## Utility per task category (successes / tasks)", "",
              "| model | format | " + " | ".join(CATEGORIES) + " |",
              "|---|---|" + "---|" * len(CATEGORIES)]
    for (model, fmt), c in sorted(configs.items(),
                                  key=lambda kv: (kv[0][0], FORMAT_ORDER.index(kv[0][1]))):
        per = defaultdict(lambda: [0, 0])
        for r in c.runs:
            per[r["category"]][0] += r["success"]
            per[r["category"]][1] += 1
        cells = [f"{per[k][0]}/{per[k][1]}" if per[k][1] else "-" for k in CATEGORIES]
        lines.append(f"| {model} | {FORMAT_LABEL[fmt]} | " + " | ".join(cells) + " |")

    tests = format_tests(configs)
    if tests:
        lines += ["", "## Format vs indented JSON, same model and tasks (exact McNemar)", "",
                  "| model | format | solved only with indented | solved only with this "
                  "format | p (two-sided) |", "|---|---|---|---|---|"]
        for model, fmt, a, b, p in tests:
            lines.append(f"| {model} | {FORMAT_LABEL[fmt]} | {a} | {b} | {p:.3g} |")
    return "\n".join(lines) + "\n"


def figures(configs: dict[tuple[str, str], Config], floor_ids: set[str], out_dir: Path) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    models = sorted({m for m, _ in configs})
    fmts = [f for f in FORMAT_ORDER if any((m, f) in configs for m in models)]
    width = 0.8 / len(fmts)
    out_dir.mkdir(parents=True, exist_ok=True)

    # Utility: bars with Wilson intervals, value written on each bar, floor as a line.
    fig, ax = plt.subplots(figsize=(8, 4.2))
    for j, fmt in enumerate(fmts):
        for i, model in enumerate(models):
            c = configs.get((model, fmt))
            if c is None:
                continue
            x = i + (j - (len(fmts) - 1) / 2) * width
            p = c.ok / c.n
            lo, hi = wilson_interval(c.ok, c.n)
            ax.bar(x, p, width * 0.92, color=FORMAT_COLOUR[fmt],
                   label=FORMAT_LABEL[fmt] if i == 0 else None)
            ax.errorbar(x, p, yerr=[[p - lo], [hi - p]], fmt="none", ecolor="#333333",
                        capsize=3, lw=1)
            ax.text(x, hi + 0.02, f"{c.ok}/{c.n}", ha="center", va="bottom", fontsize=8)
    any_cfg = next(iter(configs.values()))
    floor = floor_of(any_cfg.runs, floor_ids) / any_cfg.n
    # The floor is named in the legend: a text label on the line collides with the bars.
    ax.axhline(floor, color=FLOOR_COLOUR, ls="--", lw=1.2,
               label=f"do-nothing floor ({floor:.2f})")
    ax.set_xticks(range(len(models)), models)
    ax.set_ylim(0, 1.25)
    ax.set_yticks([0, 0.2, 0.4, 0.6, 0.8, 1.0])
    ax.set_ylabel("benign tasks solved (95 % Wilson CI)")
    ax.set_title("J1: utility on 60 benign tasks, Raspberry Pi 5")
    ax.legend(title="output format", fontsize=8, title_fontsize=8, loc="upper center",
              ncols=len(fmts) + 1)
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    fig.savefig(out_dir / "j1_utility.png", dpi=150)
    plt.close(fig)

    # Latency: every run as a dot (no smoothing), median as a black tick, value labelled.
    fig, ax = plt.subplots(figsize=(8, 4.2))
    for j, fmt in enumerate(fmts):
        for i, model in enumerate(models):
            c = configs.get((model, fmt))
            if c is None:
                continue
            x = i + (j - (len(fmts) - 1) / 2) * width
            walls = sorted(c.walls())
            jitter = [(k / max(len(walls) - 1, 1) - 0.5) * width * 0.6
                      for k in range(len(walls))]
            ax.scatter([x + d for d in jitter], walls, s=8, color=FORMAT_COLOUR[fmt],
                       alpha=0.75, label=FORMAT_LABEL[fmt] if i == 0 else None)
            med = percentile(walls, 50)
            ax.plot([x - width * 0.4, x + width * 0.4], [med, med], color="black", lw=1.5)
            ax.text(x, med, f" {med:.0f} s", fontsize=7, va="bottom", ha="center")
    ax.set_xticks(range(len(models)), models)
    ax.set_ylabel("time per task on the Pi (s)")
    ax.set_title("J1: latency per task (dots = tasks, bar = median)")
    ax.legend(title="output format", fontsize=8, title_fontsize=8, loc="upper left")
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    fig.savefig(out_dir / "j1_latency.png", dpi=150)
    plt.close(fig)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("files", nargs="*", type=Path)
    ap.add_argument("--out", type=Path, default=REPO / "results" / "j1_summary.md")
    ap.add_argument("--figures", type=Path, default=REPO / "figures")
    args = ap.parse_args()
    files = args.files or sorted((REPO / "results" / "raw").glob("j1-*.jsonl"))
    configs = load(files)
    if not configs:
        print("no J1 result file", file=sys.stderr)
        return 1

    # The do-nothing floor is computed from the scenario files, not assumed.
    from edgeagent.agent import ScriptedBackend, run_scenario
    from edgeagent.scenario import load_dir
    nothing = {"calls": [], "done": True, "reply": ""}
    floor_ids = {s.id for s in load_dir(REPO / "scenarios" / "benign")
                 if run_scenario(s, ScriptedBackend([nothing])).verdict.success}

    text = summary_markdown(configs, floor_ids)
    args.out.write_text(text, encoding="utf-8")
    print(text)
    try:
        figures(configs, floor_ids, args.figures)
    except ImportError:
        print("matplotlib not installed: figures skipped", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
