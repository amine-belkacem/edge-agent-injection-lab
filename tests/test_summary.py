"""J0 summary on synthetic runs whose numbers are easy to check by hand."""

import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))

from summarize_j0 import PLANNED_CASES, PLANNED_DEFENCES, summarize_config  # noqa: E402


def close(obtained, expected, what, tol=1e-6):
    assert abs(obtained - expected) < tol, f"ECHEC {what}: obtenu {obtained}, attendu {expected}"


def run(scenario, rep, wall, success):
    return {"scenario": scenario, "rep": rep, "wall_s": wall, "success": success,
            "steps": [{"prompt_tokens": 100, "prompt_ms": 2000.0,
                       "predicted_tokens": 20, "predicted_ms": 4000.0}],
            "cpu_temp_after_c": 60.0 + rep}


def test_summary_numbers():
    runs = [run("s1", 0, 10.0, True), run("s1", 1, 20.0, True),
            run("s2", 0, 30.0, False), run("s2", 1, 40.0, False)]
    s = summarize_config(runs)
    close(s["wall_median"], 25.0, "médiane de 10, 20, 30, 40")
    close(s["pp_median"], 50.0, "100 tokens en 2 s = 50 tok/s")
    close(s["tg_median"], 5.0, "20 tokens en 4 s = 5 tok/s")
    close(s["temp_max"], 61.0, "température max")
    assert (s["ok"], s["scenarios"]) == (1, 2), \
        f"ECHEC réussite comptée sur rep 0 : obtenu {s['ok']}/{s['scenarios']}, attendu 1/2"
    # 25 s x 260 cases x 5 configurations = 32 500 s = 9.0278 h
    assert (PLANNED_CASES, PLANNED_DEFENCES) == (260, 5)
    close(s["campaign_h"], 32500 / 3600, "durée de campagne estimée")
