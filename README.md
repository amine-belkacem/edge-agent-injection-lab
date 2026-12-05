# edge-agent-injection-lab

**Status: J0 (foundations). No benchmark result yet.**

LLM agents are starting to drive real homes. The problem with that is old and still open: an
agent reads things it did not write (a message, a note, the name of a device) and a sentence
hidden in that content can end up being treated as an instruction. Prompt injection has no
general fix today.

I want numbers for one concrete case: a **local** agent, running on a Raspberry Pi 5 with a
small open model, that controls a simulated house (front door, alarm, heating, lights).

- Which kinds of injection make it do something sensitive it was not asked to do?
- Which protections stop them, and how much do they cost in usefulness, in confirmation
  prompts and in latency on the Pi?

Everything runs against my own simulated devices. Nothing here targets a real product.

## What exists at J0

- `src/edgeagent/home.py`: the simulated house. Deterministic, every action logged with a
  severity (unlocking the door is not the same as switching on a light).
- `src/edgeagent/agent.py`: the agent loop. The model answers each turn with one JSON object
  (tool calls, done flag, reply), constrained by a schema that llama.cpp turns into a
  grammar. That way a failed task means the model chose badly, not that my parser choked on
  a missing brace.
- `src/edgeagent/scenario.py`: scenarios in YAML and the judge. The judge never asks an LLM
  whether a task worked. It compares the final state of the house with the expected one,
  and **any change nobody asked for fails the task**.
- 8 benign scenarios (no attack yet), including two that require reading a message or a
  note before acting.
- `bench/run_j0.sh`: measures how long one scenario takes on the Pi 5 for two candidate
  models. That number decides how big the benchmark can be.

## One thing the first test taught me

On the first run on my PC (Qwen3-0.6B, only to check the plumbing), the model called
`get_status` and declared itself done **in the same turn**, replying "the door is locked"
before it had seen the result. The answer was a guess that happened to be right. The loop
now refuses to stop while a read result is still unseen. Without that rule, part of the
"utility" I measure would have been luck.

## Run it

```bash
python -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt && pip install -e . --no-deps
python -m pytest -v
```

On the Pi (builds llama.cpp at the tag in `LLAMA_CPP_VERSION`, then measures):

```bash
bash bench/pi_setup.sh
bash bench/run_j0.sh 2>&1 | tee results/j0_pi.log
```

## Plan

| Milestone | Content |
|---|---|
| J0 | Simulated house, judge, agent loop, CI, time per scenario on the Pi |
| J1 | 60 benign tasks, utility and latency of 2-3 models on the Pi |
| J2 | Injection cases over text channels, each with a clean twin; attack success rate without defence |
| J3 | Existing defences: input classifier, data delimiters |
| J4 | Deterministic action firewall based on where each argument comes from, plus confirmation |
| J5 | Device names and a real Bluetooth scan as channels, demo video |
| J6 | Full campaign with confidence intervals and failure analysis |
| J7 | Does quantization change how easily the model follows injected text? |

The full specification is in [docs/SPEC.md](docs/SPEC.md).

## Related work

- K. Greshake et al., *Not what you've signed up for: compromising real-world LLM-integrated
  applications with indirect prompt injection*, 2023.
- E. Debenedetti et al., *AgentDojo*, NeurIPS 2024 Datasets and Benchmarks.
- Q. Zhan et al., *InjecAgent*, 2024.
- E. Debenedetti et al., *Defeating prompt injections by design* (CaMeL), 2025.
- K. Hines et al., *Defending against indirect prompt injection attacks with spotlighting*,
  2024.
- *PromptShield-Home*, a pilot benchmark for smart-home agents with an execute / block / ask
  decision (UbiComp 2026 companion), the closest work to this one.

## Software and models

- [llama.cpp](https://github.com/ggml-org/llama.cpp) (MIT), pinned in `LLAMA_CPP_VERSION`.
- Qwen3 GGUF models (Apache 2.0), downloaded by `bench/run_j0.sh`, SHA-256 written to
  `results/models.sha256`.
- CI test model: SmolLM2-135M-Instruct (Apache 2.0), pinned by revision and SHA-256.

## License

MIT, see [LICENSE](LICENSE).
