# Contributing to DiffSage

Thank you for helping. This page covers setting up, the checks a change must pass, and how
a change gets merged. By taking part you agree to the [Code of Conduct](CODE_OF_CONDUCT.md).
Report security problems privately, as described in [SECURITY.md](SECURITY.md), not in an
issue.

## Before You Start

- **Bugs:** open an issue with the bug report form; the output of `diffsage doctor` and
  of the failing command with `--verbose` helps most. `--verbose` never shows your diff,
  prompts or keys.
- **Features:** open an issue first, so we can agree it fits before you write code.
  DiffSage improves Git workflows; read [ADR-009](docs/adrs/ADR-009-project-positioning.md)
  for what is in and out of scope.
- **Small fixes** (typos, unclear messages, a missing test) can go straight to a pull
  request.

## Setting Up

DiffSage needs Python 3.12 or newer and Git.

```bash
git clone https://github.com/GunithaR/Diffsage.git
cd Diffsage
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
python -m pip install -e ".[dev]"
```

Tests never call a real AI provider, GitHub or the network: a guard in `tests/` stops any
test that tries. You need no API key to develop DiffSage.

## The Checks

CI runs these on every pull request; run them before you push:

```bash
ruff format .
ruff check .
mypy
mypy --platform win32
pytest --cov=diffsage --cov-branch
```

- `mypy --platform win32` also checks the code that only runs on Windows.
- Coverage must stay at or above the `fail_under` value in `pyproject.toml`. New code
  comes with tests.
- CI tests Python 3.12 to 3.15 on Linux, and 3.12 and 3.15 on macOS and Windows.

## Making a Change

1. **Branch from `main`**, named for the kind of change: `feature/…`, `fix/…`, `docs/…`,
   `refactor/…`, `chore/…` or `ci/…`.
2. **Write commit messages in [Conventional Commits](https://www.conventionalcommits.org/)
   form**, `type(scope): subject`. DiffSage checks its own:
   ```bash
   printf '#!/bin/sh\nexec diffsage commit --check "$1"\n' > .git/hooks/commit-msg
   chmod +x .git/hooks/commit-msg
   ```
   A breaking change gets a `!` after the type (`feat(cli)!: …`) and an "Upgrade notes"
   entry in the changelog.
3. **Follow [docs/conventions.md](docs/conventions.md)** and the
   [architecture](docs/architecture.md): commands drive services, services hold the logic,
   and failures are `DiffSageError`s with a message for the user (ADR-012).
4. **Record what users will notice** under `## [Unreleased]` in
   [docs/changelog.md](docs/changelog.md), in the section it belongs to: Upgrade notes,
   Added, Changed, Fixed or Development.
5. **Update the documentation** a change affects. Some of it is checked by tests:
   - the exit-code and settings tables and the coverage badge in `README.md`;
   - the JSON fields and exit codes in `docs/automation.md`.
6. **Record a lasting design decision as an ADR** in `docs/adrs/`, numbered after the
   last one, with Status, Context, Decision, Alternatives Considered and Consequences.

## Pull Requests

Open the pull request against `main` and fill in the template; `diffsage pr` can draft it
for you. A pull request is merged when CI passes and the review is done. Keep it to one
change: a fix and a refactor are two pull requests.

## Releases

Maintainers release by moving `[Unreleased]` into a dated version section, adding its
compare link at the end of the changelog (a test checks the links), bumping the version
in `pyproject.toml`, and pushing a `vX.Y.Z` tag; the release workflow tests,
builds, publishes to PyPI and creates the GitHub Release (see the README's Releases
section).
