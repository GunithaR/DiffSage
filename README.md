# DiffSage

[![CI](https://github.com/GunithaR/Diffsage/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/GunithaR/Diffsage/actions/workflows/ci.yml)
[![Coverage at least 95%](https://img.shields.io/badge/coverage-%E2%89%A595%25-brightgreen)](pyproject.toml)

> **An AI-aware Git workflow toolkit for developers, automation, and AI agents.**

DiffSage is a modern command-line toolkit that enhances Git workflows with AI while keeping **Git as the single source of truth**. Rather than replacing Git or competing with AI coding assistants, DiffSage provides a reliable, structured interface that helps developers and automation execute Git workflows consistently.

---

## Why DiffSage?

AI coding assistants have dramatically improved code generation, but Git workflows still require reliable execution, proper validation, and consistent handling of repository state.

Today, developers often rely on:

- Manual Git commands
- Shell scripts
- AI-generated terminal commands
- Ad-hoc automation

Each approach solves part of the problem but leaves Git workflow logic scattered across tools.

DiffSage centralizes that logic into a single toolkit.

Instead of reinventing Git operations in every script or AI workflow, developers and automation can invoke DiffSage commands that handle repository validation, Git interactions, AI integration, and workflow execution through a consistent interface.

---

# Philosophy

DiffSage is built around several core principles.

### Git remains the source of truth

DiffSage builds on top of Git.

It never replaces Git.

Every operation ultimately delegates to Git while providing a safer and more consistent developer experience.

### AI assists — it doesn't control

Artificial intelligence enhances Git workflows by generating suggestions, summaries, and explanations.

The developer always retains the final decision.

### Reliability over cleverness

Predictable workflows are more valuable than overly complex automation.

Every feature should prioritize correctness, validation, and graceful failure.

### Designed for automation

DiffSage is designed to be consumed by:

- Developers
- Automation scripts
- AI agents

Each consumer interacts through the same consistent interface.

---

# Features

Current capabilities include:

- AI-assisted Conventional Commit generation
- Interactive commit workflow
- Commit message editing using the user's preferred editor
- Commit message regeneration
- Global, local, and resolved configuration management
- Git repository validation
- Environment diagnostics via `diffsage doctor`
- Provider abstraction for AI integrations
- Provider credential management with named profiles
- AI provider authentication and error handling
- Layered architecture
- Comprehensive automated test suite
- Add AI-assisted PR generation
- Interactive PR draft review/edit/regeneration
- GitHub PR creation
- Branch synchronization validation

---

# What DiffSage Is

DiffSage is:

- An AI-aware Git workflow toolkit
- A command-line application
- Git-first
- Automation-friendly
- Extensible through a layered architecture
- Designed for both developers and AI-driven workflows

---

# What DiffSage Is Not

DiffSage is **not**:

- A Git replacement
- A code editor
- A chatbot
- A code generation platform
- A project management tool
- An IDE replacement
- A general-purpose AI assistant

Its scope is intentionally focused on improving Git workflows.

---

# Project Status

> **Current Stage:** Alpha

DiffSage is an actively developed open-source project.

The project is published on PyPI and distributed as a Python package for
developers, automation, and AI agents.

The current focus is on expanding Git workflow capabilities while maintaining
a stable architecture, clear documentation, reliable automation, and strong
engineering practices.

---

# Installation

## User Installation

DiffSage is published on PyPI and can be installed using `pipx`.

DiffSage requires Python 3.12 or newer.

```bash
pipx install diffsage
```

After installation verify the environment
```bash
diffsage doctor
```

## Developer Installation

Clone the repository:

```bash
git clone https://github.com/GunithaR/Diffsage.git
cd Diffsage
```

Create a virtual environment:

```bash
python -m venv .venv
```

Activate it:

macOS / Linux

```bash
source .venv/bin/activate
```

Windows

```powershell
.venv\Scripts\activate
```

Install the project:

```bash
python -m pip install -e ".[dev]"
```

Run the tests with coverage, as CI does. The run fails if coverage drops below the
threshold set in `pyproject.toml` (`fail_under`):

```bash
pytest --cov=diffsage --cov-branch
```

---

# Releases

DiffSage releases are published through GitHub Releases and distributed through PyPI.

Released package versions can be installed directly with:

```bash
pipx install diffsage
```

A specific version can be installed with (versions are listed on
[PyPI](https://pypi.org/project/diffsage/#history)):

```bash
pipx install diffsage==<version>
```

Release builds, PyPI publishing and the GitHub Release are automated through GitHub
Actions. Pushing a tag such as `v1.7.0` checks that it matches the version in
`pyproject.toml` and that `docs/changelog.md` has a `## [1.7.0]` section, then tests,
builds and publishes. The GitHub Release notes come from that section (Overview, the
changelog's sections, Compatibility), or from `docs/releases/v1.7.0.md` if it exists,
whose first line `# <title>` is the release title. Preview them with:

```bash
python scripts/release_notes.py v1.7.0 --notes release-notes.md
```

---

# Configuration

DiffSage works with no configuration at all: every setting has a default. Change a
setting in one of these places; each one overrides those above it:

1. **Built-in defaults.**
2. **Your global config file**, for every repository:
   `~/Library/Application Support/DiffSage/config.toml` on macOS,
   `~/.config/DiffSage/config.toml` on Linux, and
   `%LOCALAPPDATA%\DiffSage\DiffSage\config.toml` on Windows.
   `diffsage config list --global` shows its location.
3. **The repository's `.diffsage.toml`**, at the root of the repository, so a team can
   share settings by committing it.
4. **`DIFFSAGE_*` environment variables**, for one shell or one CI job.
5. **Command-line flags** on `commit` and `pr`, for one run. They are never saved.

`diffsage config list` shows the resolved values and which of these places were used;
add the same flags to preview a run, for example `diffsage config list --model gemini-2.5-pro`.

| Setting | Config file | Environment variable | Flag | Default | Allowed |
|---------|-------------|----------------------|------|---------|---------|
| `provider` | `[ai] provider` | `DIFFSAGE_PROVIDER` | `--provider` | `gemini` | `gemini` |
| `model` | `[ai] model` | `DIFFSAGE_AI_MODEL` | `--model` | `gemini-3.5-flash-lite` | any model the provider offers |
| `credential_profile` | `[ai] credential_profile` | `DIFFSAGE_CREDENTIAL_PROFILE` | `--profile` | `default` | a profile stored with `auth set --name` |
| `max_output_tokens` | `[ai] max_output_tokens` | `DIFFSAGE_MAX_OUTPUT_TOKENS` | | `1000` | 1–65536 |
| `max_diff_characters` | `[ai] max_diff_characters` | `DIFFSAGE_MAX_DIFF_CHARACTERS` | | `100000` | 1000–1000000 |
| `timeout` | `[network] timeout` | `DIFFSAGE_TIMEOUT` | `--timeout` | `30` (seconds) | 1–600 |
| `max_retries` | `[network] max_retries` | `DIFFSAGE_MAX_RETRIES` | `--max-retries` | `3` | 0–10 |
| `log_level` | `[logging] level` | `DIFFSAGE_LOG_LEVEL` | | `INFO` | `DEBUG`, `INFO`, `WARNING`, `ERROR`, `CRITICAL` |

A config file uses the sections from the table. A misspelled section or key is reported
as an error rather than ignored:

```toml
# .diffsage.toml
[ai]
model = "gemini-2.5-pro"
max_diff_characters = 300000

[network]
timeout = 90
```

Change files from the command line with `config set` (repository file with `--local`,
global file with `--global`), and remove a value with `config unset`:

```bash
diffsage config get model
diffsage config set timeout 90 --local
diffsage config unset timeout --local
```

## API Keys

API keys are not settings: they are never read from `config.toml` or `.diffsage.toml`, so
a committed config file cannot leak one. DiffSage uses, in this order:

1. **`DIFFSAGE_API_KEY`**, if set. Use this in CI, from the CI system's secrets.
2. **The stored key** for the provider and `credential_profile`, saved with
   `diffsage auth set gemini` (or `--name work` for another profile) in a file readable
   only by you.

`max_output_tokens` (default `1000`, allowed 1–65536) caps how long an AI reply may be.
If a reply is cut off, DiffSage stops with an error instead of using a half-written
message; raise the limit for large pull requests or for models that spend output on
reasoning:

```bash
diffsage config set max_output_tokens 4000
```

`max_diff_characters` (default `100000`, about 25,000 tokens; allowed 1000–1000000) caps
how much of the diff `commit` and `pr` send to the AI provider. Whole files that do not fit
are left out, and DiffSage names them. Raise it for large pull requests; a bigger diff makes
each request slower and, on paid plans, more expensive:

```bash
diffsage config set max_diff_characters 300000
```

---

# What Is Sent to the AI Provider

`diffsage commit` and `diffsage pr` send your Git diff to the configured AI provider. Before
anything is sent, DiffSage:

- omits the contents of files that usually hold secrets (`.env`, `.env.*`, `*.pem`, `*.key`,
  SSH keys, `.npmrc`, ...); `.env.example`-style templates are sent with their values redacted
- omits lockfile contents (`package-lock.json`, `poetry.lock`, `uv.lock`, ...)
- replaces values that look like credentials with `[REDACTED]`: Google, GitHub, AWS, Slack,
  OpenAI and Anthropic keys, private key blocks, and `key = "value"` style secret assignments
- limits the diff to 100,000 characters, keeping whole files and listing any that are left out

Whenever something is removed, DiffSage prints a `!` notice, so nothing is hidden silently.
This is a safety net, not a guarantee: review what you stage, and keep secrets out of
your repository.

---

# Quick Start

Set up your provider credential. DiffSage asks for the API key at a hidden prompt, so it
never appears on screen, in your shell history or in the process list:

```bash
diffsage auth set gemini
```

In scripts, pipe the key in instead of typing it:

```bash
printf '%s\n' "$GEMINI_API_KEY" | diffsage auth set gemini
```

In CI or containers you can skip the credentials file entirely and provide the key through
the `DIFFSAGE_API_KEY` environment variable. When it is set, it is used instead of any
stored credential, and `diffsage auth list` says so:

```bash
DIFFSAGE_API_KEY="$GEMINI_API_KEY" diffsage pr
```

Verify your environment:

```bash
diffsage doctor
```

View the current configuration:

```bash
diffsage config list
```

Generate a commit message:

```bash
diffsage commit
```

Interactive workflow:

```text
Generate commit message
        │
        ▼
Display AI suggestion
        │
        ▼
[Y] Commit
[E] Edit
[R] Regenerate
[N] Cancel
```

```bash
diffsage pr 
```

PR workflow

```text
Generate PR draft
       │
       ▼
Show base/head branches
       │
       ▼
Display PR draft
       │
 ┌─────┼───────────┐
 ▼     ▼           ▼
Edit Regenerate   Cancel
       │
       ▼
    Accept
       │
       ▼
Create GitHub PR
       │
       ▼
Display PR URL
```

Named credential profiles are also supported:

```bash
diffsage auth set gemini --name paid
```

Choose which profile AI commands use with the `credential_profile` setting, per repository
or globally, or for a single run with `DIFFSAGE_CREDENTIAL_PROFILE`:

```bash
diffsage config set credential_profile paid --local
DIFFSAGE_CREDENTIAL_PROFILE=paid diffsage pr
```

View configured credentials:

```bash
diffsage auth list
diffsage auth get gemini
```

Remove a credential:

```bash
diffsage auth unset gemini
```

---

# Commands

| Command | Description |
|----------|-------------|
| `diffsage doctor` | Validate the local DiffSage environment |
| `diffsage commit` | Generate and manage AI-assisted commit messages |
| `diffsage pr` | Generate, review, and create a GitHub pull request |
| `diffsage pr <base-branch>` | Generate and create a pull request against a specific base branch |
| `diffsage config list` | Display the current DiffSage configuration |
| `diffsage config get` | Display the value of a configuration setting |
| `diffsage config set` | Update a configuration setting |
| `diffsage config unset` | Remove a configuration setting |
| `diffsage auth set` | Store a provider credential |
| `diffsage auth get` | Display a credential with the API key masked |
| `diffsage auth list` | List configured credentials |
| `diffsage auth unset` | Remove a provider credential |

`commit` and `pr` take the same options:

| Option | What it does |
|--------|--------------|
| `--yes`, `-y` | Accept the result without asking: commit, or create the pull request |
| `--dry-run` | Show the result, change nothing, and do not ask |
| `--json` | Print the result as one JSON document on stdout ([docs/automation.md](docs/automation.md)) |
| `--verbose`, `-v` | Show on stderr what DiffSage decided and how long each step took |
| `--provider`, `--model`, `--profile`, `--timeout`, `--max-retries` | Override a setting for this run only (see [Configuration](#configuration)) |
| `--check FILE` | `commit` only: check a commit message without the AI (see [Checking Commit Messages](#checking-commit-messages)) |

`diffsage --version` (or `-v`, `-V`) prints the version; `diffsage <command> --help` lists
every option.

---

## Pull Request Workflow

The `diffsage pr` command analyzes the current Git branch against a resolved base branch and generates a structured pull request draft.

The workflow is interactive. Every check runs before the AI is called, so a problem
is reported in seconds and costs no tokens:

```text
Fetch origin (once)
        │
        ▼
Resolve base branch
        │
        ▼
Check your branch is on origin, at the same commit
        │
        ▼
Check GitHub CLI: installed, logged in, no open PR for this branch
        │
        ▼
Display base/head branches
        │
        ▼
Generate PR draft
        │
        ▼
Review PR draft ◄─────────────┐
        │                     │
 ┌──────┼───────┬─────────┐   │
 ▼      ▼       ▼         ▼   │
Accept Edit  Regenerate Cancel│
 │      │       │             │
 │      └───────┴─────────────┘
 ▼
Create GitHub pull request
        │
        ▼
Display pull request URL
```

Your branch is compared with the base branch as it is on origin (DiffSage fetches it
first), which is what GitHub shows. If the branch already has an open pull request into
the base branch, DiffSage stops before generating a draft and shows its URL.

### Pull Request Templates

If the repository has a pull request template, `diffsage pr` fills it in instead of using
DiffSage's own sections. Like GitHub, it looks for `pull_request_template.md` (any letter
case) in `.github/`, the repository root, then `docs/`, on the base branch.

The template's headings, their order and its checklists are kept, and checkboxes are only
ticked when the evidence confirms them. DiffSage decides what goes under each heading from
what the heading asks for, and follows placeholder text and HTML comments as instructions
for that section, so clear comments give better drafts:

```markdown
## What does this change?
<!-- Summarise the change, then list the main files or modules it touches. -->

## How was it tested?
<!-- Tests added or changed, and how to run them. -->

## Ticket
<!-- The issue or ticket this closes, for example Closes #123. -->

- [ ] Documentation updated
```

---

# Checking Commit Messages

`diffsage commit --check <file>` checks a commit message against Conventional Commits
without calling the AI, so it needs no API key or configuration. It reads the message the
way Git will commit it (comment lines and the `git commit -v` diff are ignored), accepts
messages Git writes itself (merges, reverts, `fixup!` and `squash!` commits) as they are,
and exits with code 9 when the message does not follow the rules:

- the first line is `<type>[(scope)][!]: <subject>`, with a Conventional Commits type
- a blank line separates the first line from the body

To check every commit, add a `commit-msg` hook to the repository (`.git/hooks/commit-msg`,
made executable with `chmod +x`):

```sh
#!/bin/sh
exec diffsage commit --check "$1"
```

In CI, check the latest commit through standard input:

```bash
git log -1 --format=%B | diffsage commit --check -
```

---

# Using DiffSage in Scripts and CI

Where nobody can answer a question (CI, git hooks, scripts with piped input), `commit`
and `pr` stop at once with exit code 2 unless they are told what to do:

- `--yes` accepts the result, `--dry-run` only shows it.
- `--json` prints one JSON document on stdout for the script to read; messages for people
  go to stderr. It needs `--yes` or `--dry-run`.
- The exit code says what went wrong (see [Exit Codes](#exit-codes)), so a script can
  react without reading messages.
- Give the API key as `DIFFSAGE_API_KEY` from the CI system's secrets, and any setting as
  a `DIFFSAGE_*` variable (see [Configuration](#configuration)).

For example, in GitHub Actions, check that every commit of a pull request follows
Conventional Commits. This needs no API key:

```yaml
- uses: actions/checkout@v4
  with:
    fetch-depth: 0
- run: pipx install diffsage
- name: Check commit messages
  run: |
    for commit in $(git rev-list --no-merges "origin/$GITHUB_BASE_REF..HEAD"); do
      git log -1 --format=%B "$commit" | diffsage commit --check -
    done
```

And from a script, generate a commit message without committing, and read it:

```bash
DIFFSAGE_API_KEY="$GEMINI_KEY" diffsage commit --dry-run --json
```

`diffsage doctor --json` checks the whole setup (Git, configuration, API key, GitHub CLI)
and exits with the code of the first failed check, so it works as a first CI step.

---

# Seeing What DiffSage Did

Add `--verbose` (or `-v`) to `commit` or `pr` to see, on stderr, what DiffSage decided
and how long each step took: where the settings came from, which API key profile was
used, the diff size and what was redacted, the AI request size, each attempt with its
time and tokens, and for `pr` the base branch and the Git and GitHub checks.

```text
$ diffsage commit -v
[  0.01s] Configuration from: built-in defaults; local file ./.diffsage.toml (later ones win).
[  0.01s] API key: stored profile 'default' for gemini.
[  0.06s] Staged diff: 1 file(s), 120 characters.
[  0.06s] Diff sent to the AI: 120 characters (limit 500,000), 0 secret value(s) redacted.
[  1.56s] AI reply: attempt 1/4, 1,500 ms, 310 input tokens, 12 output tokens, finish reason STOP.
```

It never shows the diff, the prompt, the AI's reply or a key, and it never changes
stdout, so it can be combined with `--json`.

Everything DiffSage does is also written to a log file; `diffsage doctor` shows where.
The file is rotated at about 1 MB, keeping three older files. Set `log_level` to `DEBUG`
to keep the `--verbose` details in the file as well.

---

# Exit Codes

DiffSage exits with a code that says what kind of problem stopped it, so scripts, git
hooks and CI can react without reading the message. These codes are stable: new ones may
be added, but existing ones keep their meaning. [docs/automation.md](docs/automation.md)
documents them together with every `--json` result.

| Code | Meaning | Examples |
|------|---------|----------|
| 0 | Success | Committed or created; also `--dry-run`, and answering `N` |
| 1 | Unexpected error, or a problem in no group below | An editor that cannot be started |
| 2 | Command used wrongly | Unknown or clashing options; no terminal without `--yes` or `--dry-run` |
| 3 | Configuration | Invalid config file, unknown key or value, `--local` outside a repository |
| 4 | Credentials and logins | No API key, a key the provider rejects, a broken credentials file, `gh` not logged in |
| 5 | Git or repository state | Not a repository, nothing staged, detached HEAD, branch not pushed or behind origin, a hook rejected the commit |
| 6 | AI provider | Outage, rate limit, blocked, empty or truncated reply, unknown model |
| 7 | Unusable AI output | A commit message or pull request draft that cannot be parsed |
| 8 | GitHub | GitHub CLI not installed, a pull request already open, `gh pr create` failed |
| 9 | Check failed | `diffsage commit --check` found a message that does not follow Conventional Commits |
| 130 | Interrupted | Ctrl+C |

For example, in a git hook:

```bash
diffsage commit --yes
case $? in
  0) ;;
  6) echo "AI provider unavailable; commit manually." ;;
  *) exit 1 ;;
esac
```

---

# Architecture Overview

DiffSage follows a layered architecture to separate responsibilities and improve maintainability.

```text
CLI
│
▼
Commands
│
├── Configuration
│
├── Authentication
│
├── Commit Workflow
│
└── Pull Request Workflow
        │
        ▼
    Services
        │
        ├── Git
        ├── GitHub
        ├── AI
        ├── Prompt Generation
        ├── Pull Request Analysis
        ├── Pull Request Parsing
        └── Credentials
        │
        ▼
Providers / Storage
```

Key architectural principles include:

- Single Responsibility Principle
- Separation of concerns
- Dependency inversion
- Provider abstraction
- Testability
- Extensibility

Detailed documentation is available under the `docs/` directory.

---

# Project Structure

```text
src/
└── diffsage/
    ├── commands/
    ├── config/
    ├── exceptions/
    ├── git/
    ├── github/
    ├── logging/
    ├── models/
    ├── parsers/
    ├── providers/
    ├── services/
    ├── storage/
    └── ui/

tests/
├── commands/
├── config/
├── git/
├── github/
├── integration/
├── models/
├── parsers/
├── prompts/
├── providers/
├── services/
├── storage/
└── ui/

docs/
```

---

# Documentation

Additional project documentation is available within the repository.

| Document | Purpose |
|----------|---------|
| `docs/architecture.md` | High-level architecture |
| `docs/conventions.md` | Coding conventions and project standards |
| `docs/vision.md` | Project vision and scope |
| `docs/automation.md` | `--json` output and exit codes: the contract for hooks, scripts and CI |
| `docs/changelog.md` | Project changes and milestones |
| `docs/adrs/ADR-*` | Architecture Decision Records (ADRs) |

---

# Roadmap

The long-term roadmap focuses on strengthening Git workflows rather than expanding into unrelated developer tooling.

Already shipped: commit message generation, pull request generation, and
machine-readable output for automation (`--json`, exit codes, `commit --check`).

Planned capabilities include:

- Branch naming assistance
- Merge assistance
- Repository summaries
- Git workflow automation
- Additional AI provider integrations

Every planned feature must satisfy the project's mission:

> **Improve Git workflows while making them more reliable and easier to automate.**

---

# AI-Agent Compatibility

DiffSage is designed to work equally well for humans and automation.

Instead of requiring every automation tool or AI agent to implement Git workflow logic independently, DiffSage provides a reusable interface that encapsulates:

- Repository validation
- Git operations
- GitHub integration
- AI integration
- Workflow execution
- Error handling

This allows developers, scripts, and AI-driven workflows to interact with Git through a consistent, well-defined toolkit.

DiffSage does **not** replace AI coding assistants.

Instead, it complements them by providing reliable Git workflow capabilities.

---

# Design Principles

Every feature in DiffSage should satisfy the following principles:

- Strengthen Git workflows
- Improve workflow reliability
- Simplify automation
- Preserve human control
- Maintain architectural consistency

Features that fall outside these principles intentionally remain out of scope.

---

# Contributing

DiffSage is an open-source project and contributions are welcome. Read
[CONTRIBUTING.md](CONTRIBUTING.md) for setting up, the checks a change must pass, and how
pull requests are merged. Everyone taking part follows the
[Code of Conduct](CODE_OF_CONDUCT.md). Report security problems privately, as described in
[SECURITY.md](SECURITY.md).

---

# License

This project is licensed under the MIT License.

See the `LICENSE` file for details.