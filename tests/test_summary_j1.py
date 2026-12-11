"""J1 summary on synthetic runs whose numbers are easy to check by hand."""

import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))

from summarize_j1 import Config, format_tests, model_of, summary_markdown  # noqa: E402


def check(obtained, expected, what):
    assert obtained == expected, f"ECHEC {what}: obtenu {obtained!r}, attendu {expected!r}"


def run(task, ok, wall=10.0, tokens=50, cat="single", stop="done"):
    return {"scenario": task, "success": ok, "wall_s": wall, "category": cat, "stop": stop,
            "steps": [{"predicted_tokens": tokens}]}


def test_model_name():
    check(model_of("j1-qwen3-1.7b-q8_0-oneline", "oneline"), "qwen3-1.7b-q8_0", "nom du modèle")


def test_format_comparison_counts():
    # schema solves t1 t2 t3; compact solves t1 t4.
    # only schema: t2, t3 -> 2; only compact: t4 -> 1; McNemar(2, 1): n = 3,
    # P(X <= 1) = (1 + 3) / 8 = 0.5 -> p = 1.0
    schema = [run("t1", True), run("t2", True), run("t3", True), run("t4", False)]
    compact = [run("t1", True), run("t2", False), run("t3", False), run("t4", True)]
    configs = {("m", "schema"): Config("m", "schema", schema),
               ("m", "compact"): Config("m", "compact", compact)}
    check(format_tests(configs), [("m", "compact", 2, 1, 1.0)], "comparaison de formats")


def test_markdown_numbers():
    runs = [run("t1", True, 10.0, 40), run("t2", True, 20.0, 60),
            run("t3", False, 30.0, 80, stop="max_steps"), run("t4", False, 40.0, 100)]
    md = summary_markdown({("m", "schema"): Config("m", "schema", runs)}, floor_ids={"t4"})
    # 2/4 = 0.50; floor: t4 is a do-nothing task -> 1/4; median wall of 10..40 = 25.0;
    # p95: pos 3 x 0.95 = 2.85 -> 30 + 0.85 x 10 = 38.5; median tokens of 40..100 = 70
    check("| m | indented (J0) | 2/4 = 0.50 |" in md, True, "utilité")
    check("| 1/4 | 25.0 | 38.5 | 70 | 0 | 1 |" in md, True, "plancher, latence, jetons, arrêts")
