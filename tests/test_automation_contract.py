"""docs/automation.md is a contract for hooks, scripts and CI: every documented --json field
must be in the real output, and every field in the output must be documented."""

import json
import re
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

from diffsage.cli import app
from diffsage.exit_codes import ExitCode
from tests.helpers import run_git

DOC = Path(__file__).parent.parent / "docs" / "automation.md"
runner = CliRunner()

DRAFT = {
    **dict.fromkeys(["title", "summary", "why"], "Add greeting"),
    **dict.fromkeys(["changes", "testing", "risks", "reviewer_focus", "breaking_changes"], []),
}


def documented_fields() -> dict[str, set[str]]:
    """Field paths in each `<!-- schema: id -->` section's table."""

    text = DOC.read_text(encoding="utf-8")
    sections: dict[str, set[str]] = {}

    for match in re.finditer(r"<!-- schema: ([\w-]+) -->(.*?)(?=\n##|\Z)", text, re.S):
        sections[match.group(1)] = set(re.findall(r"^\| `([^`]+)` \|", match.group(2), re.M))

    return sections


def field_paths(document: dict[str, Any], prefix: str = "") -> set[str]:
    """`message.header` for nested objects, `checks[].status` for lists of objects."""

    paths = set()

    for key, value in document.items():
        path = f"{prefix}{key}"
        paths.add(path)

        if isinstance(value, dict):
            paths |= field_paths(value, f"{path}.")
        elif isinstance(value, list) and value and isinstance(value[0], dict):
            paths |= field_paths(value[0], f"{path}[].")

    return paths


def stdout_json(args: list[str], **kwargs: Any) -> dict[str, Any]:
    result = runner.invoke(app, args, **kwargs)
    return json.loads(result.stdout)


@pytest.fixture
def real_outputs(git_repo, git_remote, isolated_env, fake_provider, fake_gh, tmp_path):  # noqa: ARG001
    """One real --json document for every documented section."""

    outputs: dict[str, dict[str, Any]] = {}

    isolated_env.config_dir.mkdir(parents=True, exist_ok=True)
    (isolated_env.config_dir / "config.toml").write_text('[ai]\nmodel = "gemini-pro"\n')

    (git_repo / "a.py").write_text("print('a')\n")
    run_git(["add", "a.py"], git_repo)
    fake_provider.queue("feat(cli): add a\n\nPrints a.")
    outputs["commit"] = stdout_json(["commit", "--dry-run", "--json"])

    message = tmp_path / "MSG"
    message.write_text("fix: correct typo\n")
    outputs["commit-check"] = stdout_json(["commit", "--check", str(message), "--json"])

    run_git(["switch", "-c", "feature/a"], git_repo)
    run_git(["commit", "-m", "feat: add a"], git_repo)
    run_git(["push", "-u", "origin", "feature/a"], git_repo)
    fake_provider.queue(json.dumps(DRAFT))
    outputs["pr"] = stdout_json(["pr", "--dry-run", "--json"])

    run_git(["commit", "--allow-empty", "-m", "fixed stuff"], git_repo)
    outputs["check-commits"] = stdout_json(["check-commits", "main..HEAD", "--json"])

    outputs["config-list"] = stdout_json(["config", "list", "--json"])
    outputs["config-list-file"] = stdout_json(["config", "list", "--global", "--json"])
    outputs["config-get"] = stdout_json(["config", "get", "model", "--json"])
    outputs["config-get-file"] = stdout_json(["config", "get", "model", "--global", "--json"])
    outputs["auth-list"] = stdout_json(["auth", "list", "--json"])
    outputs["doctor"] = stdout_json(["doctor", "--json"])
    outputs["error"] = stdout_json(["config", "get", "colour", "--json"])

    return outputs


def test_every_documented_command_has_a_real_output(real_outputs) -> None:
    assert set(documented_fields()) == set(real_outputs)


def test_documented_fields_match_the_real_output_exactly(real_outputs) -> None:
    documented = documented_fields()

    for section, document in real_outputs.items():
        actual = field_paths(document)

        assert actual - documented[section] == set(), f"{section}: undocumented fields"
        assert documented[section] - actual == set(), f"{section}: documented but missing"


def test_documented_error_kinds_are_the_exit_code_names() -> None:
    text = DOC.read_text(encoding="utf-8")
    listed = re.search(r"<!-- kinds -->(.*?)<!-- /kinds -->", text, re.S).group(1)

    kinds = re.findall(r"`(\w+)`", listed)

    assert kinds == [code.name.lower() for code in ExitCode if code is not ExitCode.OK]


def test_documented_exit_codes_match_the_program() -> None:
    section = DOC.read_text(encoding="utf-8").split("## Exit Codes", 1)[1].split("\n## ", 1)[0]
    rows = re.findall(r"^\| (\d+) \| `(\w+)` \|", section, re.M)

    assert [(int(code), name) for code, name in rows] == [
        (int(code), code.name.lower()) for code in ExitCode
    ]
