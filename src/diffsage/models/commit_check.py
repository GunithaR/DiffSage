from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class CheckedCommit:
    """One commit of `diffsage check-commits`: its message checked against the rules."""

    hash: str
    subject: str
    # Why the message breaks the rules; None when it follows them.
    problem: str | None = None

    @property
    def short_hash(self) -> str:
        return self.hash[:7]
