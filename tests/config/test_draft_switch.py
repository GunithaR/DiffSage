"""Turning the hook's AI draft off: off anywhere wins, and nothing turns it back on."""

import pytest

from diffsage.config.draft import draft_switch
from diffsage.config.loader import load_settings
from diffsage.config.paths import display_path, get_global_config_path
from diffsage.exceptions import ConfigError


@pytest.fixture
def global_file():
    path = get_global_config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


@pytest.fixture
def repo_file(git_repo):
    return git_repo / ".diffsage.toml"


@pytest.mark.usefixtures("git_repo")
def test_on_by_default() -> None:
    switch = draft_switch()

    assert (switch.enabled, switch.source) == (True, "default")


def test_off_for_one_person(global_file) -> None:
    global_file.write_text("[hooks]\ndraft = false\n")

    switch = draft_switch()

    assert (switch.enabled, switch.source) == (False, display_path(global_file))


def test_off_for_the_whole_repository(repo_file) -> None:
    repo_file.write_text("[hooks]\ndraft = false\n")

    assert (draft_switch().enabled, draft_switch().source) == (False, ".diffsage.toml")


def test_a_repository_cannot_turn_it_back_on_for_a_person(global_file, repo_file) -> None:
    global_file.write_text("[hooks]\ndraft = false\n")
    repo_file.write_text("[hooks]\ndraft = true\n")

    assert draft_switch().enabled is False


def test_a_person_cannot_turn_it_back_on_in_a_repository(global_file, repo_file) -> None:
    global_file.write_text("[hooks]\ndraft = true\n")
    repo_file.write_text("[hooks]\ndraft = false\n")

    assert (draft_switch().enabled, draft_switch().source) == (False, ".diffsage.toml")


@pytest.mark.parametrize("value", ["off", "OFF", "false", "0", "no"])
@pytest.mark.usefixtures("git_repo")
def test_off_for_one_commit(monkeypatch, value) -> None:
    monkeypatch.setenv("DIFFSAGE_DRAFT", value)

    assert (draft_switch().enabled, draft_switch().source) == (False, "DIFFSAGE_DRAFT")


def test_the_variable_cannot_turn_it_back_on(repo_file, monkeypatch) -> None:
    repo_file.write_text("[hooks]\ndraft = false\n")
    monkeypatch.setenv("DIFFSAGE_DRAFT", "on")

    assert (draft_switch().enabled, draft_switch().source) == (False, ".diffsage.toml")


@pytest.mark.usefixtures("git_repo")
def test_an_unknown_value_is_an_error(monkeypatch) -> None:
    monkeypatch.setenv("DIFFSAGE_DRAFT", "of")

    with pytest.raises(ConfigError, match="DIFFSAGE_DRAFT: use off to turn the draft off"):
        draft_switch()


def test_draft_must_be_true_or_false(repo_file) -> None:
    repo_file.write_text('[hooks]\ndraft = "off"\n')

    with pytest.raises(ConfigError, match="hooks.draft: Input should be a valid boolean"):
        draft_switch()


def test_settings_load_with_a_hooks_section(repo_file) -> None:
    repo_file.write_text('[ai]\nmodel = "m"\n\n[hooks]\ndraft = false\n')

    assert load_settings().ai_model == "m"
