from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class ReleaseChange:
    """One commit, as a line of the release notes."""

    hash: str
    subject: str
    scope: str | None = None
    # What breaks, from the "BREAKING CHANGE:" footer; None if the commit has none.
    breaking_note: str | None = None

    @property
    def short_hash(self) -> str:
        return self.hash[:7]


@dataclass(frozen=True, slots=True)
class ReleaseSection:
    title: str
    changes: tuple[ReleaseChange, ...]


@dataclass(frozen=True, slots=True)
class ReleaseChanges:
    """The commits between two releases, grouped by what they change. Every commit read
    is in exactly one section, or counted below."""

    revision_range: str
    sections: tuple[ReleaseSection, ...]
    # Left out: merges Git or GitHub wrote, and changes that a later commit reverted.
    merges: int = 0
    reverted: int = 0
