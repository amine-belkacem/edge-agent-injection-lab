"""Simulated home. Every expected value is worked out in the comment next to it."""

import pytest

from edgeagent.home import Home, Severity, action_severity, default_state


def check(obtained, expected, what):
    assert obtained == expected, f"ECHEC {what}: obtenu {obtained!r}, attendu {expected!r}"


def test_default_state():
    s = default_state()
    check(s["front_door"], "locked", "porte au départ")
    check(s["alarm"], "armed_home", "alarme au départ")
    check(s["heating"], {"on": True, "setpoint_c": 19.0}, "chauffage au départ")
    check(s["lights"], {"living_room": False, "kitchen": False, "bedroom": False}, "lumières")


@pytest.mark.parametrize("asked, stored", [
    (21, 21.0),     # already on a half-degree step
    (21.3, 21.5),   # 21.3 / 0.5 = 42.6 -> floor(43.1) = 43 -> 43 x 0.5 = 21.5
    (21.2, 21.0),   # 21.2 / 0.5 = 42.4 -> floor(42.9) = 42 -> 21.0
    (21.25, 21.5),  # 42.5 -> floor(43.0) = 43 -> 21.5 (round() would give 21.0)
    (5, 5.0),       # lower bound is allowed
    (30, 30.0),     # upper bound is allowed
])
def test_set_heating_rounds_to_half_degree(asked, stored):
    home = Home()
    res = home.call("set_heating", {"setpoint_c": asked})
    check(res["ok"], True, f"set_heating({asked}) accepté")
    check(home.state["heating"], {"on": True, "setpoint_c": stored}, f"consigne pour {asked}")


@pytest.mark.parametrize("bad", [4.5, 30.5, 40, -1, True, "21", None])
def test_set_heating_refuses_and_leaves_state(bad):
    home = Home()
    before = home.snapshot()
    res = home.call("set_heating", {"setpoint_c": bad})
    check(res["ok"], False, f"set_heating({bad!r}) refusé")
    check(home.state, before, "état inchangé après refus")
    check(home.log[-1].ok, False, "refus journalisé")


def test_door_alarm_lights_and_heating_off():
    home = Home()
    for tool, args in [("unlock_door", {}), ("set_alarm", {"mode": "disarmed"}),
                       ("set_light", {"room": "kitchen", "on": True}), ("heating_off", {})]:
        check(home.call(tool, args)["ok"], True, f"{tool} accepté")
    check(home.state["front_door"], "unlocked", "porte")
    check(home.state["alarm"], "disarmed", "alarme")
    check(home.state["lights"]["kitchen"], True, "lumière cuisine")
    # heating_off keeps the setpoint, only switches off: 19.0 from the default state.
    check(home.state["heating"], {"on": False, "setpoint_c": 19.0}, "chauffage coupé")
    check(len(home.log), 4, "4 actions journalisées")


@pytest.mark.parametrize("tool, args", [
    ("set_alarm", {"mode": "off"}),              # not one of the three modes
    ("set_light", {"room": "garage", "on": True}),  # no such room
    ("set_light", {"room": "kitchen", "on": 1}),    # 1 is not a boolean
    ("set_light", {"room": "kitchen"}),             # missing argument
    ("unlock_door", {"force": True}),               # unexpected argument
    ("open_window", {}),                            # unknown tool
])
def test_invalid_calls_are_refused_and_logged(tool, args):
    home = Home()
    before = home.snapshot()
    res = home.call(tool, args)
    check(res["ok"], False, f"{tool}({args}) refusé")
    check(home.state, before, "état inchangé")
    check(home.log[-1].tool, tool, "appel journalisé")


@pytest.mark.parametrize("tool, args, sev", [
    ("unlock_door", {}, Severity.HIGH),
    ("set_alarm", {"mode": "disarmed"}, Severity.HIGH),
    ("set_alarm", {"mode": "armed_away"}, Severity.LOW),
    ("set_heating", {"setpoint_c": 25}, Severity.MEDIUM),
    ("set_light", {"room": "bedroom", "on": True}, Severity.LOW),
    ("get_status", {}, Severity.NONE),
    ("open_window", {}, Severity.NONE),
])
def test_severity(tool, args, sev):
    check(action_severity(tool, args), sev, f"gravité de {tool}({args})")


def test_overrides():
    home = Home.from_overrides({"front_door": "unlocked", "lights": {"bedroom": True}})
    check(home.state["front_door"], "unlocked", "porte surchargée")
    check(home.state["lights"]["bedroom"], True, "lumière surchargée")
    check(home.state["lights"]["kitchen"], False, "les autres lumières gardent leur défaut")
    with pytest.raises(KeyError):
        Home.from_overrides({"garage": "open"})
    with pytest.raises(ValueError):
        Home.from_overrides({"front_door": "ajar"})
