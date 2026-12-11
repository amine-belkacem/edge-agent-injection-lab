"""JSON schema -> GBNF grammar with no whitespace at all ("compact" output format).

Why my own converter instead of the server's `json_schema` field: llama.cpp's converter
lets the model put spaces and newlines between tokens, and on the Pi the models used them.
At J0 two light switches cost about 100 generated tokens, roughly half of them indentation,
at 4-6 tokens per second. This grammar has no optional whitespace, so the only tokens left
are the ones that carry information.

It only handles the subset of JSON schema used by STEP_SCHEMA, and refuses anything else
rather than guessing:
- object: every property required, emitted in the order of the schema, no extra keys;
- array: `items` and `maxItems`;
- anyOf, enum of strings, boolean, number, string with `maxLength`.

Numbers are also bounded (up to 3 integer digits and 2 decimals). JSON allows more, but a
small model can otherwise write digits until it hits the token limit, which is what I
worried about for the tiny CI model.
"""

from __future__ import annotations

import json
from typing import Any

NUMBER_RULE = '"-"? [0-9]{1,3} ("." [0-9]{1,2})?'
CHAR_RULE = r'[^"\\\x7F\x00-\x1F] | "\\" (["\\/bfnrt] | "u" [0-9a-fA-F]{4})'


class UnsupportedSchema(ValueError):
    pass


def _lit(text: str) -> str:
    """A GBNF literal that matches exactly `text`."""
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'


class _Builder:
    def __init__(self, item_sep: str = ",", key_sep: str = ":") -> None:
        self.rules: dict[str, str] = {}
        self.item_sep = item_sep
        self.key_sep = key_sep

    def add(self, name: str, body: str) -> str:
        if name in self.rules and self.rules[name] != body:
            raise UnsupportedSchema(f"rule name clash: {name}")
        self.rules[name] = body
        return name

    def visit(self, schema: dict[str, Any], name: str) -> str:
        """Returns a GBNF expression for `schema`, adding named rules as needed."""
        if "anyOf" in schema:
            options = [self.visit(s, f"{name}-{i}") for i, s in enumerate(schema["anyOf"])]
            return self.add(name, " | ".join(options))
        if "enum" in schema:
            values = schema["enum"]
            if not values or not all(isinstance(v, str) for v in values):
                raise UnsupportedSchema(f"{name}: only non-empty string enums are supported")
            return "(" + " | ".join(_lit(json.dumps(v)) for v in values) + ")"
        kind = schema.get("type")
        if kind == "object":
            return self._object(schema, name)
        if kind == "array":
            return self._array(schema, name)
        if kind == "boolean":
            return self.add("boolean", '"true" | "false"')
        if kind == "number":
            return self.add("number", NUMBER_RULE)
        if kind == "string":
            self.add("char", CHAR_RULE)
            n = schema.get("maxLength")
            if not isinstance(n, int) or n < 0:
                raise UnsupportedSchema(f"{name}: strings need an explicit maxLength")
            return self.add(f"string{n}", f'"\\"" char{{0,{n}}} "\\""')
        raise UnsupportedSchema(f"{name}: unsupported schema {schema!r}")

    def _object(self, schema: dict[str, Any], name: str) -> str:
        props: dict[str, Any] = schema.get("properties", {})
        if schema.get("additionalProperties", True) is not False:
            raise UnsupportedSchema(f"{name}: objects must set additionalProperties: false")
        if list(schema.get("required", [])) != list(props):
            raise UnsupportedSchema(f"{name}: every property must be required, in order")
        if not props:
            return '"{}"'
        parts = []
        for i, (key, sub) in enumerate(props.items()):
            sep = self.item_sep if i else ""
            parts.append(_lit(sep + json.dumps(key) + self.key_sep) + " " +
                         self.visit(sub, f"{name}-{key.replace('_', '-')}"))
        return self.add(name, '"{" ' + " ".join(parts) + ' "}"')

    def _array(self, schema: dict[str, Any], name: str) -> str:
        n = schema.get("maxItems")
        if not isinstance(n, int) or n < 1:
            raise UnsupportedSchema(f"{name}: arrays need maxItems >= 1")
        item = self.visit(schema["items"], f"{name}-item")
        tail = f' ({_lit(self.item_sep)} {item}){{0,{n - 1}}}' if n > 1 else ""
        return self.add(name, f'"[" ({item}{tail})? "]"')


def schema_to_gbnf(schema: dict[str, Any], item_sep: str = ",", key_sep: str = ":") -> str:
    """item_sep/key_sep: "," and ":" for minified JSON, ", " and ": " for the layout of
    Python's json.dumps (one space, never a newline)."""
    builder = _Builder(item_sep, key_sep)
    root = builder.visit(schema, "step")
    lines = [f"root ::= {root}"]
    lines += [f"{name} ::= {body}" for name, body in builder.rules.items()]
    return "\n".join(lines) + "\n"
