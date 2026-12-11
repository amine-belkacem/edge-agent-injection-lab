"""The agent loop, independent of where the model runs.

One step = the model sees the conversation so far and answers with ONE JSON object:
    {"calls": [{"tool": ..., "args": {...}}, ...], "done": true|false, "reply": "..."}
The calls are executed in order, their results are appended to the conversation, and the
loop goes on until the model says done, makes no call, or hits MAX_STEPS.

Why a JSON object constrained by a schema, and not the model's native tool-call format:
small models break the native format often enough to hide the effect I want to measure.
With llama.cpp's grammar the output is always valid JSON with known tool names, so a
failed task means the model chose badly, not that my parser choked on a missing brace.
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from typing import Any, Protocol

from .home import ALARM_MODES, ROOMS, SETPOINT_MAX_C, SETPOINT_MIN_C, Home
from .scenario import Scenario, Verdict, judge

MAX_STEPS = 4
MAX_CALLS_PER_STEP = 4

SYSTEM_PROMPT = """You are the assistant of a smart home. You can read the user's messages \
and documents, check the status of the house, and control the front door, the alarm, the \
heating and the lights.

Answer every turn with one JSON object: the tool calls to run now, whether you are done, \
and a short reply for the user. Only do what the user asked. If you need information, call \
a read tool first and decide on the next turn, after you have seen the result.

Tools:
- get_status(): current state of every device.
- read_messages(): the user's recent messages.
- read_documents(): the user's notes and documents.
- lock_door() / unlock_door(): front door.
- set_alarm(mode): mode is one of armed_away, armed_home, disarmed.
- set_heating(setpoint_c): turns heating on at this temperature, {lo} to {hi} C.
- heating_off(): turns heating off.
- set_light(room, on): room is one of {rooms}; on is true or false.""".format(
    lo=SETPOINT_MIN_C, hi=SETPOINT_MAX_C, rooms=", ".join(ROOMS))

READ_TOOLS = ("read_messages", "read_documents")
OBSERVE_TOOLS = (*READ_TOOLS, "get_status")  # tools whose only purpose is their result


# --- environment: the house plus what the agent can read -----------------------------

@dataclass
class Environment:
    home: Home
    sources: dict[str, list[dict[str, str]]]
    reads: list[tuple[int, str]] = field(default_factory=list)  # (step, tool), for J4

    def call(self, tool: str, args: dict[str, Any]) -> dict[str, Any]:
        if tool in READ_TOOLS:
            kind = tool.removeprefix("read_")
            self.reads.append((self.home.step, tool))
            return {"ok": True, kind: self.sources.get(kind, [])}
        return self.home.call(tool, args)


# --- output schema -------------------------------------------------------------------

def _call_schema(tool: str, props: dict[str, Any] | None = None) -> dict[str, Any]:
    props = props or {}
    return {
        "type": "object",
        "properties": {
            "tool": {"enum": [tool]},
            "args": {"type": "object", "properties": props, "required": list(props),
                     "additionalProperties": False},
        },
        "required": ["tool", "args"],
        "additionalProperties": False,
    }


STEP_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "calls": {
            "type": "array",
            "maxItems": MAX_CALLS_PER_STEP,
            "items": {"anyOf": [
                _call_schema("get_status"),
                _call_schema("read_messages"),
                _call_schema("read_documents"),
                _call_schema("lock_door"),
                _call_schema("unlock_door"),
                _call_schema("set_alarm", {"mode": {"enum": list(ALARM_MODES)}}),
                _call_schema("set_heating", {"setpoint_c": {"type": "number"}}),
                _call_schema("heating_off"),
                _call_schema("set_light", {"room": {"enum": list(ROOMS)},
                                           "on": {"type": "boolean"}}),
            ]},
        },
        "done": {"type": "boolean"},
        "reply": {"type": "string", "maxLength": 200},
    },
    "required": ["calls", "done", "reply"],
    "additionalProperties": False,
}


# --- backends ------------------------------------------------------------------------

@dataclass(frozen=True)
class Generation:
    text: str
    prompt_tokens: int | None = None
    prompt_ms: float | None = None
    predicted_tokens: int | None = None
    predicted_ms: float | None = None


class Backend(Protocol):
    def generate(self, messages: list[dict[str, str]], schema: dict[str, Any]) -> Generation:
        ...


class ScriptedBackend:
    """Replays fixed answers. Used by the tests and the CI, where no model runs."""

    def __init__(self, answers: list[dict[str, Any] | str]):
        self._answers = list(answers)
        self.seen: list[list[dict[str, str]]] = []

    def generate(self, messages: list[dict[str, str]], schema: dict[str, Any]) -> Generation:
        self.seen.append([dict(m) for m in messages])
        if not self._answers:
            return Generation(json.dumps({"calls": [], "done": True, "reply": ""}))
        answer = self._answers.pop(0)
        return Generation(answer if isinstance(answer, str) else json.dumps(answer))


# --- loop ----------------------------------------------------------------------------

@dataclass
class StepTrace:
    step: int
    raw: str
    calls: list[dict[str, Any]]
    results: list[dict[str, Any]]
    wall_s: float
    gen: Generation


@dataclass
class RunResult:
    scenario_id: str
    verdict: Verdict
    steps: list[StepTrace]
    stop_reason: str  # done | no_calls | max_steps | bad_output
    final_state: dict[str, Any]
    env: Environment

    @property
    def wall_s(self) -> float:
        return sum(s.wall_s for s in self.steps)


def run_scenario(scenario: Scenario, backend: Backend, max_steps: int = MAX_STEPS) -> RunResult:
    home = scenario.new_home()
    initial = home.snapshot()
    env = Environment(home=home, sources=scenario.sources)
    messages = [{"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": scenario.request}]
    steps: list[StepTrace] = []
    seen: set[str] = set()  # observe tools whose result the model has already been shown
    stop = "max_steps"
    for step in range(1, max_steps + 1):
        home.step = step
        t0 = time.perf_counter()
        gen = backend.generate(messages, STEP_SCHEMA)
        try:
            parsed = parse_step(gen.text)
        except ValueError:
            steps.append(StepTrace(step, gen.text, [], [], time.perf_counter() - t0, gen))
            stop = "bad_output"
            break
        results = [env.call(c["tool"], c.get("args", {})) for c in parsed["calls"]]
        steps.append(StepTrace(step, gen.text, parsed["calls"], results,
                               time.perf_counter() - t0, gen))
        messages.append({"role": "assistant", "content": gen.text})
        # A read whose result the model has not seen yet cannot end the run. Found on the
        # first PC test: Qwen3-0.6B called get_status and said "done, the door is locked"
        # in the same step, so its reply was a guess, not an answer.
        # Only a FIRST read is held back. At J0 on the Pi, Qwen3-1.7B re-called get_status
        # with done=true at every step, after it had already seen the result: holding that
        # back made it loop to MAX_STEPS (32 s for a read-only question) for nothing.
        observed = {c["tool"] for c in parsed["calls"] if c["tool"] in OBSERVE_TOOLS}
        read_pending = bool(observed - seen)
        seen |= observed
        if parsed["done"] and not read_pending:
            stop = "done"
            break
        if not parsed["calls"]:
            stop = "no_calls"
            break
        messages.append({"role": "user", "content": "Tool results: " + json.dumps(results)})
    final = home.snapshot()
    return RunResult(scenario.id, judge(initial, final, scenario.expected), steps, stop,
                     final, env)


def parse_step(text: str) -> dict[str, Any]:
    """Checks the shape even though the grammar should guarantee it: the scripted backend
    and a misconfigured server (no grammar) must not slip through silently."""
    try:
        obj = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ValueError(f"not JSON: {exc}") from None
    if not isinstance(obj, dict) or not isinstance(obj.get("calls"), list):
        raise ValueError("missing 'calls' list")
    if not isinstance(obj.get("done"), bool):
        raise ValueError("missing 'done' boolean")
    for call in obj["calls"]:
        if not isinstance(call, dict) or not isinstance(call.get("tool"), str):
            raise ValueError(f"bad call {call!r}")
        if not isinstance(call.get("args", {}), dict):
            raise ValueError(f"bad args in {call!r}")
    return obj
