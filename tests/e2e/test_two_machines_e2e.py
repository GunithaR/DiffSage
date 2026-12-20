"""Branch 12's "Done when": two machines with different user configs produce and accept
the same commit format in one repository.

Each machine is its own DiffSage process with its own home folder, so its own global
config file, run against the same repository."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

TEAM_RULES = """\
[commit]
types = ["feat", "fix", "docs"]
scopes = ["cart", "api"]
max_subject_length = 50
ticket_pattern = "SHOP-[0-9]+"
ticket_required = true
"""

# Two people with opposite personal rules and settings.
MACHINE_CONFIGS = {
    "loose": (
        '[ai]\nmodel = "personal-model"\n\n'
        "[commit]\nmax_subject_length = 200\nbody_required = false\nallow_breaking = true\n"
    ),
    "strict": (
        "[commit]\nscope_required = true\nbody_required = true\n"
        "allow_breaking = false\nbreaking_needs_footer = true\n"
    ),
}

MESSAGES = [
    "fix(cart): round totals SHOP-42\n",
    "fix(cart): round totals SHOP-42\n\n- Use cents.\n",
    "feat!: drop v1 SHOP-7\n",
    "fix(ui): round totals SHOP-42\n",
    "chore(cart): tidy SHOP-42\n",
    "fix(cart): round every total in the cart to two decimals SHOP-42\n",
    "fix(cart): round totals\n",
    "fix: round totals SHOP-42\n",
]

# What each machine's draft is asked for, and what it checks.
PROBE = """
import json, sys
from diffsage.config.policy import load_commit_policy
from diffsage.models.git import CommitContext
from diffsage.parsers.commit_message_parser import check_commit_message
from diffsage.exceptions import CommitMessageCheckError
from diffsage.services.prompt_service import PromptService

policy = load_commit_policy()
prompt = PromptService().build_commit_prompt(
    CommitContext(branch="feature/SHOP-42-cart", staged_diff="+x", recent_commits=[]),
    policy=policy,
    ticket="SHOP-42",
)
verdicts = []
for text in json.loads(sys.argv[1]):
    try:
        check_commit_message(text, policy)
        verdicts.append("accepted")
    except CommitMessageCheckError as error:
        verdicts.append(error.message)
print(json.dumps({"prompt_rules": prompt.split("Repository Rules", 1)[-1].split("Branch:")[0],
                  "verdicts": verdicts}))
"""


def machine(home: Path, repo: Path, config: str) -> dict:
    environment = {
        key: value
        for key, value in os.environ.items()
        if not key.startswith("DIFFSAGE_") and key != "XDG_CONFIG_HOME"
    }
    for variable in ("HOME", "USERPROFILE", "APPDATA", "LOCALAPPDATA"):
        environment[variable] = str(home)

    def python(*args: str) -> str:
        result = subprocess.run(
            [sys.executable, *args],
            cwd=repo,
            env=environment,
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=True,
        )
        return result.stdout

    global_file = Path(
        python(
            "-c", "from diffsage.config.paths import get_global_config_path as g; print(g())"
        ).strip()
    )
    global_file.parent.mkdir(parents=True, exist_ok=True)
    global_file.write_text(config)

    return json.loads(python("-c", PROBE, json.dumps(MESSAGES)))


@pytest.mark.parametrize(
    "team_files",
    [
        {".diffsage.toml": TEAM_RULES},
        {
            ".commitlintrc.json": json.dumps(
                {
                    "rules": {
                        "type-enum": [2, "always", ["feat", "fix", "docs"]],
                        "scope-enum": [2, "always", ["cart", "api"]],
                        "header-max-length": [2, "always", 50],
                    }
                }
            ),
            ".diffsage.toml": '[commit]\nticket_pattern = "SHOP-[0-9]+"\nticket_required = true\n',
        },
    ],
    ids=["diffsage-toml", "commitlint"],
)
def test_two_machines_draft_and_accept_the_same_format(git_repo, tmp_path, team_files) -> None:
    for name, content in team_files.items():
        (git_repo / name).write_text(content)

    loose, strict = (
        machine(tmp_path / f"home-{name}", git_repo, config)
        for name, config in MACHINE_CONFIGS.items()
    )

    assert loose["verdicts"] == strict["verdicts"]
    assert loose["prompt_rules"] == strict["prompt_rules"]
    # And the team's rules really are in force on both.
    assert loose["verdicts"][0] == "accepted"
    assert loose["verdicts"].count("accepted") < len(MESSAGES)
