# Changelog

## [Unreleased]

## [1.8.1] - 2027-01-01

DiffSage can be installed with Homebrew, and its Git hooks keep working after a Homebrew upgrade.

### Upgrade notes

- If you installed DiffSage 1.8.0 with Homebrew and its Git hooks with it, run `diffsage hooks install` once more in each repository (with `--check-only` if you used it before). Installs with pipx or uv need nothing.

### Added

- DiffSage can be installed with Homebrew on macOS and Linux: `brew install gunithar/tap/diffsage`. [The tap](https://github.com/GunithaR/homebrew-tap) follows each release on PyPI by itself.

### Fixed

- After `brew upgrade`, the Git hooks could no longer find DiffSage in some editors, and commits went unchecked without a word. The hooks now use the path Homebrew keeps for the newest version.
- A hook that cannot find DiffSage at all says so, instead of doing nothing silently. The commit still goes ahead.

## [1.8.0] - 2027-01-01

DiffSage drafts with the AI model you choose: one on your own computer, your company's server, or Gemini as before. It can write release notes from your commits, and its messages are now measured on 50 real commits.

### Added

- The `openai-compatible` provider drafts with any server that speaks OpenAI's chat completions API: a local model (Ollama, LM Studio), a self-hosted server (vLLM) or a company gateway. Set its address with `base_url` (`DIFFSAGE_BASE_URL`, `--base-url`). An API key is sent if you stored one and is not needed otherwise. A request to your own computer ignores `HTTP_PROXY`, so it stays on it. A local model loads for its first reply and may reason first, so this provider's defaults are a 180-second `timeout`, 4000 `max_output_tokens` and 30000 `max_diff_characters`. The model is asked not to reason first, which took a 12B model on a laptop two minutes per message.
- `diffsage doctor` checks an `openai-compatible` server: that it answers at `base_url` and has the configured model, and says how to fix what is missing.
- `base_url` is refused in a repository's `.diffsage.toml`: it decides where your code and API key are sent, so a cloned repository cannot choose it.
- `diffsage release-notes <old>..<new>` writes release notes from the commits between two tags, as Markdown on stdout. Commits are grouped by type with breaking changes first, using no AI; merge commits, and a commit together with its revert, are left out.
- The notes open with Highlights, the scopes with the most new features, and end with Compatibility, the Python or Node.js version the release needs and whether that changed. `--title` adds a title.
- `diffsage release-notes --overview` adds an opening paragraph written by the AI. It is sent only the commit list, never code, and cannot change the sections.
- A showcase site, https://gunithar.github.io/DiffSage/, with real examples, the measured results and a checker that runs DiffSage's own code in the browser. `scripts/build_site.py` builds it from the repository's files.
- An evaluation on 50 real commits from four public projects, in `evaluation/`: the scripts, every message and every judgement. The README and the site show the results, and tests keep the numbers equal to the files.
- A step-by-step guide for people whose commits are written by a coding agent on Windows: `docs/coding-agents-windows.md`.

### Fixed

- With no internet connection, or when Gemini did not answer in time, DiffSage said only "An unexpected error occurred" and did not retry. It now says Gemini could not be reached or how to wait longer, retries like any other outage, and exits with code 6.

### Development

- CI runs the installed hooks with real `git commit` runs on Windows too. Those tests were skipped there, so the hooks had only been proven on macOS and Linux.

## [1.7.1] - 2026-12-21

The GitHub Action can be listed on the GitHub Marketplace.

### Fixed

- The action's description was 169 characters; the Marketplace takes fewer than 125, so v1.7.0 could not be published there. It is shorter now, and a test keeps it under the limit.

## [1.7.0] - 2026-12-21

DiffSage becomes a team tool: Git hooks bring the AI draft and the commit check into plain `git commit`, a repository's commit rules live in `.diffsage.toml` or its existing commitlint configuration, and a GitHub Action checks every commit of a pull request. `diffsage pr` edits drafts as Markdown and fills the testing section from real evidence.

### Upgrade notes

- The `ask` command was removed. It sent any question to the AI, which made DiffSage a chat tool, and chat is out of scope for a Git workflow tool (ADR-009). `diffsage ask` now fails with "No such command 'ask'" (exit code 2); `commit` and `pr` are unchanged.

### Added

- A GitHub Action (`uses: GunithaR/DiffSage@<version>`) checks every commit of a pull request against the repository's commit rules, with no AI and no API key; it installs the DiffSage of its own tag. It writes a report table to the job summary and keeps one comment on the pull request listing each failing commit and what to fix, updated on every push (`check-commits --summary FILE` and `--comment-on PR`). `diffsage check-commits <base>..<head>` does the same check anywhere, lists every commit that breaks a rule rather than stopping at the first, and exits with code 9 (`--json` for scripts). DiffSage's own CI now runs the action on its pull requests.
- `diffsage pr` fills the draft's testing section from evidence instead of writing "Testing status was not provided.": the test files the branch adds or changes, and the GitHub Actions result for the pushed commit, read with `gh run list` (passed, failed or still running, with a link); when CI runs on pull requests, which has no result before the pull request exists, it says CI runs once the pull request is opened, naming the workflows from the base branch's `.github/workflows`. DiffSage still runs no tests, and says tests passed only when CI did. With no evidence, the section says "Not tested yet: add how you tested this before merging." If GitHub cannot be asked, the pull request is still created.
- Team commit rules in the `[commit]` section of the repository's `.diffsage.toml`: allowed types and scopes, a required scope, a first-line length limit, a required body, whether breaking changes are allowed and must say what breaks, and a ticket pattern that every message must mention. `diffsage commit --check` and the `commit-msg` hook apply them and list every broken rule at once, saying which file the rules came from. A repository with rules of its own uses exactly those on every machine; the global config file's rules apply only in repositories without any, and `DIFFSAGE_*` variables and flags never change the rules. Without a `[commit]` section nothing changes: plain Conventional Commits, no length limit.
- A repository that uses commitlint keeps one rule set: DiffSage reads its commitlint configuration (any file commitlint reads, or `package.json`) through the repository's own commitlint, or reads a JSON configuration directly when commitlint is not installed, and applies `type-enum`, `scope-enum`, `scope-empty`, `header-max-length` and `body-empty`. `.diffsage.toml` then adds only what commitlint lacks (the ticket and breaking-change rules); repeating a commitlint rule there is an error.
- `diffsage config show` lists every setting and commit rule with the place that set it (`default`, the global file, `.diffsage.toml`, a `DIFFSAGE_*` variable, a flag, or the commitlint rule it came from), and names the commitlint rules DiffSage does not apply. It takes the same flags as `config list`, to preview a run.
- The AI drafts by the repository's commit rules: `diffsage commit` and the `prepare-commit-msg` hook put them in the prompt, check the draft with the same check as `commit-msg`, and ask once more when it breaks one or cannot be used (such as a type the rules do not allow; the allowed types are always in the prompt). The team's own types (such as `hot-fix`) are accepted in AI replies. With `ticket_required`, the ticket is taken from the branch name and added as a `Refs:` line if the draft leaves it out. `diffsage commit` never commits a message that breaks the rules: `Y` explains and asks again, and `--yes` exits with code 9, committing nothing.
- `diffsage init` writes a starter `.diffsage.toml` at the repository root: every commit rule explained and commented out, so nothing changes until the team uncomments one. In a repository with commitlint, it offers only the ticket and breaking-change rules. It never overwrites an existing file.
- The hook's AI draft can be turned off while the check keeps running: `DIFFSAGE_DRAFT=off` for one commit, `[hooks] draft = false` in the global config file for one person or in `.diffsage.toml` for a whole repository, and `diffsage hooks install --check-only` to install only the check. Off anywhere wins; `diffsage config show` says where it was turned off.
- `diffsage hooks install` adds DiffSage's `prepare-commit-msg` and `commit-msg` hooks to the repository, in the folder Git runs hooks from (`core.hooksPath` included, and shared by worktrees); `diffsage hooks uninstall` removes them. A hook that was already there is kept as `<hook>.pre-diffsage`, still runs first, and is put back on uninstall; a hook DiffSage did not write is never overwritten or deleted. If DiffSage cannot be found when the hook runs, the commit goes ahead.
- With the hooks installed, a plain `git commit` opens the editor with a message DiffSage drafted from the staged changes, above Git's usual comments; after the editor closes, the message being committed is shown in the same panel as `diffsage commit`. A comment under the draft says how to cancel: delete the message, as closing the editor without saving still commits the draft. Commits that already have a message are left alone: `-m`, `-F`, `--fixup`, `--amend`, `-c`/`-C`, a commit template, merges, squashes and reverts, as is a message another hook wrote first (seen before the AI is asked, so no draft is made only to be thrown away). If the draft cannot be made (no API key, the AI unreachable or its reply unusable), DiffSage says why and the editor opens empty as before.
- With the hooks installed, `git commit` cancels a commit whose message does not follow Conventional Commits, says why, and says how to fix the message without retyping it (`git commit -e -F .git/COMMIT_EDITMSG`). It is the same check as `diffsage commit --check`, with no AI and no API key. Messages Git writes (merges, reverts, `fixup!`, `squash!`) pass, and an empty message is left to Git.
- DiffSage works with the hook managers teams already use: a `.pre-commit-hooks.yaml` (hooks `diffsage-draft` and `diffsage-check`) adds it to the pre-commit framework in two lines, and the README shows the setup for husky and lefthook. For pre-commit, which passes the message's source in `PRE_COMMIT_COMMIT_MSG_SOURCE` rather than as an argument, `git commit -m` still gets no draft. `diffsage hooks install` stops in a repository whose hooks pre-commit, husky or lefthook manage, and points to that setup, instead of writing hooks the manager would replace or skip.
- DiffSage's hooks never stop a commit because of DiffSage's own problem: only a message that breaks the rules does (exit code 9). A bug, an unreadable message file, a hook set up with the wrong arguments, or a DiffSage install too broken to start is shown as a warning, and the commit goes ahead. This holds for `diffsage hooks install` and for pre-commit, husky and lefthook.
- `--verbose` (`-v`) for `diffsage commit` and `diffsage pr` shows on stderr what DiffSage decided and how long each step took: where the settings came from, which API key profile was used, the diff size and how many secrets were redacted, the AI request size, each attempt with its time and tokens, and for `pr` the base branch and the Git and GitHub checks. It never shows the diff, the prompt, the AI's reply or a key, and it leaves stdout unchanged, so it works with `--json`. `diffsage -v` is still the version.
- Python 3.13, 3.14 and 3.15 are supported. Before, `pipx install diffsage` refused any Python newer than 3.12.

### Changed

- The log file is rotated at about 1 MB, keeping three older files, instead of growing forever. With `log_level` set to `DEBUG`, it also keeps the `--verbose` details.
- `httpx` and `PyYAML` are no longer installed as DiffSage's own dependencies; DiffSage never used them directly (`google-genai` still brings in `httpx` for itself).
- DiffSage is now described as a Git workflow policy layer with AI drafting, for teams (ADR-015): the README, the package summary on PyPI, `docs/vision.md` and ADR-009 say so, and the README answers "Why DiffSage instead of a coding agent?". The roadmap now lists Git hooks, team policy, a GitHub Action, local models and release notes; merge assistance, repository summaries and branch naming were dropped.
- The README documents every setting in one table (config file key, environment variable, flag, default, allowed values), the API key order, the options of `commit` and `pr`, and using DiffSage in scripts and CI, with a GitHub Actions example that checks every commit of a pull request.

### Fixed

- Editing a pull request draft (`diffsage pr`, then E) opens it as Markdown, exactly as GitHub shows it: the title as `# <title>` on the first line, then the body. It was JSON, so a body filled in from the repository's pull request template came as one long line full of `\n`. An edit that cannot be read is kept, and the next E reopens it, instead of being lost.
- On Windows, the log file was written in the system's ANSI code page instead of UTF-8.
- A problem writing the log file (for example, Windows rotating it while another DiffSage run holds it) no longer prints a logging traceback in the middle of a command.
- README examples that did not work as written: a placeholder clone URL, a `cd` into the wrong folder name, a release-notes preview for a version without a changelog section, and two different names for the same API key variable. Every command example has been run as written.
- The README said the default request timeout is 60 seconds; it is 30. It also did not mention `DIFFSAGE_API_KEY` or `DIFFSAGE_CREDENTIAL_PROFILE`.
- The pull request flow diagrams showed GitHub being checked after the draft was written; it is checked before the AI is called.
- ADR-010 said `DIFFSAGE_API_KEY` is no longer read; it is, and it takes precedence over the stored key.

### Development

- A changelog-only, ADR-only or other docs-only change no longer runs CI, and a new push to a pull request cancels its outdated run. `README.md` and `docs/automation.md` still run CI, because tests read them.
- CI tests Python 3.12 to 3.15 on Linux, and 3.12 and 3.15 on macOS and Windows.
- CI fails when branch coverage drops below 95% (97.9% now); the README shows CI and coverage badges, and a test keeps the coverage badge equal to the enforced threshold.
- Pushing a version tag now also creates the GitHub Release, with notes from `docs/releases/<tag>.md` or the version's changelog section (Overview, its sections, Compatibility). The release stops before PyPI when the changelog has no section for the version, and every pull request checks that the current version has one.
- Commands get their objects from one composition root (`commands/wiring.py`) instead of building them each time; their unit tests replace one function instead of patching up to 13 classes.
- mypy checks every module: the exemption list for the `auth` and `config` views is gone, and `scripts/` is checked too.
- Package metadata uses an SPDX license expression (`license = "MIT"`), which setuptools will require from February 2027.
- Removed empty modules (`logging/formatter.py`, `storage/base.py`, the `prompts` package) and commented-out logging code.
- A change that touches only documentation read by tests (`README.md`, `docs/automation.md`, `docs/changelog.md`) runs one quick "Docs checks" job instead of the full matrix, and a change to the contributing files, ADRs or other docs read by nothing runs no CI. `scripts/ci_changes.py` decides, and when in doubt runs everything; tests keep its lists equal to the workflow's and require every test that reads the repository to run in the quick job.
- `CONTRIBUTING.md`, `SECURITY.md` (private vulnerability reporting), `CODE_OF_CONDUCT.md`, bug and feature issue forms, and a pull request template, which `diffsage pr` fills in for this repository.
- `docs/conventions.md` covers the layers, errors, output, logging, configuration and testing as the code does them today.
- New ADRs record decisions that shipped without one: shared error handling and exit codes (ADR-012), non-interactive mode (ADR-013) and structured AI output (ADR-014). Every ADR has a Status section; ADR-003 records that the storage layer was built without its planned common abstraction.
- Each changelog version links to its changes on GitHub, the release notes leave those links out, and a test checks that every version has its link.
- Tests keep the README's settings table equal to the code.


## [1.6.0] - 2026-12-14

An automation release: DiffSage now runs where nobody answers prompts. Git hooks, scripts
and CI get `--yes` and `--dry-run`, JSON output, an exit code for each kind of failure,
a commit message check that needs no AI, per-run settings, and a `doctor` that checks
everything DiffSage needs, all documented as a stable contract.

### Upgrade notes

- Failures now exit with a code for each kind of problem (2–9, and 130 for Ctrl+C) instead of always 1. Scripts that tested for exactly 1 should test for any non-zero code, or use the codes listed in `docs/automation.md`.
- Without a terminal (CI, git hooks, pipes), `diffsage commit` and `diffsage pr` stop at once with exit code 2 unless `--yes` or `--dry-run` is given. Before, they called the AI and then failed, or waited forever for an answer.
- `diffsage doctor` exits with a non-zero code when a check fails (the code of the first failure), so it can be used as a CI check. Its output lists each check with how to fix it.
- `diffsage auth` commands no longer stop when an unrelated configuration file is broken; the commands that use the configuration still report it.

### Added

- `--yes` (`-y`) and `--dry-run` for `diffsage commit` and `diffsage pr`, to accept the result without asking, or only show it.
- `--json` for `commit`, `pr`, `config list`, `config get`, `auth list` and `doctor`: one JSON document on stdout, with messages for people on stderr. Failures are JSON too, with the exit code and its name.
- `diffsage commit --check <file>` (or `-` for standard input) checks a commit message against Conventional Commits without calling the AI, so it needs no API key. It reads the message the way Git will commit it, accepts merge, revert, fixup and squash messages as written, and exits with code 9 when the message breaks the rules. It is made for the `commit-msg` git hook and CI.
- Per-run configuration flags `--provider`, `--model`, `--profile`, `--timeout` and `--max-retries` on `commit`, `pr` and `ask`, the top layer above `DIFFSAGE_*` variables. They are never saved. Add them to `config list` or `config get` to preview a run; `config list` shows them under Sources as "command line".
- `diffsage doctor` checks that Git is installed, that you are inside a repository, that the configuration is valid, that an API key is available, that the credentials file is readable only by you, and that the GitHub CLI is installed and logged in.
- `-V` as a version flag, alongside `-v` and `--version`.
- `docs/automation.md`: the `--json` output of every command and the exit codes, documented as a stable contract for hooks, scripts and CI.

### Changed

- `diffsage pr` checks origin with a single `git fetch` of every branch (pruning branches deleted on origin) instead of several connections, and an unreachable origin is reported with Git's own reason.
- Ctrl+C is reported as "Interrupted." with exit code 130.
- `diffsage doctor` no longer marks an inactive virtual environment as a problem; a pipx install never runs in one.

### Fixed

- Where the output is not UTF-8 (some minimal CI and Docker images), every error crashed with `UnicodeEncodeError` while printing its `✗` symbol. Symbols the output cannot show are now printed as `?`.
- `diffsage pr` seemed to freeze when the SSH key for origin needs a passphrase: the progress spinner added in 1.5.0 erased SSH's "Enter passphrase" question while SSH waited for the answer. Origin is now contacted once per run, with the spinner paused, so the question appears once and stays readable; the spinner then continues on the same line.
- On Windows, a run with no input (standard input from the `NUL` device, as in many CI jobs) was taken for a terminal, so `diffsage commit` and `diffsage pr` went on instead of stopping with exit code 2, and `diffsage auth set` asked for the key instead of reading it from the pipe. DiffSage now asks Windows whether standard input is a real console.
- `diffsage commit --check --help` read a commit message file named `--help`. It now shows the help, and another option given in place of the file name is reported as a usage error.

### Development

- Tests fail if they run the real GitHub CLI; they use the fake one.
- A test requires every DiffSage error to have a deliberate exit code, and keeps the README's exit code table in step with the program.
- A test keeps `docs/automation.md` in step with the real `--json` output, field by field, in both directions.
- CI also type-checks the project as on Windows, so code that only runs on Windows is checked too.


## [1.5.0] - 2026-10-30

An AI-provider and pull-request release: clear messages for every Gemini failure, retries
that respect rate limits, structured pull request drafts, pull requests compared with the
base branch on origin, the repository's own pull request template, and limits you can
configure.

### Upgrade notes

- `diffsage pr` now fetches the base branch from origin before comparing (this updates
  `origin/<base>`, never your local branch). A base branch that exists only locally is
  rejected before the AI is called, because GitHub cannot open a pull request against it.
- If your repository has a `pull_request_template.md`, `diffsage pr` fills it in instead of
  using DiffSage's own sections.
- When your branch and its copy on origin differ, `diffsage pr` now says whether to push,
  pull, or combine diverged branches, and stops before drafting if the branch already has
  an open pull request into the base branch.
- Two new settings, `max_output_tokens` (default 1000) and `max_diff_characters` (default
  100,000), keep the previous limits unless you change them.

### Added

- `max_output_tokens` setting (`[ai] max_output_tokens`, `DIFFSAGE_MAX_OUTPUT_TOKENS`, default 1000, allowed 1–65536) in place of the fixed limit of 1000 tokens on AI replies. `config list` and `doctor` show it.
- `diffsage pr` fills in the repository's own pull request template when it has one (`pull_request_template.md` in `.github/`, the repository root or `docs/`, any letter case, read from the base branch as GitHub does) instead of DiffSage's fixed sections. Headings, their order and checklists are kept; placeholder text and HTML comments are followed as instructions for their section; checkboxes are ticked only when the evidence confirms them.
- `diffsage pr <base>` accepts a base branch that exists only on origin and has never been checked out.
- `max_diff_characters` setting (`[ai] max_diff_characters`, `DIFFSAGE_MAX_DIFF_CHARACTERS`, default 100,000, allowed 1,000–1,000,000) in place of the fixed 100,000-character limit on the diff sent to the AI by `commit` and `pr`. When files are left out to fit, DiffSage says how to raise it.

### Changed

- Rate-limited AI requests (HTTP 429) are retried like provider outages, up to `max_retries` times. DiffSage waits as long as the provider asks, up to 60 seconds; if it asks for longer (typically a used-up daily quota), the command stops at once and says how long to wait. Other retries back off exponentially with random jitter, up to 30 seconds between attempts.
- Pull request drafts are requested in Gemini's JSON output mode with a schema of the draft, so replies arrive as bare JSON in the expected shape.
- Commands start about a third of a second faster: the Gemini SDK is loaded only when a command calls the AI, so `config`, `auth` and `doctor` no longer load it.
- `diffsage pr` compares your branch with the base branch as it is on origin, which is what GitHub shows, fetching it first. This updates `origin/<base>` but never your local branch. If origin cannot be fetched, DiffSage warns and uses the last fetched `origin/<base>`, or your local base branch.
- `diffsage pr` stops before generating a draft when the branch already has an open pull request into the base branch, and shows its URL.
- The pull request risk level is guessed more carefully: paths are matched on whole words (`AUTHORS` is no longer "authentication"), test files are recognised in more languages and folders, tests and documentation about a risky area are not themselves risky, and command-line code is medium rather than high risk. The AI now treats the risk level as a starting point and judges the actual risk from the diff.
- The pull request body is passed to `gh` on standard input instead of the command line, so long bodies work on Windows (32,767-character command-line limit), and `gh` output is read as UTF-8.
- `diffsage pr` shows a spinner from the start, naming each check as it runs ("Checking that origin has …", "Checking GitHub for an open pull request…", "Fetching origin/main…"), instead of several silent seconds. The checks also make three network calls instead of five: origin's branches are listed once and reused, and the separate `gh auth status` call is gone, because the open-pull-request lookup already reports a missing login.
- The notice about values replaced with `[REDACTED]` names the files they were in (never the values), so you can find and check them.

### Fixed

- Every Gemini `INVALID_ARGUMENT` error (for example a prompt over the model's token limit) was reported as a bad API key. Only a rejected key is reported that way now; other errors show Gemini's own explanation.
- A blocked prompt, a reply stopped by Gemini's safety filters, an empty reply, or a reply without usage data crashed with an unexpected error. Each is now reported with a clear message.
- A reply cut off by the output token limit was used as if it were complete, so a half-written message reached the parser. It now stops with an error that says how to raise the limit.
- Pull request drafts wrapped in a ```` ```json ```` code fence, or with a sentence before or after them, were rejected as invalid JSON. The draft inside is now found and validated as usual, including drafts edited by hand.
- `config set timeout -5` (or any negative number) failed with "No such option: -5" instead of explaining which values are allowed.
- In `diffsage pr`, the regenerate spinner never showed the attempt counter, so retries during regenerate looked stuck.
- A stale local base branch made pull request drafts describe commits that were already on origin.
- A base branch that existed only locally was accepted, and `gh pr create` failed at the very end. It is now rejected before the AI is called, with how to fix it.
- Any difference between your branch and its copy on origin was reported as unpushed commits, so DiffSage suggested a push that Git would reject. It now says whether to push, pull, or combine diverged branches, and an unreachable origin is no longer reported as a missing branch.
- Field names that contain a secret-like word were redacted as if they were secrets, for example `"max_output_tokens": "max_output_tokens"`. Identifier values that name such a field are now left alone; random-looking values, and identifiers that do not name one (such as `sk_live_…`), are still redacted.
- Unclear `diffsage pr` errors: two sentences joined without a space when no base branch could be found, two different detached-HEAD messages, a same-branch message that did not name the branch, and an invalid hand-edited draft blamed on the "AI response" without naming the bad fields.

### Development

- The Gemini provider and the AI service are type-checked; they are no longer in the mypy baseline.
- Tests fail if they create a real Gemini client or connect to anything other than this machine.
- AI providers are registered in one place (`providers/factory.py`), and the configuration schema reads the supported names from it, so a new provider needs no changes outside `providers/`.
- The last strict expected-failure test (the regenerate spinner) passes and is a normal regression test; no known-bug tests remain.
- The fake GitHub CLI used by the tests supports `gh pr list` and records pull request bodies received on standard input.


## [1.4.0] - 2026-10-05

A reliability and security release: clear errors instead of crashes, safer credentials,
secrets kept out of AI requests, stricter configuration, and a commit workflow that keeps
your edits.

### Upgrade notes

- `diffsage auth set gemini <KEY>` no longer accepts the key as an argument. Run `diffsage auth set gemini` and enter it at the hidden prompt, or pipe it in from a script: `printf '%s\n' "$KEY" | diffsage auth set gemini`. In CI you can use `DIFFSAGE_API_KEY` instead.
- `.env` files are no longer read. Export `DIFFSAGE_*` variables in your shell, or use the global and repository config files.
- Configuration is validated strictly. Misspelled keys or sections and out-of-range values (for example `max_retries = 999`) that were silently accepted before now stop commands with an error naming the file, setting and value. Run `diffsage doctor` to see the problem, and `diffsage config set` / `config unset` to fix it.
- Commit messages must use a Conventional Commits type (`feat`, `fix`, `docs`, `chore`, …). A message edited to something like `wip: …` is rejected, and your edit is kept so you can correct it.
- On macOS and Linux, an existing credentials file is made readable only by you the first time DiffSage reads it.

### Added

- Diffs are sanitized before they are sent to the AI provider: secret-bearing files and lockfiles are omitted, credential-like values are redacted, and the diff is capped at 100,000 characters. DiffSage prints a notice for everything it removes and tells the AI not to describe the placeholders.
- `credential_profile` setting (and `DIFFSAGE_CREDENTIAL_PROFILE`) to choose which stored credential profile AI commands use. Profiles created with `auth set --name` were previously never used.
- `DIFFSAGE_API_KEY` environment variable as a credential source for CI and containers. It overrides stored credentials, and `auth list`/`auth get` warn when it is set.
- `diffsage auth set` prompts for the API key with hidden input, or reads it from standard input when piped.
- Shared command error handler: every DiffSage error is shown as one `✗` message with a consistent exit code; unexpected errors are logged with a traceback.
- `diffsage doctor` reports an invalid configuration instead of crashing.

### Changed

- The editor for `commit` and `pr` edits is chosen exactly like `git commit` chooses it (`git var GIT_EDITOR`: GIT_EDITOR, core.editor, VISUAL, EDITOR), so both open the same editor.
- Commit messages are passed to `git commit` through stdin instead of `-m` arguments, so long messages work on Windows (32,767-character command-line limit) and Git stores exactly the previewed text.
- Git output and input are always treated as UTF-8, so non-ASCII text is not garbled on Windows.
- `config list` and `config get` show where the resolved values come from (built-in defaults, global file, repository file, environment variables) instead of a single, often wrong, "Location".
- `config set` keeps the case of model names.
- Config files, `DIFFSAGE_*` environment variables and `config set` are validated against one schema: supported provider, non-empty model, timeout 1–600 seconds, max_retries 0–10, a standard log level, and no unknown keys or sections.

### Removed

- `diffsage auth set` no longer accepts the API key as an argument, because it stayed in shell history and was visible to other processes. Enter it at the hidden prompt (`diffsage auth set gemini`), or pipe it in from a script.
- `.env` files are no longer loaded. In practice only DiffSage's own development checkout was ever found, and loading one copied every variable in it, including unrelated secrets, into DiffSage's environment and its git/gh subprocesses. Use `DIFFSAGE_*` environment variables or the global and repository config files instead.
- The `python-dotenv` dependency and `.env.example`.

### Fixed

- Quitting the editor with an error (for example `:cq` in vim) or saving an empty message now cancels the edit and keeps the current message or draft; previously the exit status was ignored and whatever was in the file was used.
- `diffsage commit` also sent unstaged changes to the AI, so suggested messages could describe work that was not being committed, and code left out of the commit still reached the provider. Only staged changes are sent now.
- An edited commit message that did not parse ended `diffsage commit` and lost the edit; the edit is now kept and reopened with the next E, and Y still commits the last valid message. An unusable suggestion on regenerate no longer ends the command either.
- When `git commit` failed (for example a pre-commit hook rejected the commit), `diffsage commit` reported an unexpected error; it now shows Git's or the hook's own output and confirms that nothing was committed.
- The commit message parser read `feat(api)!:` as scope `api)!`, accepted any word before a colon as the type (for example `Here is your commit message:`), and rejected replies wrapped in code fences. It now follows Conventional Commits: known types only, `!` for breaking changes, and code fences or a leading sentence from the AI are removed. The cleaned message is what gets committed and edited.
- `diffsage commit` failed with an unexpected error for the first commit in a new repository, because `git log` fails before any commit exists.
- A commit subject containing a tab character broke reading the commit history for `commit` and `pr`.
- A credentials file with a value of the wrong type (for example `gemini = "key"` instead of a table) crashed every command with an unexpected error; it is now reported with the exact location to fix.
- The credentials file was created readable by every local user; it is now owner-only (`0600`) on macOS and Linux, existing files are tightened when read, and writes are atomic so a crash cannot leave it half-written.
- An unparseable credentials file was reported as an unexpected error.
- `--local` outside a Git repository crashed with an unexpected error; it now explains that local configuration needs a repository.
- Local configuration was ignored in git worktrees, and a submodule used its parent repository's configuration; the repository root is now found with git.
- Misspelled keys or sections in a config file were silently ignored.
- Invalid values such as `max_retries 999`, `log_level LOUD` or an unsupported provider were accepted by `config set` and environment variables.
- The `--local`/`--global` help text was wrong for `config set` and `config unset`, and missing for `config list` and `config get`.
- Rate-limit and other provider errors in `ask`, unparseable AI commit messages, editor launch failures and `gh pr create` failures were reported as "unexpected error".
- An invalid configuration file crashed every command with a traceback; it is now reported with the file, setting and value at fault.
- `config set` and `config unset` can repair a broken configuration file, and `config list`/`get --global`/`--local` can still read it.

### Development

- End-to-end test harness: isolated config and logs, a fake AI provider, a fake GitHub CLI, and real temporary Git repositories with an origin remote.
- End-to-end tests for the `commit` and `pr` workflows through the real CLI.
- Strict expected-failure tests for known bugs, to be converted into regression tests as each bug is fixed.
- mypy type checking in CI, with a temporary baseline for modules with known type errors.
- CI runs the test suite on Ubuntu, macOS and Windows.
- The release workflow verifies that the tag matches the package version and runs lint and tests before building and publishing.
- Ruff now reports unused arguments.
- Removed unused `GitClient.status()`, `GitClient.unstaged_diff()` and the `GitStatus` model.
- Dependabot configuration was invalid; it now also updates GitHub Actions.


## [1.3.1] - 2026-08-23

### Added

- Added `diffsage --version` and `diffsage -v` options to display the installed DiffSage version.
- Added automated tests for the version options.

### Changed

- CLI version information is resolved from the installed package metadata.


## [1.3.0] - 2026-08-23

### Added

- AI-assisted pull request generation from Git repository evidence.
- Interactive pull request draft review workflow.
- Pull request draft editing and regeneration.
- Structured pull request draft parsing and validation.
- GitHub CLI integration for pull request creation.
- GitHub CLI availability and authentication validation.
- Remote branch synchronization validation before pull request creation.
- Pull request creation through GitHub.
- Pull request URL display after successful creation.
- Comprehensive automated tests for pull request generation and creation.
- Display AI generation attempt progress during commit message generation.
- Display AI generation attempt progress during pull request draft generation.

### Changed

- Improved CLI feedback during AI provider retries by displaying the current generation attempt and total allowed attempts.


## [1.2.1] - 2026-08-13

### Fixed

- Added user-friendly handling for unavailable AI models in the `ask` command.
- Prevented model-not-found errors from being reported as unexpected errors.
- Added command-level test coverage for model-not-found error handling.


## [1.2.0] - 2026-08-12

### Added
- Hierarchical configuration resolution (environment, global, and local configuration).
- `diffsage config list` command to display the active configuration.
- `diffsage config get` command to retrieve individual configuration values.
- BaseView abstraction for shared terminal UI behavior.
- Configuration report models and supporting services.
- Provider credential management through `diffsage auth` commands.
- Named credential profiles for provider authentication.
- Dedicated credential storage separate from application configuration.
- Credential resolution through `CredentialService`.
- Credential-specific error handling for missing provider credentials.
- Integration between credential management and AI provider creation.
- Gemini provider authentication using resolved credentials.
- Comprehensive unit and integration tests for credential management and AI integration.

### Changed
- Refactored terminal views to inherit from `BaseView`.
- Improved configuration command error handling with user-friendly messages.
- Normalized configuration key lookups to be case-insensitive.
- Removed direct API-key resolution from application settings and environment variables.
- Updated `AIService` to resolve provider credentials before creating AI providers.
- Updated provider factory and provider implementations to receive resolved credentials.
- Improved Gemini provider error handling with user-friendly authentication and provider errors.
- Updated `ask` and `commit` commands to use the credential management system.
- Updated Typer to 0.27.x and Click to 8.3.3+ after verifying compatibility with required CLI argument validation.

### Fixed
- Resolved a Typer and Click compatibility issue that caused missing required CLI arguments to be passed as `None` instead of triggering normal argument validation.
- Prevented raw Gemini authentication errors from being exposed directly to users.
- Added explicit handling for missing provider credentials.


## [1.1.0] - 2026-07-30

### Added
- AI-assisted Git commit workflow.
- Interactive commit preview with confirmation, editing, regeneration, and cancellation.
- Rich terminal UI for commit generation.
- Dedicated commit parser and typed commit message model.
- Expanded automated test coverage.

### Changed
- Improved application architecture through dedicated parsers, views, models, and services.
- Centralized exception handling and consistent logging.
- Enhanced terminal output and user interaction flow.

### Fixed
- Improved reliability and terminal output management.


## [1.0.1] - 2026-07-26

### Added
- README
- vision.md
- ADR-009
- MIT License

### Changed
- Project positioning updated to AI-aware Git workflow toolkit.
- Version bumped to 1.0.1.

### Fixed
- Documentation consistency.

[Unreleased]: https://github.com/GunithaR/Diffsage/compare/v1.8.1...HEAD
[1.8.1]: https://github.com/GunithaR/Diffsage/compare/v1.8.0...v1.8.1
[1.8.0]: https://github.com/GunithaR/Diffsage/compare/v1.7.1...v1.8.0
[1.7.1]: https://github.com/GunithaR/Diffsage/compare/v1.7.0...v1.7.1
[1.7.0]: https://github.com/GunithaR/Diffsage/compare/v1.6.0...v1.7.0
[1.6.0]: https://github.com/GunithaR/Diffsage/compare/v1.5.0...v1.6.0
[1.5.0]: https://github.com/GunithaR/Diffsage/compare/v1.4.0...v1.5.0
[1.4.0]: https://github.com/GunithaR/Diffsage/compare/v1.3.1...v1.4.0
[1.3.1]: https://github.com/GunithaR/Diffsage/compare/v1.3.0...v1.3.1
[1.3.0]: https://github.com/GunithaR/Diffsage/compare/v1.2.1...v1.3.0
[1.2.1]: https://github.com/GunithaR/Diffsage/compare/v1.2.0...v1.2.1
[1.2.0]: https://github.com/GunithaR/Diffsage/compare/v1.1.0...v1.2.0
[1.1.0]: https://github.com/GunithaR/Diffsage/compare/v1.0.1...v1.1.0
[1.0.1]: https://github.com/GunithaR/Diffsage/compare/v1.0.0...v1.0.1
