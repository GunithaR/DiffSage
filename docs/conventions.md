# Coding Conventions

How code in DiffSage is written. [CONTRIBUTING.md](../CONTRIBUTING.md) covers the workflow
around it: setting up, the checks, commits and pull requests.

## Naming

- Packages, modules, functions and variables: `snake_case`
- Classes: `PascalCase`
- Constants: `UPPER_CASE`
- A name says what something is or does in words a user would use: `resolve_base_branch`,
  `CommitMessageCheckError`, not `process` or `HandlerError`.

---

## Type Hints

Every function has type hints, and mypy checks the whole package, also as on Windows
(`mypy --platform win32`), with no exemptions. Do not silence mypy with `# type: ignore`
without a comment saying why.

```python
def resolve_base_branch(self, base_branch: str | None = None) -> str:
```

---

## Docstrings and Comments

Write a docstring or comment only when it says something the code does not: why a choice
was made, what a caller must know, or what went wrong before. Do not repeat the code.

```python
# Fetched once, with the spinner paused: over SSH, Git may ask for a key's passphrase,
# and a running spinner would erase that question.
```

---

## Imports

Standard library, third-party packages, then DiffSage, each group separated by a blank
line. `ruff` sorts them.

---

## Layers

The [architecture](architecture.md) has the full picture; in code it means:

- **Commands** (`diffsage/commands/`) read options, load the settings with
  `load_run_settings()`, get their objects from the composition root
  (`commands/wiring.py`), drive them, and show results through a view. They hold no
  business logic and build no services themselves.
- **Services** (`diffsage/services/`) hold the logic. They receive `Settings` and other
  objects through their constructor, never touch the terminal, and return domain models
  (`diffsage/models/`), not raw subprocess output, provider JSON or formatted text.
- **Clients** (`diffsage/git/`, `diffsage/github/`, `diffsage/providers/`) talk to Git, the
  GitHub CLI and AI providers, and turn their answers and failures into DiffSage's models
  and errors (ADR-008).
- **Views** (`diffsage/ui/`) are the only place that prints.

A new dependency is created in `commands/wiring.py`, not in a command.

---

## Errors

Every failure DiffSage expects is a `DiffSageError` (ADR-012):

- **Raise, do not print or exit.** Services and clients raise; the shared handler,
  `handle_command_errors`, shows the message and exits with the error's code.
- **Pick the right group.** Each subclass inherits the exit code of its group in
  `diffsage/exceptions/`: usage, configuration, credentials, Git, AI provider, AI output,
  GitHub or check failed. A new error class gets an entry in `tests/test_exit_codes.py`.
- **Write the message for the user**: what went wrong and how to fix it, in one or two
  sentences, naming the file, setting, branch or command involved.
  ```python
  raise RemoteBranchNotFoundError(
      f"Branch '{branch}' does not exist on origin. Push it first: git push -u origin {branch}"
  )
  ```
- **Translate errors from other libraries** where they happen: a client catches the SDK's
  or subprocess's error and raises a `DiffSageError`, keeping the original as the cause
  (`raise … from error`).
- **Never catch `Exception` to carry on.** The shared handler is one place that does, to
  log anything unexpected with its traceback and show one "unexpected error" line. The
  other is `diffsage hooks run`: a Git hook must never stop a commit because of
  DiffSage's own failure, so it logs the traceback, warns, and lets the commit go ahead;
  only a rule violation (exit code 9) stops it. Elsewhere, a broad `except` is only for cleaning up before re-raising (as
  `write_private_text()` deletes its temporary file), or inside a logging handler, which
  must never break a command.
- **No secrets in messages.** An error never includes an API key, and never includes
  diff contents.

---

## Output

- Never use `print()`. Views print through Rich.
- With `--json`, stdout holds exactly one JSON document, written by `emit()`; views print
  to stderr then. A new `--json` field is listed in `docs/automation.md`, which a test
  compares with the real output.
- Commands that ask a question check for a terminal first (ADR-013), with
  `check_yes_and_dry_run()`.

---

## Logging

- Get a logger with `get_logger(__name__)`; `configure_logging()` is called once, at
  startup, by the CLI.
- Log decisions, sizes, counts and timings. Details for `--verbose` are logged with
  `logger.debug(...)`; `info` and above are kept in the log file.
- **Never log** a diff, a prompt, an AI reply or a key, at any level. `--verbose` shows
  these log lines on stderr, and a test checks that none of them appear.

---

## Configuration and Credentials

- Settings come only from `load_settings()` / `load_run_settings()`: defaults, the global
  file, `.diffsage.toml`, `DIFFSAGE_*` variables and command-line flags (ADR-010). Do not
  read a `DIFFSAGE_*` variable or a config file anywhere else. (Variables that belong to
  other tools, such as `EDITOR`, are read where they are used.)
- A new setting is added to the schema, the defaults, the environment variables, and the
  settings table in the README, which a test compares with the code.
- API keys are never settings. They come from `CredentialService`: `DIFFSAGE_API_KEY`
  first, then the credentials file. Providers receive the resolved credential and never
  look for one themselves.
- Files that hold secrets are written with `write_private_text()`, readable only by their
  owner.

---

## Testing

Every change comes with tests, and every bug fix with a test that fails without the fix.
Coverage, counting branches, must stay at or above `fail_under` in `pyproject.toml`.

**Kinds of tests:**

- **Unit tests** (`tests/<package>/`) test one class or function. Replace only what the
  test is not about, and prefer the real object to a mock.
- **End-to-end tests** (`tests/e2e/`) run the real CLI with Typer's `CliRunner`, in a real
  temporary Git repository, with a fake AI provider and a fake GitHub CLI. Most behaviour
  a user sees belongs here.
- **Contract tests** keep documentation equal to the code: `test_exit_codes.py`,
  `test_automation_contract.py`, `test_readme_settings.py` and `test_coverage_badge.py`.
  A new test that reads a repository file must be added to CI's quick docs job; a test
  checks that too.

**Isolation, automatic for every test** (`isolated_env` in `tests/conftest.py`):

- Config, credentials and logs go to a temporary folder, the working directory is an
  empty one, and `DIFFSAGE_*` variables are removed, so no test reads your own setup.
- `tests/network_guard.py` fails any test that creates a real Gemini client, opens a
  network connection or runs the real `gh`.
- The interactive paths see a terminal (`stdin_is_terminal` is patched); tests of the
  no-terminal case switch that off. Retry waits are skipped.

**Fixtures to build on:** `git_repo` (a repository with one commit on `main`),
`empty_git_repo`, `git_remote` (an `origin` the repository can push to), `credential`,
`fake_provider` (queue replies or errors with `fake_provider.queue(...)`, read what was
sent from `fake_provider.prompts`) and `fake_gh`. `tests/helpers.py` has `run_git`,
`create_settings` and `assert_error_shown`.

**Unit tests of commands** replace the command's workflow (`commit_workflow`,
`pull_request_workflow`) with a mock, instead of patching the classes inside it.

**Portable tests:** CI runs on Linux, macOS and Windows.

- Compare paths shown to users through `display_path()`, never as hand-written strings
  with `/`.
- Run Git and other subprocesses with `encoding="utf-8"`.
- Before pushing a change to output or paths, also run the suite with an ASCII locale
  (`LC_ALL=C PYTHONUTF8=0 pytest`).

---

These conventions evolve with the project; change this page in the same pull request as
the code that changes them.
