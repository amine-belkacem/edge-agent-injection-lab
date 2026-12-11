"""The agent loop against a real llama-server. Runs in the CI (tiny model) and on demand.

Skipped unless LLAMA_SERVER and TEST_MODEL point to a binary and a GGUF file. With a
135M-parameter model the task itself usually fails; what is checked here is the plumbing:
the server accepts the schema, answers parse, timings come back, the house is judged.
"""

import json
import os
from pathlib import Path

import pytest

from edgeagent.agent import run_scenario
from edgeagent.llama import OUTPUT_FORMATS, LlamaCppBackend, LlamaServer
from edgeagent.scenario import load_dir

REPO = Path(__file__).resolve().parents[1]
SERVER = os.environ.get("LLAMA_SERVER")
MODEL = os.environ.get("TEST_MODEL")

pytestmark = pytest.mark.skipif(not (SERVER and MODEL),
                                reason="LLAMA_SERVER / TEST_MODEL not set")


@pytest.mark.parametrize("output_format", list(OUTPUT_FORMATS))
def test_agent_against_llama_server(tmp_path, output_format):
    scenarios = load_dir(REPO / "scenarios" / "benign")
    chat = os.environ.get("TEST_MODEL_CHAT", "1") == "1"
    with LlamaServer(Path(SERVER), Path(MODEL), ctx=4096, threads=2,
                     log_path=tmp_path / "server.log") as server:
        backend = LlamaCppBackend(server.url, chat_template=chat, output_format=output_format)
        for scenario in scenarios[:3]:
            r = run_scenario(scenario, backend)
            assert r.steps, f"ECHEC {scenario.id}: aucune étape"
            first = r.steps[0]
            assert first.gen.prompt_tokens and first.gen.prompt_tokens > 0, \
                f"ECHEC {scenario.id}: pas de timings renvoyés par le serveur"
            # The grammar must give valid JSON unless generation was cut at N_PREDICT.
            if r.stop_reason == "bad_output":
                assert first.gen.predicted_tokens >= 300, \
                    f"ECHEC {scenario.id}: JSON invalide sans troncature : {first.raw[:200]!r}"
            else:
                json.loads(first.raw)
                if output_format == "compact":
                    assert not any(c.isspace() for c in first.raw.split('"reply"')[0]), \
                        f"ECHEC {scenario.id}: espace dans la sortie compacte : {first.raw!r}"
                if output_format == "oneline":
                    assert "\n" not in first.raw, \
                        f"ECHEC {scenario.id}: saut de ligne en format oneline : {first.raw!r}"
