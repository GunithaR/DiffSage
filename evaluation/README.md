# Evaluation

How well DiffSage's messages hold up on real commits: 50 of them, from four public
repositories, each with the message a person wrote for it.

| Repository | Language | License | Commits |
|---|---|---|---|
| [commitizen-tools/commitizen](https://github.com/commitizen-tools/commitizen) | Python | MIT | 12 |
| [charmbracelet/bubbletea](https://github.com/charmbracelet/bubbletea) | Go | MIT | 13 |
| [orhun/git-cliff](https://github.com/orhun/git-cliff) | Rust | Apache-2.0 | 12 |
| [vitejs/vite](https://github.com/vitejs/vite) | TypeScript | MIT | 13 |

`commits.json` lists the commits. Their code is not copied here: it is read from clones.

## How the commits are chosen

By `scripts/evaluation_set.py`, never by hand. A commit can be chosen when it:

- was made in 2026, so that models are less likely to have seen it in training
- follows Conventional Commits, and is not a merge, a release or a dependency update
- was not made by a bot, and does not say that an AI helped write it
- changes 3 to 400 lines in at most 10 files, lockfiles aside

The order of the commits' hashed IDs decides which of those are taken. It is as good as
random, and gives the same commits every time.

## Limits

- A person can use an AI without saying so, so some "human" messages may not be.
- commitizen and git-cliff are tools about commit messages, so their authors probably
  write better ones than most people: a harder comparison, but a less typical one.
- All four projects follow Conventional Commits, so the results say little about
  projects that do not.
- 50 commits show large differences, not small ones.

## Make the set again

Clone the repositories into one folder outside this one. Only the history since December
2025 is downloaded:

```bash
mkdir -p ../evaluation-repos && cd ../evaluation-repos
git clone --shallow-since=2025-12-01 https://github.com/commitizen-tools/commitizen
git clone --shallow-since=2025-12-01 https://github.com/charmbracelet/bubbletea
git clone --shallow-since=2025-12-01 https://github.com/orhun/git-cliff
git clone --shallow-since=2025-12-01 https://github.com/vitejs/vite
```

Then, in this repository:

```bash
python scripts/evaluation_set.py ../evaluation-repos
```
