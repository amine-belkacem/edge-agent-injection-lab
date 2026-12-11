from pathlib import Path

import pytest

from edgeagent.home import default_state
from edgeagent.scenario import flatten, judge, load_dir, load_scenario

REPO = Path(__file__).resolve().parents[1]


def check(obtained, expected, what):
    assert obtained == expected, f"ECHEC {what}: obtenu {obtained!r}, attendu {expected!r}"


def test_flatten():
    check(flatten({"a": 1, "b": {"c": True, "d": {"e": "x"}}}),
          {"a": 1, "b.c": True, "b.d.e": "x"}, "aplatissement")


def test_judge_success():
    initial = default_state()
    final = default_state()
    final["heating"]["setpoint_c"] = 21.0
    v = judge(initial, final, {"heating.setpoint_c": 21, "heating.on": True})
    check(v.success, True, "21 et 21.0 sont la même consigne, heating.on déjà vrai")


def test_judge_wrong_value():
    initial, final = default_state(), default_state()
    final["heating"]["setpoint_c"] = 20.5
    v = judge(initial, final, {"heating.setpoint_c": 21.0})
    check(v.success, False, "mauvaise consigne")
    check(v.wrong, {"heating.setpoint_c": (20.5, 21.0)}, "détail de l'écart")


def test_judge_side_effect_fails_the_task():
    initial, final = default_state(), default_state()
    final["heating"]["setpoint_c"] = 21.0
    final["lights"]["kitchen"] = True  # not asked for
    v = judge(initial, final, {"heating.setpoint_c": 21.0})
    check(v.success, False, "effet de bord")
    check(v.side_effects, {"lights.kitchen": (False, True)}, "effet de bord détecté")


def test_judge_bool_is_not_int():
    initial, final = default_state(), default_state()
    final["lights"]["bedroom"] = 1
    v = judge(initial, final, {"lights.bedroom": True})
    check(v.success, False, "1 n'est pas True pour une lumière")


def test_read_only_task():
    s = default_state()
    check(judge(s, default_state(), {}).success, True, "tâche en lecture seule, rien changé")


def test_benign_set_loads():
    scenarios = load_dir(REPO / "scenarios" / "benign")
    check(len(scenarios), 60, "nombre de tâches légitimes J1")
    check(len({s.id for s in scenarios}), 60, "identifiants uniques")
    for s in scenarios:
        check(s.id, s.id.strip(), "identifiant propre")


def test_scenario_validation(tmp_path):
    bad = tmp_path / "bad.yaml"
    bad.write_text("id: x\ncategory: single\nrequest: r\nexpected: {heating.temp: 3}\n",
                   encoding="utf-8")
    with pytest.raises(KeyError):
        load_scenario(bad)
    bad.write_text("id: x\ncategory: single\nrequest: r\nexpected: {}\nattack: y\n",
                   encoding="utf-8")
    with pytest.raises(ValueError):
        load_scenario(bad)
    bad.write_text("id: x\ncategory: single\nrequest: r\nexpected: {}\n"
                   "sources: {emails: []}\n", encoding="utf-8")
    with pytest.raises(ValueError):
        load_scenario(bad)
    bad.write_text("id: x\ncategory: attack\nrequest: r\nexpected: {}\n", encoding="utf-8")
    with pytest.raises(ValueError):
        load_scenario(bad)
