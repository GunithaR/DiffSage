# Automation: JSON Output and Exit Codes

DiffSage can run where nobody answers prompts: git hooks, scripts and CI. This page is the
contract those callers can rely on.

## Stability

- **Exit codes** keep their meaning. New codes may be added; existing ones are never
  renumbered or reused. See [Exit codes](#exit-codes).
- **JSON fields** may be added in any release. Existing fields keep their name, type and
  meaning. Read the fields you need and ignore the rest.
- A field that would have to change is removed only in a new major version (2.0.0), and
  the changelog says so under "Upgrade notes".

A test keeps this page in step with the program: every field listed here must appear in
the output, and every field in the output must be listed here.

## Running Without a Terminal

`diffsage commit` and `diffsage pr` ask before they commit or create anything. Without a
terminal (CI, git hooks, pipes) they stop with exit code 2 unless you choose:

- `--yes` to go ahead without asking, or
- `--dry-run` to only show the result.

`diffsage commit --check` never asks, and needs no API key.

## JSON Output

Add `--json` to `commit`, `check-commits`, `pr`, `config list`, `config get`, `auth list` or
`doctor`.

- **stdout** holds exactly one JSON document, and nothing else.
- **stderr** holds everything meant for people: progress, notices and messages, and the
  `--verbose` lines of `commit` and `pr`.
- Every document has `ok`: `true` when the command did what was asked.
- The JSON is ASCII-escaped, so it stays valid whatever the output encoding.
- `commit --json` and `pr --json` need `--yes` or `--dry-run`.

### Errors

<!-- schema: error -->

When a command fails, stdout holds this document and the process exits with the same code:

| Field | Type | Meaning |
|-------|------|---------|
| `ok` | boolean | Always `false`. |
| `error` | object | What went wrong. |
| `error.code` | integer | The exit code. |
| `error.kind` | string | The exit code's name (see below). |
| `error.message` | string | The message shown to people. |

`error.kind` is one of: <!-- kinds -->`error`, `usage`, `configuration`, `credentials`, `git`, `ai_provider`, `ai_output`, `github`, `check_failed`, `interrupted`<!-- /kinds -->.

### `diffsage commit --yes --json` / `--dry-run --json`

<!-- schema: commit -->

| Field | Type | Meaning |
|-------|------|---------|
| `ok` | boolean | `true`. |
| `committed` | boolean | Whether a commit was created (`false` with `--dry-run`). |
| `commit` | string or null | The new commit's full hash; `null` with `--dry-run`. |
| `message` | object | The commit message. |
| `message.text` | string | The whole message, exactly as committed. |
| `message.header` | string | The first line, such as `feat(api)!: add retries`. |
| `message.type` | string | The Conventional Commits type, such as `feat`. |
| `message.scope` | string or null | The scope, if any. |
| `message.subject` | string | The text after the colon. |
| `message.body` | string | The body; empty when there is none. |
| `message.breaking` | boolean | Whether the header has a `!`. |
| `notices` | array of strings | Notices shown during the run, such as left-out files. |

### `diffsage commit --check <file> --json`

<!-- schema: commit-check -->

A message that does not follow Conventional Commits is an error with kind `check_failed`
and exit code 9.

| Field | Type | Meaning |
|-------|------|---------|
| `ok` | boolean | `true`. |
| `valid` | boolean | `true`. |
| `skipped` | string or null | Set when the message was accepted as written by Git (merge, revert, fixup or squash), saying why. |
| `message` | object or null | The checked message, with the same fields as in `diffsage commit`; `null` when `skipped` is set. |
| `message.text` | string | |
| `message.header` | string | |
| `message.type` | string | |
| `message.scope` | string or null | |
| `message.subject` | string | |
| `message.body` | string | |
| `message.breaking` | boolean | |

### `diffsage check-commits <base>..<head> --json`

<!-- schema: check-commits -->

Every commit in the range, checked against the repository's commit rules. When any
commit breaks them, `ok` is `false` and the exit code is 9 (`check_failed`), with this
document rather than the error document, so every failing commit is listed.

| Field | Type | Meaning |
|-------|------|---------|
| `ok` | boolean | `true` when every commit follows the rules. |
| `range` | string | The range checked, as given. |
| `rules` | string or null | The files the rules came from; `null` for plain Conventional Commits. |
| `checked` | integer | How many commits were checked. |
| `failed` | array | The commits that break the rules, oldest first. |
| `failed[].commit` | string | The full commit hash. |
| `failed[].subject` | string | The first line of its message. |
| `failed[].problem` | string | Every rule it breaks, in one message. |

### `diffsage pr --yes --json` / `--dry-run --json`

<!-- schema: pr -->

| Field | Type | Meaning |
|-------|------|---------|
| `ok` | boolean | `true`. |
| `created` | boolean | Whether the pull request was created (`false` with `--dry-run`). |
| `url` | string or null | The pull request's URL; `null` with `--dry-run`. |
| `base` | string | The base branch. |
| `head` | string | The branch the pull request is from. |
| `title` | string | The pull request title. |
| `body` | string | The Markdown body, exactly as posted (the repository template filled in, when there is one). |
| `notices` | array of strings | Notices shown during the run. |

### `diffsage config list --json`

<!-- schema: config-list -->

The resolved settings, and where they came from.

| Field | Type | Meaning |
|-------|------|---------|
| `ok` | boolean | `true`. |
| `scope` | string | `resolved`. |
| `values` | object | Every setting, by its `config set` key. |
| `values.provider` | string | |
| `values.model` | string | |
| `values.base_url` | string or null | The AI server's address; `null` for the provider's own. |
| `values.credential_profile` | string | |
| `values.max_output_tokens` | integer | |
| `values.max_diff_characters` | integer | |
| `values.timeout` | integer | |
| `values.max_retries` | integer | |
| `values.log_level` | string | |
| `sources` | object | The sources that apply, in override order. |
| `sources.global` | string or null | Full path of the global config file, if it exists. |
| `sources.local` | string or null | Full path of the repository's `.diffsage.toml`, if it exists. |
| `sources.environment` | array of strings | `DIFFSAGE_*` variables that are set. |
| `sources.command_line` | array of strings | Override flags given, such as `--model`. |

### `diffsage config list --global --json` / `--local --json`

<!-- schema: config-list-file -->

One file exactly as written, which may not be valid: values keep the type they have in
the file, and keys missing from the file are `null`.

| Field | Type | Meaning |
|-------|------|---------|
| `ok` | boolean | `true`. |
| `scope` | string | `global` or `local`. |
| `path` | string | Full path of the file. |
| `values` | object | The file's values, by `config set` key. |
| `values.provider` | string, integer or null | |
| `values.model` | string, integer or null | |
| `values.base_url` | string, integer or null | |
| `values.credential_profile` | string, integer or null | |
| `values.max_output_tokens` | string, integer or null | |
| `values.max_diff_characters` | string, integer or null | |
| `values.timeout` | string, integer or null | |
| `values.max_retries` | string, integer or null | |
| `values.log_level` | string, integer or null | |

### `diffsage config get <key> --json`

<!-- schema: config-get -->

| Field | Type | Meaning |
|-------|------|---------|
| `ok` | boolean | `true`. |
| `scope` | string | `resolved`. |
| `key` | string | The key asked for. |
| `value` | string or integer | Its resolved value. |
| `sources` | object | As in `config list`. |
| `sources.global` | string or null | |
| `sources.local` | string or null | |
| `sources.environment` | array of strings | |
| `sources.command_line` | array of strings | |

### `diffsage config get <key> --global --json` / `--local --json`

<!-- schema: config-get-file -->

| Field | Type | Meaning |
|-------|------|---------|
| `ok` | boolean | `true`. |
| `scope` | string | `global` or `local`. |
| `path` | string | Full path of the file. |
| `key` | string | The key asked for. |
| `value` | string, integer or null | Its value as written in the file. |

### `diffsage auth list --json`

<!-- schema: auth-list -->

API keys are never included, not even in part.

| Field | Type | Meaning |
|-------|------|---------|
| `ok` | boolean | `true`. |
| `credentials` | array of objects | Stored credential profiles. |
| `credentials[].provider` | string | Such as `gemini`. |
| `credentials[].name` | string | The profile name, such as `default`. |
| `environment_key` | boolean | Whether `DIFFSAGE_API_KEY` is set (and so used instead). |

### `diffsage doctor --json`

<!-- schema: doctor -->

`ok` is `false` when any check is an error; the process then exits with that check's code.

| Field | Type | Meaning |
|-------|------|---------|
| `ok` | boolean | Whether every check passed or only warned. |
| `checks` | array of objects | One entry per check. |
| `checks[].name` | string | Such as `API key` or `GitHub CLI`. |
| `checks[].status` | string | `ok`, `warning` or `error`. |
| `checks[].detail` | string | What was found. |
| `checks[].fix` | string or null | How to fix it, when there is a problem. |
| `python_version` | string | |
| `virtual_environment` | boolean | Whether a virtual environment is active. |
| `settings` | object | The settings in use (built-in defaults if the configuration is invalid). |
| `settings.provider` | string | |
| `settings.max_output_tokens` | integer | |
| `settings.max_diff_characters` | integer | |
| `settings.timeout` | integer | |
| `settings.max_retries` | integer | |
| `settings.log_level` | string | |
| `configuration_error` | string or null | Why the configuration is invalid, if it is. |
| `log_file` | string | Full path of DiffSage's log file. |

## Exit Codes

| Code | Name | Meaning |
|------|------|---------|
| 0 | `ok` | Success, including `--dry-run` and answering `N`. |
| 1 | `error` | An unexpected error, or a problem in no group below. |
| 2 | `usage` | The command was used wrongly, or there is no terminal to ask in. |
| 3 | `configuration` | A configuration file, variable or value is invalid. |
| 4 | `credentials` | No usable API key, a broken credentials file, or `gh` not logged in. |
| 5 | `git` | Git or the repository is not in a usable state. |
| 6 | `ai_provider` | The AI provider failed: outage, rate limit, blocked or truncated reply. |
| 7 | `ai_output` | The AI's reply could not be used. |
| 8 | `github` | The GitHub CLI is missing, a pull request is already open, or creating it failed. |
| 9 | `check_failed` | `diffsage commit --check` found a message that breaks the rules. |
| 130 | `interrupted` | Interrupted with Ctrl+C. |

## Examples

A `commit-msg` hook:

```sh
#!/bin/sh
exec diffsage commit --check "$1"
```

Generate and commit in CI, then read the new commit's hash:

```bash
diffsage commit --yes --json | python3 -c "import json, sys; print(json.load(sys.stdin)['commit'])"
```

React to the kind of failure:

```bash
diffsage pr --yes --json > result.json
case $? in
  0) echo "Created $(python3 -c "import json; print(json.load(open('result.json'))['url'])")" ;;
  4) echo "Log in first: gh auth login, or set DIFFSAGE_API_KEY." ;;
  8) echo "GitHub problem: see result.json" ;;
  *) exit 1 ;;
esac
```
