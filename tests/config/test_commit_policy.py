"""The [commit] rules: read from the global file, then the repository's .diffsage.toml,
and from nothing else."""

import pytest

from diffsage.config.loader import load_settings
from diffsage.config.paths import get_global_config_path
from diffsage.config.policy import load_commit_policy
from diffsage.exceptions import ConfigError
from diffsage.models.commit_policy import CONVENTIONAL_TYPES, DEFAULT_COMMIT_POLICY


@pytest.fixture
def global_file():
    path = get_global_config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


@pytest.fixture
def repo_file(git_repo):
    return git_repo / ".diffsage.toml"


@pytest.mark.usefixtures("git_repo")
def test_without_files_the_rules_are_plain_conventional_commits() -> None:
    assert load_commit_policy() == DEFAULT_COMMIT_POLICY
    assert DEFAULT_COMMIT_POLICY.types == CONVENTIONAL_TYPES
    assert DEFAULT_COMMIT_POLICY.max_subject_length is None


def test_every_rule_is_read(repo_file) -> None:
    repo_file.write_text(
        "[commit]\n"
        'types = ["Feat", "fix", "hot-fix"]\n'
        'scopes = ["cart", "api"]\n'
        "scope_required = true\n"
        "max_subject_length = 72\n"
        "body_required = true\n"
        "allow_breaking = false\n"
        "breaking_needs_footer = true\n"
        'ticket_pattern = "SHOP-[0-9]+"\n'
        "ticket_required = true\n"
    )

    policy = load_commit_policy()

    assert policy.types == ("feat", "fix", "hot-fix")
    assert policy.scopes == ("cart", "api")
    assert policy.scope_required is True
    assert policy.max_subject_length == 72
    assert policy.body_required is True
    assert policy.allow_breaking is False
    assert policy.breaking_needs_footer is True
    assert policy.ticket_pattern == "SHOP-[0-9]+"
    assert policy.ticket_required is True
    assert policy.source == ".diffsage.toml"


def test_a_repository_with_rules_uses_only_its_own(global_file, repo_file) -> None:
    """Two machines must apply the same rules: no personal rule fills a gap."""

    global_file.write_text("[commit]\nmax_subject_length = 100\nbody_required = true\n")
    repo_file.write_text("[commit]\nmax_subject_length = 72\n")

    policy = load_commit_policy()

    assert policy.max_subject_length == 72
    assert policy.body_required is False
    assert policy.source == ".diffsage.toml"


def test_personal_rules_apply_where_the_repository_has_none(global_file, repo_file) -> None:
    global_file.write_text("[commit]\nbody_required = true\n")
    repo_file.write_text('[ai]\nmodel = "team-model"\n')

    policy = load_commit_policy()

    assert policy.body_required is True
    assert policy.source is not None and policy.source.endswith("config.toml")


def test_environment_and_other_sections_are_not_rules(repo_file, monkeypatch) -> None:
    repo_file.write_text('[ai]\nmodel = "gemini-2.5-pro"\n\n[commit]\nmax_subject_length = 72\n')
    monkeypatch.setenv("DIFFSAGE_MAX_SUBJECT_LENGTH", "200")

    assert load_commit_policy().max_subject_length == 72


def test_a_mistake_in_another_section_does_not_stop_the_rules(repo_file) -> None:
    repo_file.write_text("[network]\ntimeout = 9999\n\n[commit]\nmax_subject_length = 72\n")

    assert load_commit_policy().max_subject_length == 72
    with pytest.raises(ConfigError):
        load_settings()


def test_the_settings_still_load_with_a_commit_section(repo_file) -> None:
    repo_file.write_text('[ai]\nmodel = "gemini-2.5-pro"\n\n[commit]\nscopes = ["cart"]\n')

    assert load_settings().ai_model == "gemini-2.5-pro"


@pytest.mark.parametrize(
    ("rules", "problem"),
    [
        ('types = ["feat", "Fix it"]', "commit.types: 'fix it' is not a commit type"),
        ("types = []", "commit.types: List at least one commit type"),
        ('scopes = ["cart", "(api)"]', "commit.scopes: '(api)' is not a scope"),
        ("max_subject_length = 5", "commit.max_subject_length: Input should be greater than"),
        ('ticket_pattern = "SHOP-[0-9"', "commit.ticket_pattern: 'SHOP-[0-9' is not a valid"),
        ("max_length = 72", "commit.max_length: Extra inputs are not permitted"),
        ('body_required = "yes"', "commit.body_required: Input should be a valid boolean"),
    ],
)
def test_invalid_rules_say_what_is_wrong(repo_file, rules, problem) -> None:
    repo_file.write_text(f"[commit]\n{rules}\n")

    with pytest.raises(ConfigError) as error:
        load_commit_policy()

    assert error.value.message.startswith("Invalid configuration in ")
    assert "/repo/.diffsage.toml: " in error.value.message.replace("\\", "/")
    assert problem in error.value.message


def test_a_required_ticket_needs_a_pattern(repo_file) -> None:
    repo_file.write_text("[commit]\nticket_required = true\n")

    with pytest.raises(ConfigError, match="there is no commit.ticket_pattern to look for"):
        load_commit_policy()


def test_commit_must_be_a_section(repo_file) -> None:
    repo_file.write_text('commit = "strict"\n')

    with pytest.raises(ConfigError, match="commit: must be a \\[commit\\] section"):
        load_commit_policy()


# With a commitlint configuration


@pytest.fixture
def commitlint_repo(git_repo):
    (git_repo / ".commitlintrc.json").write_text(
        '{"extends": "@commitlint/config-conventional",'
        ' "rules": {"scope-enum": [2, "always", ["cart", "api"]]}}'
    )
    return git_repo


@pytest.mark.usefixtures("commitlint_repo")
def test_commitlint_is_the_rule_source() -> None:
    policy = load_commit_policy()

    assert policy.scopes == ("cart", "api")
    assert policy.max_subject_length == 100
    assert policy.source == ".commitlintrc.json"


def test_diffsage_toml_adds_what_commitlint_lacks(commitlint_repo) -> None:
    (commitlint_repo / ".diffsage.toml").write_text(
        '[commit]\nticket_pattern = "SHOP-[0-9]+"\nticket_required = true\n'
    )

    policy = load_commit_policy()

    assert (policy.scopes, policy.ticket_required) == (("cart", "api"), True)
    assert policy.source == ".commitlintrc.json and .diffsage.toml"


def test_diffsage_toml_must_not_repeat_commitlint_rules(commitlint_repo) -> None:
    (commitlint_repo / ".diffsage.toml").write_text('[commit]\nscopes = ["ui"]\n')

    with pytest.raises(ConfigError) as error:
        load_commit_policy()

    assert error.value.message.startswith(
        ".commitlintrc.json already sets the commit rules, so .diffsage.toml must not: "
        "remove commit.scopes from it."
    )


@pytest.mark.usefixtures("commitlint_repo")
def test_the_repository_commitlint_wins_over_personal_rules(global_file) -> None:
    global_file.write_text("[commit]\nmax_subject_length = 50\nbody_required = true\n")

    policy = load_commit_policy()

    assert policy.max_subject_length == 100
    assert policy.body_required is False


def test_commitlint_values_diffsage_cannot_use(git_repo) -> None:
    (git_repo / ".commitlintrc.json").write_text(
        '{"rules": {"header-max-length": [2, "always", 10]}}'
    )

    with pytest.raises(
        ConfigError,
        match="Cannot use the commitlint rules in .commitlintrc.json: "
        "header-max-length: Input should be greater than or equal to 20",
    ):
        load_commit_policy()
