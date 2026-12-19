# ADR-015: A Git Workflow Policy Layer with AI Drafting, for Teams

## Status

Accepted on 2026-10-05, after the product review; recorded on 2026-12-17. Refines
ADR-009: the Git workflow focus stays, the audience and the roadmap change.

---

## Context

ADR-009 positioned DiffSage as an "AI-aware Git workflow toolkit for developers,
automation, and AI agents". In October 2026 an engineer asked the question that position
did not answer: **why not just use a coding agent, such as Claude Code?**

For one developer who already uses an agent, the honest answer is that `diffsage commit`
and `diffsage pr` add little. An agent can read the diff, write a good message, commit,
and open a pull request with `gh`, with the whole codebase as context. Many other tools
generate commit text too. "AI writes my commit text" is not a reason to install DiffSage.

What an agent does not guarantee is the same outcome every time, for every developer:
the same steps, the same rules, tight permissions and a predictable cost. A team needs
exactly that, and it is what DiffSage's design already leans towards: a fixed workflow,
secrets redacted before anything leaves the machine, staged changes only, a person
confirming each commit and pull request, and a check that needs no AI.

Several roadmap ideas from ADR-009 (merge and conflict assistance, repository summaries,
branch naming) compete head-on with agents, which do them better with more context.

---

## Decision

**DiffSage is a Git workflow policy layer with AI drafting, for teams that want every
commit and pull request to follow the same rules and keep secrets out of AI requests,
using cheap or local models, inside the normal `git commit` and CI flow.**

DiffSage competes on guarantees, not on intelligence:

| | Coding agent | DiffSage |
|---|---|---|
| Same result every time | Depends on how each person prompts | Same steps and format on every run |
| Guardrails | Only what the prompt asks for | Built in: secret redaction, staged changes only, Conventional Commits check, human review |
| Permissions | General agent with shell and file access | Reads Git, writes one commit or pull request, nothing else |
| Cost and speed | A full agent session on a large model | One small request to a cheap model |
| Team consistency | Each developer's own prompts | One policy in the repository's `.diffsage.toml` (shared settings today; team rules planned) |
| Where it runs | Inside the agent's session | Plain `git commit` (message check today, drafting planned), any IDE, and CI |
| Model choice | The vendor's models | Any local, self-hosted or enterprise model through one OpenAI-compatible provider (planned; Gemini today) |

No single row is a moat; an agent can run in CI too. The combination is the position:
determinism, minimal permissions, low cost, team policy and provider choice together.

**The roadmap follows from it:**

| Feature | Why it fits |
|---|---|
| Git hooks (`prepare-commit-msg`, `commit-msg`) | DiffSage inside plain `git commit`, from any IDE or terminal |
| Team policy in `.diffsage.toml` | Every developer's commits and pull requests follow the team's rules, whatever AI they use |
| A GitHub Action | Check every commit of a pull request, cheaply and with minimal permissions |
| An OpenAI-compatible provider with a configurable endpoint | The company decides where its code goes: a local model (Ollama, LM Studio), a self-hosted server (vLLM) or an enterprise gateway (Azure OpenAI, LiteLLM), together with redaction |
| Release notes from Conventional Commits | Squarely inside Git workflows; the project's own notes show the need |

**Model choice is a must-have, decided on 2026-12-19.** Companies that care where their
code goes either run their own models or use enterprise plans whose terms keep their data
out of training. One provider for the OpenAI-compatible API covers both, since Ollama,
vLLM, LM Studio, LiteLLM and Azure OpenAI all offer it; an Ollama-only provider would
have served only the first. Gemini through Vertex AI may follow for companies on
Google's enterprise terms.

**Dropped:** merge and conflict assistance, repository summaries and branch naming
assistance, which need whole-codebase understanding or save seconds, and the `ask`
command, a chat interface (removed in v1.7.0).

DiffSage stays usable by agents and scripts through `--json`, exit codes and
non-interactive mode (ADR-013): an agent that calls DiffSage gets the team's rules applied.

---

## Alternatives Considered

### Stay a personal AI commit tool

The current audience, but it loses to coding agents and to many free commit-message
generators, and gives no reason to choose DiffSage.

### Compete with coding agents on intelligence

More context, more tasks, an agent loop. This is the agents' own ground, with far larger
teams behind them, and it would give up the guarantees that make DiffSage different.

### Become only a plugin or tool for agents

Useful, and still possible through `--json`, but it ties DiffSage to agents' release
cycles and does nothing for teams whose developers do not use one.

---

## Consequences

### Positive

- A clear answer to "why not a coding agent?", stated in the README.
- Each roadmap feature strengthens the same position instead of spreading the scope.
- The `commit --check` mode, which needs no AI, becomes an easy first step for a team.

### Negative

- Today this is more direction than reality: of the roadmap above, only the commit
  message check and CI usage exist so far. The README must say which parts are planned.
- The position rests on an untested claim: that teams want enforced Git workflow rules
  more than individual AI convenience. It is to be checked with engineers and real use of
  the Git hooks before building beyond them, and this ADR revised with what is learned.
- Features that users of ADR-009's roadmap may have expected (merge assistance,
  repository summaries, branch naming) will not be built.

---

## References

- ADR-009: Project Positioning
- ADR-013: Non-Interactive Mode
- `README.md`: "Why DiffSage Instead of a Coding Agent?"
- `docs/vision.md`
