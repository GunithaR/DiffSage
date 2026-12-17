# ADR-012: Shared Command Error Handling and Exit Codes

## Status

Accepted; shipped in v1.4.0 (2026-10-05), exit codes per kind of failure in v1.6.0.
Recorded on 2026-12-17, after the change shipped.

---

## Context

Up to v1.3.1, each command caught errors in its own way. The result was uneven:

- Some failures printed a Python traceback: an invalid configuration file, a TOML syntax
  error, a credentials file with a value of the wrong type.
- Expected problems were reported as "unexpected error": provider rate limits, an AI
  reply that could not be parsed, a failing `gh pr create`, an editor that could not start.
- Every failure exited with code 1, so a script or CI job could not tell a missing API
  key from a network outage without reading the message.

Each new command copied the same `try`/`except` blocks, and each copy drifted.

---

## Decision

**One error type, one handler, one exit code per kind of failure.**

1. Every failure DiffSage expects is a `DiffSageError` (`diffsage/exceptions/`), whose
   message is written for the user: what went wrong and, where possible, how to fix it.
   Errors are grouped by what failed, and each group carries its exit code
   (`diffsage/exit_codes.py`):

   | Code | Group | Examples |
   |------|-------|----------|
   | 1 | anything unexpected | a bug |
   | 2 | usage | clashing options, no terminal to ask in |
   | 3 | configuration | invalid file, setting or value |
   | 4 | credentials | no API key, `gh` not logged in |
   | 5 | Git | not a repository, nothing staged, branch not pushed |
   | 6 | AI provider | rate limit, outage, model not found |
   | 7 | AI output | a reply that cannot be used |
   | 8 | GitHub | `gh` missing, `gh pr create` failed |
   | 9 | check failed | `commit --check` found a bad message |
   | 130 | interrupted | Ctrl+C |

2. Every command is wrapped by one decorator, `handle_command_errors`
   (`diffsage/commands/error_handler.py`):
   - a `DiffSageError` prints one `✗` line with its message and exits with its code;
   - Ctrl+C prints "Interrupted." and exits with 130;
   - anything else is logged with its traceback and shown as one "unexpected error" line
     pointing to the log file, with exit code 1; the traceback never reaches the terminal;
   - Typer's own control flow (`--help`, `--version`, argument errors) passes through
     untouched;
   - with `--json`, the failure is also written to stdout as
     `{"ok": false, "error": {"code", "kind", "message"}}`.
3. Code below the commands raises `DiffSageError`s and never prints or exits on its own.

The codes are part of DiffSage's public contract (`docs/automation.md`): existing codes
keep their meaning, and new ones may be added.

---

## Alternatives Considered

### Keep per-command error handling

Each command decides how to report errors. This is how the problems in the Context
arose, and every new command would repeat them.

### A single exit code for every failure

Simpler, but scripts, git hooks and CI could not react differently to, for example, a
missing key (fix the setup) and a rate limit (try again later).

### One exit code per exception class

Precise, but there are dozens of classes, and the numbers would change whenever an error
is split or renamed. Groups are stable while the classes inside them evolve.

### Exit codes from sysexits.h (64–78)

A known convention, but its categories (`EX_DATAERR`, `EX_SOFTWARE`, …) do not match
DiffSage's failures, and few command-line tools that scripts call follow it.

---

## Consequences

### Positive

- No traceback reaches the user; every failure is one readable line.
- A new command gets consistent error handling, exit codes and JSON errors by adding the
  decorator.
- Scripts and CI can branch on the exit code alone.
- Two tests keep the contract: `tests/test_exit_codes.py` maps every DiffSage error to its
  expected code and checks the README's exit-code table, and
  `tests/test_automation_contract.py` checks `docs/automation.md`.

### Negative

- Every new error class must be placed in the right group, and its test entry added.
- Changing which group an error belongs to changes its exit code, which is a breaking
  change for scripts and is listed under "Upgrade notes" in the changelog.

---

## References

- `diffsage/commands/error_handler.py`
- `diffsage/exceptions/`
- `diffsage/exit_codes.py`
- `docs/automation.md`
- ADR-013: Non-Interactive Mode
