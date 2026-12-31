# Using DiffSage with a Coding Agent on Windows

For people whose commits are written by Claude Code, Cursor, Codex or another coding agent.

The agent keeps writing the commit messages. DiffSage checks each one before Git accepts
it: a message such as `fixed stuff` is refused with the reason, the agent reads the reason,
and commits again with a better one.

You need no API key, and the check sends nothing to any AI.

## Before you start

- [Git for Windows](https://git-scm.com/downloads/win). It includes the small shell that
  runs Git's hooks.
- A Git repository on your computer.

Use PowerShell for the commands below. If your project and your agent run inside WSL, open
WSL instead, [install uv for Linux](https://docs.astral.sh/uv/getting-started/installation/),
and start at step 2.

## 1. Install uv

[uv](https://docs.astral.sh/uv/) installs Python programs, and Python itself if you do not
have it:

```powershell
winget install --id=astral-sh.uv -e
```

Close PowerShell and open it again, so that it finds `uv`.

## 2. Install DiffSage

```powershell
uv tool install --python 3.13 diffsage
uv tool update-shell
```

Close PowerShell and open it again, then check:

```powershell
diffsage --version
```

It prints a version number. (Already have Python 3.12 or newer and pipx?
`pipx install diffsage` does the same.)

## 3. Turn the check on in your repository

```powershell
cd C:\path\to\your\project
diffsage hooks install --check-only
```

It prints `Installed commit-msg`. This is needed once in every repository, and once on every
computer: Git does not copy hooks when someone clones.

If it says your hooks are managed by husky, lefthook or pre-commit, follow
[that part of the README](../README.md#git-hooks) instead.

`--check-only` matters with an agent. Without it, DiffSage also drafts messages with its own
AI, which needs an API key and does a job your agent already does.

## 4. Tell your agent

Add this to the file your agent reads at the start of every session: `CLAUDE.md` for Claude
Code, `AGENTS.md` for Codex, Cursor and most others. Create the file in the project's main
folder if it is not there.

```markdown
## Commit messages

- Write them as Conventional Commits: `type(scope): subject`, for example
  `fix(cart): round totals to two decimals`.
- DiffSage checks every message in a Git hook. If the output says "Commit cancelled", read
  the reason, then run `git commit -m` again with a corrected message.
- Never use `--no-verify`, and do not remove or change the hook.
```

The check works without this. With it, the agent usually gets the message right the first
time, and knows what to do when it does not.

## 5. See it work

```powershell
git commit --allow-empty -m "fixed stuff"
```

**It works** if you see `Commit cancelled: the message does not follow Conventional Commits`.
Nothing was committed. If a commit was made instead, undo it with
`git reset --soft HEAD~1` and see [Problems](#problems).

Then ask your agent to change something small and commit it. `git log -1` should show a
message such as `docs: fix a typo in the setup steps`.

## Your own rules

Without any settings, a message only has to follow
[Conventional Commits](https://www.conventionalcommits.org/). To allow only some types or
scopes, limit the length or ask for a ticket number, run `diffsage init` and uncomment the
rules you want in `.diffsage.toml`. See [Commit Rules](../README.md#commit-rules).

## Check pull requests on GitHub too

A hook can be missing on someone's computer, or skipped. This checks every commit of a pull
request again, on GitHub. Save it as `.github/workflows/commit-messages.yml`:

```yaml
name: Commit messages
on: pull_request

jobs:
  commit-messages:
    runs-on: ubuntu-latest
    permissions:
      contents: read
      pull-requests: write   # for the comment
    steps:
      - uses: actions/checkout@v5
      - uses: GunithaR/DiffSage@v1.8.1
```

## See what it caught

DiffSage writes a line to its log for every message it checks. These two commands count the
accepted and the refused ones, over all your repositories:

```powershell
(Select-String "$env:LOCALAPPDATA\DiffSage\DiffSage\Logs\diffsage.log*" -Pattern "Commit message accepted").Count
(Select-String "$env:LOCALAPPDATA\DiffSage\DiffSage\Logs\diffsage.log*" -Pattern "Commit message rejected").Count
```

The log stays on your computer. It contains the first lines of refused messages, so read it
before you share it.

## Problems

| What you see | What to do |
|---|---|
| `diffsage` or `uv` is not recognized | Close PowerShell, and your agent, and open them again. If `diffsage` is still not found, run `uv tool update-shell` once more. |
| `fixed stuff` is accepted | Run `diffsage hooks install --check-only` again, inside the repository. |
| The commit goes ahead after a line starting with `! DiffSage's commit-msg hook stopped` | DiffSage itself failed, and never blocks a commit for that. Please report it. |
| `?` where a ✓ or ✗ should be | Only the symbol is missing. Everything works. |
| `diffsage doctor` says there is no API key | Expected: the check does not need one. |

Report anything else as an [issue](https://github.com/GunithaR/DiffSage/issues/new/choose),
with the output of `diffsage --version`.

## Remove it

```powershell
diffsage hooks uninstall
uv tool uninstall diffsage
```

Run the first command in every repository where you turned the check on. A hook that was
there before DiffSage is put back.
