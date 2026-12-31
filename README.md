# DiffSage

[![CI](https://github.com/GunithaR/Diffsage/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/GunithaR/Diffsage/actions/workflows/ci.yml)
[![Coverage at least 95%](https://img.shields.io/badge/coverage-%E2%89%A595%25-brightgreen)](pyproject.toml)

> **A Git workflow policy layer with AI drafting, for teams.**

DiffSage drafts commit messages and pull requests with AI, inside a fixed workflow: the
same steps and format on every run, secrets redacted before anything leaves your machine,
and nothing committed or created until you confirm it. It builds on Git and the GitHub
CLI, and Git stays the single source of truth.

**[See it work, or try the checker in your browser](https://gunithar.github.io/DiffSage/)**

![DiffSage rejects "fixed stuff" as a commit message, then drafts one that follows the rules](https://raw.githubusercontent.com/GunithaR/DiffSage/main/docs/demo/demo.gif)

## Set It Up in a Repository

```bash
pipx install diffsage
diffsage auth set gemini
diffsage hooks install
```

Now a plain `git commit` opens your editor with a drafted message, and a message that
breaks the rules is rejected with the reason. No API key? Skip the second line and use
`diffsage hooks install --check-only` to check messages without the AI, or use
[a model on your own computer](#using-a-local-model-or-your-companys-ai-endpoint).

## Who It Is For

**A good fit:**

- Teams that want every commit and pull request to follow the same rules, whoever or
  whatever wrote it
- Repositories where code may go only to an AI provider the company chose, or to none
- Projects whose changelog or releases are built from Conventional Commits

**Probably not for you:** one developer who already commits through a coding agent and is
happy with its messages. See [below](#why-diffsage-instead-of-a-coding-agent).

## How Well It Works

Measured on 31 December 2026 on 50 real commits from four public projects (Python, Go,
Rust and TypeScript), chosen by a script:

| Model | Follow the rules | Accepted without edits | Median time | Slowest |
|---|---|---|---|---|
| `gemini-3.5-flash-lite` | 100% | 62% | 3.2 s | 33.3 s |
| `gemma4:12b`, on a 16 GB Apple M5 Mac | 100% | 36% | 7.5 s | 20.9 s |

**Follow the rules** is about the format, which DiffSage checks itself. **Accepted without
edits** is one reviewer's answer to "would you commit it as it is?", with the authors
hidden. The same reviewer accepted 40% of the first lines that people had written for
these commits. That reviewer also wrote DiffSage, so read these as a guide, not as proof.
Expect to edit some drafts: that is why DiffSage always asks first.

How the commits were chosen, what was measured and its limits are in
[evaluation/](https://github.com/GunithaR/DiffSage/tree/main/evaluation).

---

## Why DiffSage Instead of a Coding Agent?

If you are one developer who already uses a coding agent such as Claude Code, you may not
need DiffSage: an agent can read your diff, write a good commit message and open a pull
request, with your whole codebase as context.

What an agent does not promise is the same outcome every time, for every developer, with
tight permissions and a predictable cost. That is what DiffSage is for:

| | Coding agent | DiffSage |
|---|---|---|
| Same result every time | Depends on how each person prompts | Same steps and format on every run |
| Guardrails | Only what the prompt asks for | Built in: secret redaction, staged changes only, Conventional Commits check, you confirm every commit and pull request |
| Permissions | A general agent with shell and file access | Reads Git, writes one commit or pull request, nothing else |
| Cost and speed | A full agent session on a large model | One small request to a cheap model |
| Without AI | — | `diffsage commit --check` enforces the commit format in a git hook or CI, with no API key |
| Team rules | Each developer's own prompts | One set of rules in the repository's `.diffsage.toml`, or its commitlint configuration, for everyone and CI |
| Where it runs | Inside the agent's session | Your terminal, git hooks and CI |
| Model choice | The vendor's models | Gemini, or any local, self-hosted or company model with an OpenAI-compatible API (see [below](#using-a-local-model-or-your-companys-ai-endpoint)) |

No single row is unique; together they are the point. DiffSage also works *with* agents:
an agent can call it through `--json` and exit codes, and gets your team's rules applied.
The reasoning is recorded in
[ADR-015](docs/adrs/ADR-015-team-workflow-policy-positioning.md).

---

# Features

**Commits**

- Conventional Commit messages drafted from your staged changes only
- Review, edit in your own editor, or regenerate before anything is committed
- `diffsage commit --check` validates any message without the AI, for a `commit-msg`
  git hook or CI
- Git hooks bring both into plain `git commit`: the editor opens with a drafted message,
  and a message that breaks the rules is rejected with the reason

**Pull requests**

- A draft from your branch compared with the base branch on origin, as GitHub shows it
- Fills in the repository's own pull request template
- Checks first that the branch is pushed, the GitHub CLI is logged in and no pull request
  is open, before any AI request
- Review, edit or regenerate, then create it through the GitHub CLI

**Safety**

- Secrets in the diff are redacted, files that hold secrets and lockfiles are left out,
  and a size limit caps what is sent (see
  [What Is Sent to the AI Provider](#what-is-sent-to-the-ai-provider))
- API keys live in a file only you can read, or come from `DIFFSAGE_API_KEY`; never from
  config files
- `--verbose` explains every decision without ever showing your code or keys

**Automation**

- Runs without a terminal with `--yes` or `--dry-run`, and stops at once otherwise
- `--json` output and an exit code for each kind of failure, documented as a stable
  contract in [docs/automation.md](docs/automation.md)
- `diffsage doctor` checks the whole setup

**Configuration**

- Layered settings: global file, the repository's `.diffsage.toml`, `DIFFSAGE_*`
  variables and per-run flags
- Named credential profiles for several keys

---

# What DiffSage Is Not

- A coding agent: it drafts commits and pull requests, and does not change your code
- A chatbot or a general-purpose AI assistant
- A Git replacement: every operation is a normal Git or GitHub CLI command
- A code review, code generation or project management tool

---

# Project Status

> **Current stage:** Alpha, published on [PyPI](https://pypi.org/project/diffsage/).

The commit, pull request, check and automation features above work today, with Gemini
or any model behind an OpenAI-compatible API, and so do the team features: Git hooks, team
commit rules (or your commitlint configuration), a GitHub Action and release notes. For
what comes next, see the [Roadmap](#roadmap).

---

# Installation

## User Installation

Choose the tool you already have:

| With | Install | Update |
|------|---------|--------|
| [pipx](https://pipx.pypa.io) | `pipx install diffsage` | `pipx upgrade diffsage` |
| [uv](https://docs.astral.sh/uv/) | `uv tool install diffsage` | `uv tool upgrade diffsage` |
| [Homebrew](https://brew.sh), on macOS and Linux | `brew install gunithar/tap/diffsage` | `brew upgrade diffsage` |

pipx needs Python 3.12 or newer on your computer; uv and Homebrew bring their own. Homebrew
builds DiffSage on your computer, which takes a few minutes, and gets a new version up to a
day after PyPI ([the tap](https://github.com/GunithaR/homebrew-tap)).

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
whose first line `# <title>` is the release title. Preview the notes of any version that
has a changelog section, for example the latest release:

```bash
python scripts/release_notes.py v1.6.0 --notes release-notes.md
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
5. **Command-line flags** on `commit`, `pr` and `release-notes --overview`, for one run. They are never saved.

`diffsage config list` shows the resolved values and which of these places were used;
add the same flags to preview a run, for example `diffsage config list --model gemini-2.5-pro`.
`diffsage config show` lists every setting and [commit rule](#commit-rules) with the place
that set it: `default`, a config file, a `DIFFSAGE_*` variable, a flag, or a commitlint
rule such as `commitlint.config.js (scope-enum)`.

| Setting | Config file | Environment variable | Flag | Default | Allowed |
|---------|-------------|----------------------|------|---------|---------|
| `provider` | `[ai] provider` | `DIFFSAGE_PROVIDER` | `--provider` | `gemini` | `gemini`, `openai-compatible` |
| `model` | `[ai] model` | `DIFFSAGE_AI_MODEL` | `--model` | `gemini-3.5-flash-lite` | any model the provider offers |
| `base_url` | `[ai] base_url` | `DIFFSAGE_BASE_URL` | `--base-url` | none | the address of an OpenAI-compatible server; not in `.diffsage.toml` |
| `credential_profile` | `[ai] credential_profile` | `DIFFSAGE_CREDENTIAL_PROFILE` | `--profile` | `default` | a profile stored with `auth set --name` |
| `max_output_tokens` | `[ai] max_output_tokens` | `DIFFSAGE_MAX_OUTPUT_TOKENS` | | `1000`; 4000 for `openai-compatible` | 1–65536 |
| `max_diff_characters` | `[ai] max_diff_characters` | `DIFFSAGE_MAX_DIFF_CHARACTERS` | | `100000`; 30000 for `openai-compatible` | 1000–1000000 |
| `timeout` | `[network] timeout` | `DIFFSAGE_TIMEOUT` | `--timeout` | `30` (seconds); 180 for `openai-compatible` | 1–600 |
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

`base_url` is the one setting `.diffsage.toml` may not hold: it decides where your code and
your API key are sent, so a repository you clone cannot choose it. DiffSage stops with an
error if one tries.

Change files from the command line with `config set` (repository file with `--local`,
global file with `--global`), and remove a value with `config unset`:

```bash
diffsage config get model
diffsage config set timeout 90 --local
diffsage config unset timeout --local
```

## Commit Rules

A team's commit message rules go in the `[commit]` section of the repository's
`.diffsage.toml`, committed with the code, so every machine applies the same ones.
`diffsage commit --check` and the `commit-msg` hook reject a message that breaks them and
list every rule it breaks at once.

`diffsage init` writes a starter `.diffsage.toml` at the repository root with every rule
explained and commented out, so it changes nothing until you uncomment a rule. It never
overwrites an existing file.

```toml
# .diffsage.toml
[commit]
types = ["feat", "fix", "docs", "chore"]   # allowed types
scopes = ["cart", "api", "ui"]             # allowed scopes; leave out for any scope
scope_required = false                     # every message needs a scope
max_subject_length = 72                    # characters in the first line
body_required = false                      # a body after the first line
allow_breaking = true                      # breaking changes (`feat!:`) are allowed
breaking_needs_footer = false              # `!` needs a "BREAKING CHANGE: ..." line
ticket_pattern = "SHOP-[0-9]+"             # a regular expression
ticket_required = false                    # every message mentions a ticket
```

Every rule is optional. Without any, a message only has to follow Conventional Commits:
the 11 standard types, any scope, no length limit.

The AI drafts by the same rules: `diffsage commit` and the `prepare-commit-msg` hook put
them in the prompt, check the draft with the same check as `commit-msg`, and ask the AI
once more if it broke one. With `ticket_required`, the ticket comes from the branch name
(`feature/SHOP-42-cart` gives `SHOP-42`), and DiffSage adds `Refs: SHOP-42` itself if the
draft leaves it out. `diffsage commit` never commits a message that breaks the rules:
`Y` says why and asks again, and `--yes` stops with exit code 9.

The rules come only from config files. A repository with rules of its own (a `[commit]`
section, or a commitlint configuration) uses exactly those on every machine; the
`[commit]` rules in your global config file apply only in repositories without any.
`DIFFSAGE_*` variables and flags never change them, so no one loosens a team's rules for
one commit.

### With commitlint

A repository that already uses [commitlint](https://commitlint.js.org) keeps one rule
set: DiffSage reads the rules from its commitlint configuration (`commitlint.config.js`,
`.commitlintrc.json` and the other names commitlint reads, or `package.json`). It asks
the repository's own commitlint (`node_modules/.bin/commitlint --print-config json`), so
every file format and preset is read as commitlint reads it. Without commitlint
installed, a JSON configuration or `package.json` is read directly, with
`@commitlint/config-conventional` built in; any other one needs `npm install` first.

DiffSage applies these commitlint rules when they are errors (level 2):

| commitlint | DiffSage |
|------------|----------|
| `type-enum` | `types` |
| `scope-enum` | `scopes` |
| `scope-empty: never` | `scope_required` |
| `header-max-length` | `max_subject_length` |
| `body-empty: never` | `body_required` |

commitlint still checks its other rules (such as `subject-case`) wherever the team runs
it; DiffSage does not. With commitlint, `.diffsage.toml` holds only what commitlint
lacks: `ticket_pattern`, `ticket_required`, `allow_breaking` and
`breaking_needs_footer`. Setting one of the five rules above there too is an error, so the
two never disagree.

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

# Using a Local Model or Your Company's AI Endpoint

The `openai-compatible` provider sends your diff only to the server you name in `base_url`:
a model on your own computer, a server your company runs, or its AI gateway. Any server
with OpenAI's chat completions API works. Three settings choose it.

**Ollama, on your own computer.** No API key, and it works with no internet connection:

```bash
diffsage config set provider openai-compatible
diffsage config set base_url http://localhost:11434/v1
diffsage config set model gemma4:12b
```

Download the model first with `ollama pull gemma4:12b`. It needs about 8.4 GB of free
memory; on a laptop with 16 GB (Apple M5) it took 9 seconds for a small commit and 40 for a
large pull request. Give Ollama a context length of at least 16k in its settings; its
default on such a laptop is 4k, less than the prompt of a large diff.

**A server your company runs**, such as vLLM, with the key it was started with, if any:

```bash
diffsage config set provider openai-compatible
diffsage config set base_url https://ai.example.com/v1
diffsage config set model your-model-name
```

**A company gateway**, such as LiteLLM or Azure OpenAI, set the same way, plus its key,
entered at a hidden prompt:

```bash
diffsage auth set openai-compatible
diffsage config set base_url https://your-resource.openai.azure.com/openai/v1
diffsage config set model your-deployment-name
```

`diffsage doctor` then checks that the server answers and has the model.

Without a `timeout`, `max_output_tokens` or `max_diff_characters` of your own, this provider
uses values that suit a local model (see the [settings table](#configuration)). A fast
company server can take larger diffs: raise `max_diff_characters`.

## Switching Between Models

DiffSage uses one model per run: the current `provider` and `model`. It never falls back
to another one, so if your local server is stopped the command fails, and your code is not
sent to a cloud provider instead. API keys are stored per provider, so both stay set up.

`provider` and `model` belong together; change both. For one run:

```bash
diffsage commit --provider gemini --model gemini-3.5-flash-lite
```

With the Git hooks, `git commit` takes no DiffSage flags; use variables:

```bash
DIFFSAGE_PROVIDER=gemini DIFFSAGE_AI_MODEL=gemini-3.5-flash-lite git commit
```

A repository's `.diffsage.toml` overrides your own config file, `provider` and `model`
included. If your code must only ever go to your own server, set `DIFFSAGE_PROVIDER` and
`DIFFSAGE_AI_MODEL` in your shell profile: variables win over a repository's file.
`diffsage config show` lists the model in use and what chose it.

---

# What Is Sent to the AI Provider

`diffsage commit` and `diffsage pr` send your Git diff to the configured AI provider. Before
anything is sent, DiffSage:

- omits the contents of files that usually hold secrets (`.env`, `.env.*`, `*.pem`, `*.key`,
  SSH keys, `.npmrc`, ...); `.env.example`-style templates are sent with their values redacted
- omits lockfile contents (`package-lock.json`, `poetry.lock`, `uv.lock`, ...)
- replaces values that look like credentials with `[REDACTED]`: Google, GitHub, AWS, Slack,
  OpenAI and Anthropic keys, private key blocks, and `key = "value"` style secret assignments
- limits the diff to `max_diff_characters`, keeping whole files and listing any that are left out

`diffsage pr` also sends the names of the files the branch changes and, as testing
evidence, the result of the GitHub Actions runs for the pushed commit (passed, failed or
still running, and the run's link).

`diffsage release-notes --overview` sends no diff, only the commit list it prints (the
commits' first lines and `BREAKING CHANGE:` texts), with values that look like credentials
replaced. Without `--overview`, nothing is sent.

Whenever something is removed, DiffSage prints a `!` notice, so nothing is hidden silently.
This is a safety net, not a guarantee: review what you stage, and keep secrets out of
your repository.

---

# Quick Start

To use a model on your own computer, with no API key, see
[Using a Local Model or Your Company's AI Endpoint](#using-a-local-model-or-your-companys-ai-endpoint).
For Gemini, the default, set up your credential. DiffSage asks for the API key at a hidden prompt, so it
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

Open a pull request for the current branch (see
[Pull Request Workflow](#pull-request-workflow) for every step it checks):

```bash
diffsage pr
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
| `diffsage config show` | Display every setting and commit rule, and where each one came from |
| `diffsage config get` | Display the value of a configuration setting |
| `diffsage config set` | Update a configuration setting |
| `diffsage config unset` | Remove a configuration setting |
| `diffsage auth set` | Store a provider credential |
| `diffsage auth get` | Display a credential with the API key masked |
| `diffsage auth list` | List configured credentials |
| `diffsage auth unset` | Remove a provider credential |
| `diffsage check-commits <base>..<head>` | Check every commit in a range against the commit rules, without the AI |
| `diffsage release-notes <old>..<new>` | Write release notes from the commits between two tags |
| `diffsage init` | Write a commented `.diffsage.toml` with the commit rules, ready to uncomment |
| `diffsage hooks install` | Add DiffSage's Git hooks to this repository (see [Git Hooks](#git-hooks)) |
| `diffsage hooks uninstall` | Remove DiffSage's Git hooks, putting back any hook they kept |

`commit` and `pr` take the same options:

| Option | What it does |
|--------|--------------|
| `--yes`, `-y` | Accept the result without asking: commit, or create the pull request |
| `--dry-run` | Show the result, change nothing, and do not ask |
| `--json` | Print the result as one JSON document on stdout ([docs/automation.md](docs/automation.md)) |
| `--verbose`, `-v` | Show on stderr what DiffSage decided and how long each step took |
| `--provider`, `--model`, `--base-url`, `--profile`, `--timeout`, `--max-retries` | Override a setting for this run only (see [Configuration](#configuration)) |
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

DiffSage never runs your tests. The draft's testing section reports what is known
instead: the test files the branch adds or changes, and the GitHub Actions result for the
pushed commit (passed, failed or still running, with a link to the run). It says tests
passed only when CI did. CI that runs on pull requests has no result yet when the draft
is written, so the draft says instead that CI runs once the pull request is opened and
shows on its Checks tab (DiffSage reads the base branch's `.github/workflows`). With no
evidence at all, it says "Not tested yet: add how you tested this before merging.", so
the author fills it in rather than leaving a gap.

**Edit** opens the draft in your editor as Markdown, exactly as GitHub will show it: the
title on the first line, written as `# <title>`, then the body. An edit DiffSage cannot
read (no title line, or an empty body) is kept, and the next Edit reopens it.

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

# Git Hooks

With DiffSage's hooks, plain `git commit` does the work of `diffsage commit`:

1. `prepare-commit-msg` drafts a message from the staged changes and opens your editor
   with it. Keep it, change it, or delete it to cancel the commit.
2. `commit-msg` checks the message you saved, with no AI and no API key, and cancels the
   commit with the reason if it breaks the rules (see
   [Checking Commit Messages](#checking-commit-messages)). After a draft, it shows the
   message being committed.

A commit that already has a message gets no draft: `-m`, `-F`, `--fixup`, `--amend`,
`-c`/`-C`, a commit template, merges, squashes and reverts. Editors' commit boxes, such
as VS Code's, pass their message the same way, so they get the check but no draft. If
the draft cannot be made (no API key, the AI unreachable), DiffSage says why and the
editor opens empty.

Only a message that breaks the rules stops a commit. DiffSage's own problems never do: a
bug, an unreadable message file, or a broken or missing install is shown as a warning, and the
commit goes ahead.

Install them in a repository, once:

```bash
diffsage hooks install
```

They go where Git runs hooks from, `core.hooksPath` included. A hook already there is
kept as `<hook>.pre-diffsage` and still runs first. `diffsage hooks uninstall` removes
DiffSage's hooks and puts that hook back.

### Turning the draft off

The draft asks the AI on every plain `git commit`. Turn it off, and the editor opens
empty while the check still runs:

| For | How |
|-----|-----|
| One commit | `DIFFSAGE_DRAFT=off git commit` |
| You, in every repository | `[hooks]` `draft = false` in your global config file |
| Everyone in a repository (no code sent to an AI) | `[hooks]` `draft = false` in `.diffsage.toml` |
| A repository, from the start | `diffsage hooks install --check-only` installs only the check |

Off anywhere wins: nothing turns the draft back on over another place's "off".
`diffsage config show` says where it was turned off. The check has no off switch of its
own: `git commit --no-verify` skips it for one commit, and CI checks every commit anyway.

If the repository uses a hook manager, add DiffSage to it instead: `diffsage hooks
install` stops and says so, because the manager would replace or skip DiffSage's hooks.

## Using DiffSage with pre-commit

In `.pre-commit-config.yaml`:

```yaml
default_install_hook_types: [pre-commit, prepare-commit-msg, commit-msg]
repos:
  - repo: https://github.com/GunithaR/DiffSage
    rev: v1.8.0
    hooks:
      - id: diffsage-draft
      - id: diffsage-check
```

Then run `pre-commit install`. pre-commit installs DiffSage itself; the draft uses the
API key stored with `diffsage auth set` or `DIFFSAGE_API_KEY`. Keep only
`diffsage-check` for the check alone.

## Using DiffSage with husky

DiffSage must be installed on each developer's machine (`pipx install diffsage`). Create
two files:

`.husky/prepare-commit-msg`

```sh
diffsage hooks run prepare-commit-msg "$1" "$2" "$3"
```

`.husky/commit-msg`

```sh
diffsage hooks run commit-msg "$1"
```

## Using DiffSage with lefthook

DiffSage must be installed on each developer's machine (`pipx install diffsage`). In
`lefthook.yml`:

```yaml
prepare-commit-msg:
  commands:
    diffsage:
      run: diffsage hooks run prepare-commit-msg {0}
commit-msg:
  commands:
    diffsage:
      run: diffsage hooks run commit-msg {1}
```

Then run `lefthook install`. Use `{0}` for `prepare-commit-msg`, not `{1} {2} {3}`:
lefthook passes a missing argument as the text `{2}`, and DiffSage would then never
draft.

---

# Checking Commit Messages

`diffsage commit --check <file>` checks a commit message against Conventional Commits
without calling the AI, so it needs no API key or configuration. It reads the message the
way Git will commit it (comment lines and the `git commit -v` diff are ignored), accepts
messages Git writes itself (merges, reverts, `fixup!` and `squash!` commits) as they are,
and exits with code 9 when the message does not follow the rules:

- the first line is `<type>[(scope)][!]: <subject>`, with a Conventional Commits type
- a blank line separates the first line from the body
- the repository's own rules, if it has any (see [Commit Rules](#commit-rules))

To check every commit, install the hooks (see [Git Hooks](#git-hooks)).

In CI, check the latest commit through standard input:

```bash
git log -1 --format=%B | diffsage commit --check -
```

---

# Release Notes

`diffsage release-notes` turns the commits between two tags into Markdown:

```bash
diffsage release-notes v1.6.0..v1.7.0 > notes.md
```

The notes have these parts, and a part with nothing to say is left out:

| Part | Where it comes from |
|------|---------------------|
| Title | `--title "Shop v1.7.0: checkout"` |
| Overview | The AI, only with `--overview` |
| Highlights | The five scopes with the most new features, each described by its first one |
| Changes by type | Every commit, with its hash |
| Compatibility | `requires-python` in `pyproject.toml` or `engines.node` in `package.json`, as they are in the new release, and what they were if they changed |

Each commit goes into a section by its type: breaking changes first, then features, fixes,
performance, reverts, documentation and maintenance. Your team's own types get a section
each, and commits that do not follow Conventional Commits are listed under "Other changes".
The text of a `BREAKING CHANGE:` line is shown under its commit. Merge commits are left
out, and so are a commit and its revert when both are in the range. The grouping uses no AI
and no API key: the same commits always give the same notes.

Add `--overview` for a short opening paragraph written by the AI:

```bash
diffsage release-notes v1.6.0..v1.7.0 --overview > notes.md
```

The AI is sent only the commit list, never your code, and only writes that paragraph: it
cannot add, change or remove anything in the sections. Check the paragraph before you
publish. `--provider`, `--model` and the other one-run settings work as for `commit`.

To write the notes before the tag exists, end the range with `HEAD`:

```bash
diffsage release-notes v1.7.0..HEAD --title "Shop v1.8.0: faster search" > notes.md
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

In GitHub Actions, check every commit of a pull request against the repository's commit
rules with DiffSage's action. It needs no API key, and lists every commit that breaks a
rule:

```yaml
on: pull_request

jobs:
  commit-messages:
    runs-on: ubuntu-latest
    permissions:
      contents: read
      pull-requests: write   # for the comment
    steps:
      - uses: actions/checkout@v5
      - uses: GunithaR/DiffSage@v1.8.0
```

The result shows as the check's pass or fail, as a table in the run's job summary, and,
when a commit breaks a rule, as one comment on the pull request listing each commit and
what to fix. The same comment is updated on every push, until it says all commits pass.
A pull request from a fork gets a read-only token, so it gets no comment; the job
summary still has the report. Set `comment: false` to turn the comment off.

The action reads the rules from the pull request's own files (`.diffsage.toml`, or a
commitlint configuration; a JavaScript one needs an `npm ci` step before it). A rule
change is part of the pull request's diff; protect the rule files with CODEOWNERS so it
needs a reviewer. Anywhere else, `diffsage check-commits origin/main..HEAD` does the
same check, exiting with code 9 when a commit breaks the rules.

And from a script, generate a commit message without committing, and read it:

```bash
DIFFSAGE_API_KEY="$GEMINI_API_KEY" diffsage commit --dry-run --json
```

`diffsage doctor --json` checks the whole setup (Git, configuration, API key, your own AI server, GitHub CLI)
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

For example, in a script:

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
| `docs/coding-agents-windows.md` | Setting DiffSage up on Windows for a coding agent, step by step |
| `docs/changelog.md` | Project changes and milestones |
| `docs/adrs/ADR-*` | Architecture Decision Records (ADRs) |
| `CONTRIBUTING.md` | Setting up, the checks, and how changes are merged |
| `SECURITY.md` | Reporting a vulnerability privately |

---

# Roadmap

The planned features are all in place, and [measured on real commits](#how-well-it-works).
Next is what people outside the project find when they use it.

Not planned: merge and conflict assistance, repository summaries and branch naming. Coding
agents do these better with the whole codebase as context ([ADR-015](docs/adrs/ADR-015-team-workflow-policy-positioning.md)).

Every feature must serve the project's purpose:

> **Make every commit and pull request follow the same rules, reliably and cheaply,
> inside the normal Git workflow.**

---

# Using DiffSage from AI Agents and Tools

An agent or tool that commits or opens pull requests can call DiffSage instead of
re-implementing those steps, and the team's rules then apply to its work too:

- `--yes` or `--dry-run`, so it never waits for an answer
- `--json`, for one result to read, with messages on stderr
- exit codes that say what failed, so it can react without parsing messages

See [Using DiffSage in Scripts and CI](#using-diffsage-in-scripts-and-ci) and
[docs/automation.md](docs/automation.md).

An agent that writes its own messages needs only the check, with no API key: step by step in
[Using DiffSage with a Coding Agent on Windows](docs/coding-agents-windows.md).

---

# Design Principles

- **Git stays the source of truth.** Every change is made by a normal Git or GitHub CLI
  command; DiffSage never edits the repository behind Git's back.
- **AI drafts, people decide.** Nothing is committed or created until you confirm it, or
  ask for it explicitly with `--yes`.
- **The same result every time.** Fixed steps and a strict output format, so a team gets
  consistent commits and pull requests whoever runs it.
- **Secrets stay home.** Only what a draft needs is sent, after redaction, and keys never
  appear in output or logs.
- **Reliability over cleverness.** Check before acting, fail early with a clear message
  and an exit code, and never leave a half-finished change.
- **People and automation alike.** Every command works the same at a terminal, in a git
  hook and in CI.

Features that do not serve these principles are out of scope.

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