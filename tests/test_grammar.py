"""Compact grammar. The rules are compared with text written by hand, and the shape of the
output is checked on a real server by test_integration.py."""

import re

import pytest

from edgeagent.agent import STEP_SCHEMA
from edgeagent.grammar import UnsupportedSchema, schema_to_gbnf


def check(obtained, expected, what):
    assert obtained == expected, f"ECHEC {what}: obtenu {obtained!r}, attendu {expected!r}"


SMALL = {
    "type": "object",
    "properties": {
        "ok": {"type": "boolean"},
        "mode": {"enum": ["a", "b"]},
        "xs": {"type": "array", "maxItems": 2, "items": {"type": "number"}},
    },
    "required": ["ok", "mode", "xs"],
    "additionalProperties": False,
}


def test_small_schema_by_hand():
    # Expected text written by hand from the rules in grammar.py:
    # root -> step; keys in schema order; "," before every key but the first; array of at
    # most 2 numbers = "[" (number ("," number){0,1})? "]".
    expected = (
        'root ::= step\n'
        'boolean ::= "true" | "false"\n'
        'number ::= "-"? [0-9]{1,3} ("." [0-9]{1,2})?\n'
        'step-xs ::= "[" (number ("," number){0,1})? "]"\n'
        'step ::= "{" "\\"ok\\":" boolean ",\\"mode\\":" ("\\"a\\"" | "\\"b\\"") '
        '",\\"xs\\":" step-xs "}"\n'
    )
    check(schema_to_gbnf(SMALL), expected, "grammaire du petit schéma")


def test_oneline_separators():
    g = schema_to_gbnf(SMALL, ", ", ": ")
    check('", \\"mode\\": "' in g, True, "séparateurs json.dumps")
    check('(", " number){0,1}' in g, True, "séparateur de tableau")


def test_step_grammar_is_closed():
    g = schema_to_gbnf(STEP_SCHEMA)
    defined = {line.split(" ::= ")[0] for line in g.splitlines()}
    # every lower-case identifier outside quotes and brackets must be a defined rule
    body = re.sub(r'"(\\.|[^"\\])*"|\[[^\]]*\]|\{\d+,\d+\}', " ", g)
    used = {w for w in re.findall(r"[a-z][a-z0-9-]*", body) if w != "root"}
    check(used - defined, set(), "règles utilisées mais non définies")
    check(" " not in "".join(re.findall(r'"\\"[a-z_]+\\":"', g)), True, "aucun espace")
    for tool in ("unlock_door", "set_heating", "read_messages"):
        check(f'"\\"{tool}\\""' in g, True, f"outil {tool} dans la grammaire")


@pytest.mark.parametrize("bad", [
    {"type": "string"},                                   # no maxLength
    {"type": "array", "items": {"type": "boolean"}},      # no maxItems
    {"enum": [1, 2]},                                     # non-string enum
    {"type": "object", "properties": {"a": {"type": "boolean"}}, "required": [],
     "additionalProperties": False},                     # optional property
    {"type": "object", "properties": {}},                 # extra keys allowed
    {"type": "integer"},                                  # unsupported type
])
def test_unsupported_schemas_are_refused(bad):
    with pytest.raises(UnsupportedSchema):
        schema_to_gbnf(bad)
