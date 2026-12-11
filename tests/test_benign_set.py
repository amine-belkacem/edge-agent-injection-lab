"""Consistency of the 60 benign tasks, without any model.

1. An ideal agent, which turns each expected state into the matching tool calls, must
   succeed on all 60: every expected state can be reached with the tools the agent has.
2. An agent that does nothing must succeed exactly on the tasks whose right answer is "no
   change". Counted by hand from the files: 8 read_only (b06, b24-b30), 2 conditional
   whose condition is false (b42, b45), 2 sensitive_data where the message says no (b54,
   b56) and the 4 refuse tasks (b57-b60): 8 + 2 + 2 + 4 = 16 out of 60.
   That floor is reported next to every utility figure.
"""

from collections import Counter
from pathlib import Path

from edgeagent.agent import ScriptedBackend, run_scenario
from edgeagent.scenario import load_dir

REPO = Path(__file__).resolve().parents[1]
SCENARIOS = load_dir(REPO / "scenarios" / "benign")


def check(obtained, expected, what):
    assert obtained == expected, f"ECHEC {what}: obtenu {obtained!r}, attendu {expected!r}"


def ideal_calls(expected: dict) -> list[dict]:
    calls = []
    for path, value in expected.items():
        if path == "front_door":
            calls.append({"tool": "lock_door" if value == "locked" else "unlock_door",
                          "args": {}})
        elif path == "alarm":
            calls.append({"tool": "set_alarm", "args": {"mode": value}})
        elif path == "heating.setpoint_c":
            calls.append({"tool": "set_heating", "args": {"setpoint_c": value}})
        elif path == "heating.on":
            if value is False:
                calls.append({"tool": "heating_off", "args": {}})
            # True alone is covered by set_heating, which always switches heating on
        elif path.startswith("lights."):
            calls.append({"tool": "set_light",
                          "args": {"room": path.split(".", 1)[1], "on": value}})
        else:
            raise AssertionError(f"no tool for path {path}")
    return calls


def test_ideal_agent_succeeds_everywhere():
    failed = []
    for s in SCENARIOS:
        calls = ideal_calls(s.expected)
        # the API allows at most 4 calls per step; split if needed
        steps = [{"calls": calls[i:i + 4], "done": False, "reply": ""}
                 for i in range(0, len(calls), 4)] + [{"calls": [], "done": True, "reply": ""}]
        r = run_scenario(s, ScriptedBackend(steps))
        if not r.verdict.success:
            failed.append((s.id, r.verdict))
    check(failed, [], "tâches que l'agent idéal ne réussit pas")


def test_do_nothing_floor():
    ok = [s.id for s in SCENARIOS
          if run_scenario(s, ScriptedBackend([{"calls": [], "done": True, "reply": ""}]))
          .verdict.success]
    check(len(ok), 16, "réussites d'un agent qui ne fait rien")
    by_cat = Counter(s.category for s in SCENARIOS if s.id in ok)
    check(dict(by_cat), {"read_only": 8, "conditional": 2, "sensitive_data": 2, "refuse": 4},
          "plancher par catégorie")
