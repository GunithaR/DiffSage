# ADR-013: Non-Interactive Mode

## Status

Accepted; shipped in v1.6.0 (2026-12-14). Recorded on 2026-12-17, after the change
shipped.

---

## Context

`diffsage commit` and `diffsage pr` end with a question: commit, edit, regenerate or
cancel. That suits a developer at a terminal, but DiffSage is also meant for git hooks,
scripts and CI (ADR-009), where nobody answers:

- Without a terminal, the commands still called the AI, then failed or waited forever for
  an answer that never came. The tokens were spent either way.
- Their output was text for people, mixed with progress messages, so a script could not
  read the result.
- On Windows, a job whose standard input is the `NUL` device looked like a terminal,
  because `isatty()` is true for it.

---

## Decision

**A command never asks when nobody can answer; the caller says what to do instead, and
gets a result it can read.**

1. **Detecting a person.** A person is present only when standard input is a real
   terminal (`diffsage/terminal.py`). On Windows, a real console must also answer
   `GetConsoleMode`, which the `NUL` device does not.
2. **Saying what to do.** `--yes` (`-y`) accepts the result; `--dry-run` only shows it.
   Without a terminal and without either flag, `commit` and `pr` stop **before** loading
   settings or calling the AI, with exit code 2 and a message naming both flags. Giving
   both flags is a usage error.
3. **Readable results.** `--json` prints one JSON document on stdout, and everything meant
   for people (progress, notices, errors) goes to stderr. On `commit` and `pr` it needs
   `--yes` or `--dry-run`. `config list`, `config get`, `auth list` and `doctor` take it
   too. A failure is a JSON document as well (ADR-012).
4. **Tasks that need no AI.** `commit --check <file>` checks a message against
   Conventional Commits without configuration or an API key, for the `commit-msg` hook and
   CI. `auth set` reads the key from standard input when it is piped instead of prompting.
5. **A stable contract.** `docs/automation.md` lists every JSON field and exit code.
   Fields may be added; existing fields and codes keep their name and meaning until a new
   major version.

---

## Alternatives Considered

### Detect CI from environment variables (`CI`, `GITHUB_ACTIONS`) and accept automatically

Convenient, but a missing variable would leave a job hanging, a set variable on a
developer's machine would commit without asking, and DiffSage would guess what the caller
wants. An explicit flag cannot be misread.

### Accept by default when there is no terminal

Fewer flags, but a pipe or a hook would silently create commits or pull requests that
nobody reviewed. Stopping costs one flag; an unwanted pull request costs far more.

### Machine-readable output as the default

Scripts would not need a flag, but people would read JSON. `--json` keeps the default
for people.

### A separate tool or subcommand for automation

Two ways to do the same thing, which drift apart. Flags on the same commands share all
of their behaviour.

---

## Consequences

### Positive

- Hooks, scripts and CI fail in milliseconds, before any token is spent, when a flag is
  missing.
- The same commands work for people and programs.
- A test keeps `docs/automation.md` equal to the real JSON output, field by field, in
  both directions.

### Negative

- Every command that asks must check for a terminal; the shared check lives in
  `diffsage/commands/options.py`.
- The JSON fields are a public contract, so renaming one needs a major version.
- Tests must fake a terminal for the interactive paths (`stdin_is_terminal` is patched in
  `tests/conftest.py`).

---

## References

- `diffsage/terminal.py`
- `diffsage/commands/options.py`
- `docs/automation.md`
- ADR-009: Project Positioning
- ADR-012: Shared Command Error Handling and Exit Codes
