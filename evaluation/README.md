# Evaluation

How well DiffSage's messages hold up on real commits: 50 of them, from four public
repositories, each with the message a person wrote for it.

| Repository | Language | License | Commits |
|---|---|---|---|
| [commitizen-tools/commitizen](https://github.com/commitizen-tools/commitizen) | Python | MIT | 12 |
| [charmbracelet/bubbletea](https://github.com/charmbracelet/bubbletea) | Go | MIT | 13 |
| [orhun/git-cliff](https://github.com/orhun/git-cliff) | Rust | Apache-2.0 | 12 |
| [vitejs/vite](https://github.com/vitejs/vite) | TypeScript | MIT | 13 |

`commits.json` lists the commits. Their code is read from clones and not copied here; only
the two smallest changes of each project are, for the examples on the
[site](https://gunithar.github.io/DiffSage/#examples).

## Results

Measured and judged on 31 December 2026 and 1 January 2027:

| Written by | First line accepted | Whole message accepted |
|---|---|---|
| `gemini-3.5-flash-lite` | 62% | 62% |
| `gemma4:12b` | 36% | 36% |
| a person | 40% | not judged |

The most common reason to refuse a message was the same for all three: too vague. Next to
the person's first lines, Gemini did better in this set and Gemma about the same, but with
one reviewer and 50 commits this does not show that either writes better than people do.
Every answer, with its reason, is in `reviews.json`; the times are in the
[README](../README.md#how-well-it-works).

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
- The reviewer does not work on these four projects, so may have missed a mistake, or
  called something vague that is clear to the people who do.
- 50 commits show large differences, not small ones.

## What is measured

For each commit, `scripts/evaluation_run.py` stages the same change on top of the same
history in an empty temporary repository, and runs the real `diffsage commit --dry-run`
there. The project's own files are never written out or run. DiffSage's default settings
are used, whatever the computer is set up with.

- **Follows the rules:** the message passes `diffsage commit --check`. A reply DiffSage
  could not use counts as a failure.
- **Seconds per message:** the whole command, as a person waits for it. The first message
  of a local model includes loading it.
- **Accepted without edits:** a person's answer to "would you commit it as it is?" (see
  [How messages are judged](#how-messages-are-judged)).

A lost connection or a rate limit is not a result: the run stops, and that commit is tried
again next time. Results of two versions of DiffSage are never mixed in one file.

## Run it

Each run does 10 commits (`--limit` changes that) and continues where the last one
stopped. Ctrl+C is safe. The results go to `results/<model>.json`.

```bash
python scripts/evaluation_run.py ../evaluation-repos --provider gemini --model gemini-3.5-flash-lite
python scripts/evaluation_run.py ../evaluation-repos --provider openai-compatible --model gemma4:12b --base-url http://localhost:11434/v1
```

## How messages are judged

`scripts/evaluation_review.py` shows a commit's change, then the first lines of every
message written for it, the person's included, in shuffled order and without saying who
wrote which. Only first lines are compared with the person's: most people write no body
and DiffSage usually does, which would give the author away. A DiffSage message whose first
line is accepted is then judged as a whole.

```bash
python scripts/evaluation_review.py ../evaluation-repos
```

There is **one reviewer, who also wrote DiffSage**, which is why the authors are
hidden. `--again` judges 10 commits a second time, some days later, to see how far one
person agrees with themselves; that has not been done yet. The hiding is not perfect: DiffSage's style can be
recognised, and the first lines were on screen while the messages were being generated.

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
