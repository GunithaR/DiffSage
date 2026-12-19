from dataclasses import dataclass

# The types of the Conventional Commits specification and its common extension
# (@commitlint/config-conventional).
CONVENTIONAL_TYPES = (
    "build",
    "chore",
    "ci",
    "docs",
    "feat",
    "fix",
    "perf",
    "refactor",
    "revert",
    "style",
    "test",
)


@dataclass(frozen=True, slots=True)
class CommitPolicy:
    """The commit message rules of a repository, from the [commit] section of
    .diffsage.toml. The defaults are plain Conventional Commits, with nothing more."""

    types: tuple[str, ...] = CONVENTIONAL_TYPES
    # Empty: any scope.
    scopes: tuple[str, ...] = ()
    scope_required: bool = False
    # Characters in the first line; None: no limit.
    max_subject_length: int | None = None
    body_required: bool = False
    allow_breaking: bool = True
    # A breaking change (`!`) must say what breaks in a "BREAKING CHANGE:" line.
    breaking_needs_footer: bool = False
    # A regular expression, such as "SHOP-[0-9]+".
    ticket_pattern: str | None = None
    ticket_required: bool = False
    # The file the rules came from, for messages; None: the built-in defaults.
    source: str | None = None


DEFAULT_COMMIT_POLICY = CommitPolicy()
