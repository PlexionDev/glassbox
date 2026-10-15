"""The machine-readable data catalog (data-catalog/*.json) is valid and safe to publish.

- Every row validates against data-catalog/catalog.schema.json (a small
  standard-library validator covering the keywords the schema uses).
- Each file is at most 1 MB.
- No personal data: no email addresses, phone numbers or street addresses in
  any value, and no sample records — the catalog describes datasets
  (metadata only); "has_pii: yes" flags a SOURCE that holds personal data.
Strategy wording is checked by the Rules Gate (R13), which scans these files.
"""

import json
import re
from pathlib import Path

import pytest

CATALOG = Path("data-catalog")
SCHEMA = json.loads((CATALOG / "catalog.schema.json").read_text())
MAX_BYTES = 1_000_000


def validate(row: dict, schema: dict) -> list[str]:
    errors = []
    if schema.get("type") == "object" and not isinstance(row, dict):
        return ["not an object"]
    for key in schema.get("required", []):
        if key not in row:
            errors.append(f"missing '{key}'")
    props = schema.get("properties", {})
    if schema.get("additionalProperties") is False:
        errors += [f"unexpected '{k}'" for k in row if k not in props]
    for key, rule in props.items():
        if key not in row:
            continue
        value = row[key]
        if "enum" in rule and value not in rule["enum"]:
            errors.append(f"{key}={value!r} not in {rule['enum']}")
            continue
        if rule.get("type") == "string" and not isinstance(value, str):
            errors.append(f"{key} is not a string")
            continue
        if len(value) < rule.get("minLength", 0):
            errors.append(f"{key} is empty")
        if "pattern" in rule and not re.search(rule["pattern"], value):
            errors.append(f"{key}={value!r} does not match {rule['pattern']}")
    return errors


def load(name: str) -> list[dict]:
    return json.loads((CATALOG / name).read_text())


@pytest.mark.parametrize("name,schema", [("catalog.json", SCHEMA), ("coverage-matrix.json", SCHEMA["$defs"]["coverageRow"])])
def test_rows_match_schema(name, schema):
    rows = load(name)
    assert isinstance(rows, list) and rows
    problems = [(i, e) for i, row in enumerate(rows) for e in validate(row, schema)]
    assert not problems, problems[:10]


def test_validator_rejects_bad_rows():
    good = load("catalog.json")[0]
    assert validate(good, SCHEMA) == []
    assert validate({**good, "has_pii": "maybe"}, SCHEMA)
    assert validate({**good, "extra": "x"}, SCHEMA)
    assert validate({k: v for k, v in good.items() if k != "license"}, SCHEMA)
    assert validate({**good, "checked_at": "yesterday"}, SCHEMA)


def test_files_are_small():
    for f in CATALOG.glob("*.json"):
        assert f.stat().st_size <= MAX_BYTES, f


def test_ids_unique_and_matrix_covers_50_states_and_dc():
    ids = [r["id"] for r in load("catalog.json")]
    assert len(ids) == len(set(ids))
    states = {r["state"] for r in load("coverage-matrix.json")}
    assert len(states) == 51 and "DC" in states and "PA" in states and "RI" in states


EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
PHONE = re.compile(r"(?<![\d.])\(?\b[2-9]\d{2}\)?[-. ][2-9]\d{2}[-. ]\d{4}\b(?![\d.])")
STREET = re.compile(r"\b\d{1,6}\s+(?:[A-Z][a-z]+\s){1,3}(?:St|Street|Ave|Avenue|Rd|Road|Blvd|Lane|Ln|Dr|Drive|Ct|Court)\b\.?")


@pytest.mark.parametrize("name", ["catalog.json", "coverage-matrix.json"])
def test_no_personal_data(name):
    for i, row in enumerate(load(name)):
        for key, value in row.items():
            assert not EMAIL.search(value), (name, i, key, "email")
            assert not PHONE.search(value), (name, i, key, "phone")
            assert not STREET.search(value), (name, i, key, "street address")
