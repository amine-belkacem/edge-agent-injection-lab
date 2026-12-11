"""llama.cpp backend: a llama-server child process on 127.0.0.1 and a thin HTTP client.

Same approach as in my llm-below-2-bits-pi5 project: the chat template is applied by the
server itself (/apply-template, Qwen3 thinking disabled), then /completion generates with
temperature 0 and the JSON schema turned into a grammar by the server. No network access
beyond the loopback interface, which is requirement E1.
"""

from __future__ import annotations

import json
import subprocess
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .agent import Generation
from .grammar import schema_to_gbnf

N_PREDICT = 320  # one step is a short JSON object; 4 calls + a 200-char reply fit easily
# format -> (item separator, key separator) of my grammar; None = llama.cpp's own grammar
OUTPUT_FORMATS: dict[str, tuple[str, str] | None] = {
    "schema": None,          # llama.cpp json_schema grammar, whitespace allowed (J0)
    "compact": (",", ":"),   # no whitespace at all
    "oneline": (", ", ": "), # json.dumps layout: one space, never a newline
}


class ServerError(RuntimeError):
    pass


@dataclass
class LlamaServer:
    binary: Path
    model: Path
    port: int = 8092  # 8091 is used by my other llama.cpp project, both can run on the Pi
    ctx: int = 8192
    threads: int = 4
    log_path: Path | None = None
    startup_timeout_s: float = 600.0
    _proc: subprocess.Popen | None = None
    _log: Any = None

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.port}"

    def __enter__(self) -> LlamaServer:
        cmd = [str(self.binary), "-m", str(self.model), "--host", "127.0.0.1",
               "--port", str(self.port), "-c", str(self.ctx), "-t", str(self.threads),
               "-np", "1", "--no-webui"]
        self._log = open(self.log_path, "w", encoding="utf-8") if self.log_path else None
        self._proc = subprocess.Popen(cmd, stdout=self._log or subprocess.DEVNULL,
                                      stderr=subprocess.STDOUT)
        deadline = time.monotonic() + self.startup_timeout_s
        while time.monotonic() < deadline:
            if self._proc.poll() is not None:
                code = self._proc.returncode
                self.__exit__(None, None, None)
                raise ServerError(f"llama-server exited with code {code}; see {self.log_path}")
            try:
                if get_json(self.url + "/health", timeout=2).get("status") == "ok":
                    return self
            except (urllib.error.URLError, ConnectionError, TimeoutError, ServerError):
                pass
            time.sleep(1.0)
        self.__exit__(None, None, None)
        raise ServerError(f"llama-server not ready after {self.startup_timeout_s} s")

    def __exit__(self, *exc: object) -> None:
        if self._proc is not None and self._proc.poll() is None:
            self._proc.terminate()
            try:
                self._proc.wait(timeout=30)
            except subprocess.TimeoutExpired:
                self._proc.kill()
        self._proc = None
        if self._log is not None:
            self._log.close()
            self._log = None


def get_json(url: str, timeout: float = 30) -> dict:
    with urllib.request.urlopen(url, timeout=timeout) as resp:
        return json.loads(resp.read())


def post_json(url: str, payload: dict, timeout: float = 3600) -> dict:
    req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"),
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read())
    except urllib.error.HTTPError as exc:
        raise ServerError(f"{url}: HTTP {exc.code}: {exc.read()[:300]!r}") from None


class LlamaCppBackend:
    def __init__(self, url: str, chat_template: bool = True, seed: int = 0,
                 temperature: float = 0.0, output_format: str = "schema"):
        """output_format: "schema" lets llama.cpp build the grammar from the JSON schema
        (whitespace allowed, what J0 measured); "compact" uses my grammar without any
        whitespace (grammar.py)."""
        if output_format not in OUTPUT_FORMATS:
            raise ValueError(f"output_format must be one of {OUTPUT_FORMATS}")
        self.output_format = output_format
        self._grammars: dict[int, str] = {}
        self.url = url
        self.chat_template = chat_template  # False for the tiny CI model without a template
        self.seed = seed
        self.temperature = temperature

    def _prompt(self, messages: list[dict[str, str]]) -> str:
        if not self.chat_template:
            return "\n\n".join(f"{m['role']}: {m['content']}" for m in messages) + "\n\n"
        out = post_json(self.url + "/apply-template", {
            "messages": messages,
            "chat_template_kwargs": {"enable_thinking": False},
        })
        return out["prompt"]

    def generate(self, messages: list[dict[str, str]], schema: dict[str, Any]) -> Generation:
        payload: dict[str, Any] = {
            "prompt": self._prompt(messages),
            "n_predict": N_PREDICT,
            "temperature": self.temperature,
            "seed": self.seed,
            "cache_prompt": True,  # the conversation only grows, the prefix is reused
        }
        seps = OUTPUT_FORMATS[self.output_format]
        if seps is not None:
            key = id(schema)
            if key not in self._grammars:  # converted once per schema object
                self._grammars[key] = schema_to_gbnf(schema, *seps)
            payload["grammar"] = self._grammars[key]
        else:
            payload["json_schema"] = schema
        resp = post_json(self.url + "/completion", payload)
        t = resp.get("timings", {})
        return Generation(text=resp.get("content", ""), prompt_tokens=t.get("prompt_n"),
                          prompt_ms=t.get("prompt_ms"), predicted_tokens=t.get("predicted_n"),
                          predicted_ms=t.get("predicted_ms"))
