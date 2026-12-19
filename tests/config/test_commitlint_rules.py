from diffsage.commitlint.client import CONFIG_CONVENTIONAL_RULES
from diffsage.config.commitlint import policy_values


def test_the_five_rules_diffsage_applies() -> None:
    values, unsupported = policy_values(
        {
            "type-enum": [2, "always", ["feat", "fix"]],
            "scope-enum": [2, "always", ["cart"]],
            "scope-empty": [2, "never"],
            "header-max-length": [2, "always", 72],
            "body-empty": [2, "never"],
        }
    )

    assert values == {
        "types": ["feat", "fix"],
        "scopes": ["cart"],
        "scope_required": True,
        "max_subject_length": 72,
        "body_required": True,
    }
    assert unsupported == []


def test_warnings_and_disabled_rules_are_not_rules() -> None:
    values, unsupported = policy_values(
        {"scope-empty": [1, "never"], "body-empty": [0, "never"], "subject-case": [1, "always"]}
    )

    assert (values, unsupported) == ({}, [])


def test_scope_enum_in_its_object_form() -> None:
    values, _ = policy_values({"scope-enum": [2, "always", {"scopes": ["cart", "api"]}]})

    assert values == {"scopes": ["cart", "api"]}


def test_config_conventional() -> None:
    values, unsupported = policy_values(CONFIG_CONVENTIONAL_RULES)

    assert values["max_subject_length"] == 100
    assert len(values["types"]) == 11
    assert sorted(unsupported) == [
        "body-max-line-length",
        "footer-max-line-length",
        "header-breaking-change",
        "header-trim",
        "subject-case",
        "subject-full-stop",
        "type-case",
    ]
