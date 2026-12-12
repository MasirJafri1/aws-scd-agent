"""Opt-in live AWS Bedrock integration test (run with `pytest -m live`)."""

from __future__ import annotations

import pytest

from scripts.smoke_bedrock import main as smoke_main


@pytest.mark.live
def test_live_bedrock_smoke() -> None:
    rc = smoke_main()
    assert rc == 0, f"Live Bedrock smoke test failed or blocked with exit code {rc}"
