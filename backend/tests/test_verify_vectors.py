"""The shared credential vectors (verify-cli/tests/vectors) must verify the same way in Python
as in the Rust `sevasetu-verify` CLI. Regenerate with: uv run python scripts/make_verify_vectors.py"""

import json
from pathlib import Path

import pytest

from sevasetu.engines.ledger import verify_credential

VEC = Path(__file__).resolve().parents[2] / "verify-cli" / "tests" / "vectors"
EXPECTED = json.loads((VEC / "expected.json").read_text())
KEY = (VEC / "issuer_key.txt").read_text().strip()


@pytest.mark.parametrize("name,ok", EXPECTED.items())
def test_vector_verifies_as_expected(name, ok):
    doc = json.loads((VEC / f"{name}.json").read_text(encoding="utf-8"))
    assert verify_credential(doc, KEY) is ok


def test_wrong_key_fails():
    doc = json.loads((VEC / "valid.json").read_text(encoding="utf-8"))
    assert verify_credential(doc, "11qYAYKxCrfVS_7TyWQHOg7hcvPapiMlrwIaaPcHURo") is False
