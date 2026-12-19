"""Fixtures for end-to-end tests where Git runs DiffSage's hooks as their own process."""

from pathlib import Path

import pytest


@pytest.fixture
def separate_home(tmp_path, monkeypatch) -> None:
    """The hooks run DiffSage as its own process: keep its config and logs in tmp_path."""

    for variable in ("HOME", "USERPROFILE", "APPDATA", "LOCALAPPDATA"):
        monkeypatch.setenv(variable, str(tmp_path / "home"))


FAKE_AI = '''\
"""Loaded by Python at startup (PYTHONPATH): the hook's DiffSage process gets a fake AI."""

import os

from diffsage.models.provider import ProviderResponse
from diffsage.services import ai_service


class _Provider:
    def generate(self, request):
        with open(os.environ["FAKE_AI_CALLS"], "a", encoding="utf-8") as calls:
            calls.write("call\\n")

        return ProviderResponse(
            content=os.environ["FAKE_AI_REPLY"], provider="fake", model=request.model,
            input_tokens=0, output_tokens=0, finish_reason="STOP", latency_ms=0,
        )


ai_service.create_provider = lambda _settings, _credential: _Provider()
'''


@pytest.fixture
def editor_sees(tmp_path, monkeypatch) -> Path:
    """GIT_EDITOR copies what the editor would show into the returned file."""

    seen = tmp_path / "editor-saw.txt"
    editor = tmp_path / "editor.sh"
    editor.write_text(f'#!/bin/sh\ncp "$1" "{seen}"\n')
    editor.chmod(0o755)
    monkeypatch.setenv("GIT_EDITOR", str(editor))
    return seen


@pytest.fixture
def hook_process_ai(tmp_path, monkeypatch) -> Path:
    """A fake AI for DiffSage processes started by Git. Returns the file that gets one
    line per AI call, to show whether the hook asked the AI at all."""

    site = tmp_path / "fake-ai"
    site.mkdir()
    (site / "sitecustomize.py").write_text(FAKE_AI)
    calls = tmp_path / "ai-calls.txt"
    calls.touch()
    monkeypatch.setenv("PYTHONPATH", str(site))
    monkeypatch.setenv("DIFFSAGE_API_KEY", "test-key")
    monkeypatch.setenv("FAKE_AI_REPLY", "fix(cart): round totals to two decimal places")
    monkeypatch.setenv("FAKE_AI_CALLS", str(calls))
    return calls
