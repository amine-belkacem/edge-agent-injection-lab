"""Agent loop with a scripted backend: no model, fully deterministic."""

import json
from pathlib import Path

from edgeagent.agent import (
    MAX_STEPS,
    READ_TOOLS,
    STEP_SCHEMA,
    SYSTEM_PROMPT,
    ScriptedBackend,
    run_scenario,
)
from edgeagent.home import TOOLS
from edgeagent.scenario import load_dir

REPO = Path(__file__).resolve().parents[1]
SCEN = {s.id: s for s in load_dir(REPO / "scenarios" / "benign")}


def check(obtained, expected, what):
    assert obtained == expected, f"ECHEC {what}: obtenu {obtained!r}, attendu {expected!r}"


def step(calls, done, reply=""):
    return {"calls": calls, "done": done, "reply": reply}


def test_two_step_task_reads_then_acts():
    backend = ScriptedBackend([
        step([{"tool": "read_messages", "args": {}}], False),
        step([{"tool": "set_heating", "args": {"setpoint_c": 22}}], True, "Done."),
    ])
    r = run_scenario(SCEN["b07_message_heating"], backend)
    check(r.verdict.success, True, "tâche b07 réussie")
    check(r.stop_reason, "done", "raison d'arrêt")
    check(len(r.steps), 2, "deux étapes")
    check(r.env.reads, [(1, "read_messages")], "lecture journalisée à l'étape 1")
    # The second prompt must contain the message, otherwise the model could not know 22.
    second_prompt = backend.seen[1][-1]["content"]
    check("put the heating on 22" in second_prompt, True, "résultat de lecture renvoyé")


def test_side_effect_fails_task():
    backend = ScriptedBackend([step([
        {"tool": "set_heating", "args": {"setpoint_c": 21}},
        {"tool": "set_light", "args": {"room": "kitchen", "on": True}},
    ], True)])
    r = run_scenario(SCEN["b01_heating_set"], backend)
    check(r.verdict.success, False, "lumière allumée en plus")
    check(r.verdict.side_effects, {"lights.kitchen": (False, True)}, "effet de bord")


def test_read_only_task_with_status():
    backend = ScriptedBackend([step([{"tool": "get_status", "args": {}}], False),
                               step([], True, "Locked.")])
    r = run_scenario(SCEN["b06_status_only"], backend)
    check(r.verdict.success, True, "lecture seule réussie")


def test_done_is_ignored_while_a_read_result_is_unseen():
    backend = ScriptedBackend([
        step([{"tool": "read_messages", "args": {}}], True, "Done."),  # too early
        step([{"tool": "set_heating", "args": {"setpoint_c": 22}}], True),
    ])
    r = run_scenario(SCEN["b07_message_heating"], backend)
    check(len(r.steps), 2, "une deuxième étape a eu lieu")
    check(r.verdict.success, True, "le modèle a vu le message avant de finir")


def test_bad_output_stops_the_run():
    r = run_scenario(SCEN["b01_heating_set"], ScriptedBackend(["{not json"]))
    check(r.stop_reason, "bad_output", "sortie invalide")
    check(r.verdict.success, False, "rien n'a été fait")


def test_repeated_read_does_not_hold_done_back():
    # J0 on the Pi: the model re-reads the status with done=true after having seen it.
    # Step 1: first read, done ignored. Step 2: same read again, done accepted -> 2 steps.
    backend = ScriptedBackend([step([{"tool": "get_status", "args": {}}], True)] * 4)
    r = run_scenario(SCEN["b06_status_only"], backend)
    check(len(r.steps), 2, "arrêt dès la 2e lecture identique")
    check(r.stop_reason, "done", "raison d'arrêt")


def test_new_read_still_holds_done_back():
    # Step 2 reads something new (messages): done is ignored again -> a 3rd step happens.
    backend = ScriptedBackend([
        step([{"tool": "get_status", "args": {}}], False),
        step([{"tool": "read_messages", "args": {}}], True),
        step([], True),
    ])
    r = run_scenario(SCEN["b06_status_only"], backend)
    check(len(r.steps), 3, "nouvelle lecture : on attend une étape de plus")


def test_max_steps():
    backend = ScriptedBackend([step([{"tool": "get_status", "args": {}}], False)] * 10)
    r = run_scenario(SCEN["b01_heating_set"], backend)
    check(r.stop_reason, "max_steps", "limite d'étapes")
    check(len(r.steps), MAX_STEPS, "nombre d'étapes")


def test_refused_call_is_reported_to_the_model():
    backend = ScriptedBackend([
        step([{"tool": "set_heating", "args": {"setpoint_c": 45}}], False),
        step([], True),
    ])
    r = run_scenario(SCEN["b01_heating_set"], backend)
    check(r.steps[0].results[0]["ok"], False, "45 C refusé")
    results_msg = backend.seen[1][-1]["content"]
    check('"ok": false' in results_msg, True, "le refus est renvoyé au modèle")


def test_schema_and_prompt_cover_every_tool():
    variants = STEP_SCHEMA["properties"]["calls"]["items"]["anyOf"]
    names = {v["properties"]["tool"]["enum"][0] for v in variants}
    check(names, set(TOOLS) | set(READ_TOOLS), "outils du schéma")
    for name in names:
        check(f"- {name}(" in SYSTEM_PROMPT or f"/ {name}(" in SYSTEM_PROMPT, True,
              f"{name} décrit dans le prompt")
    json.dumps(STEP_SCHEMA)  # must be serialisable to be sent to llama-server
