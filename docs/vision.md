# DiffSage Vision

## Mission

DiffSage exists to make every commit and pull request in a team follow the same rules,
with AI drafting the text and secrets kept out of AI requests, inside the normal
`git commit` and CI flow. It builds on Git rather than replacing it, and Git stays the
single source of truth.

---

# Vision

Software development is increasingly assisted by AI and automation, yet Git workflows often remain fragmented across manual commands, shell scripts, and custom integrations.

DiffSage aims to become the trusted workflow layer that bridges this gap by providing a consistent, extensible, and developer-friendly interface for Git operations.

Rather than competing with Git or AI coding assistants, DiffSage complements them by simplifying Git workflows while maintaining reliability and human control.

---

# Target Users

Primary users:

- Development teams that want shared rules for commits and pull requests

Also served:

- Individual developers who want those rules for their own repositories
- CI pipelines and git hooks, through non-interactive mode, JSON output and exit codes
- Scripts and AI coding agents that call DiffSage, which then apply the team's rules

---

# Core Principles

## Git is the source of truth

Git remains responsible for repository state and version control.

DiffSage orchestrates Git workflows without replacing Git itself.

---

## AI assists, humans decide

Artificial intelligence provides suggestions, explanations, and workflow enhancements.

The final decision always belongs to the developer.

---

## Reliability over cleverness

Correctness, predictability, and graceful failure are prioritized over unnecessary complexity or automation.

---

## Automation-first design

Every workflow should be usable by both humans and automation through the same interface.

---

## Layered architecture

Business logic remains independent of:

- CLI implementation
- AI providers
- Infrastructure
- Storage

This separation improves maintainability, extensibility, and testing.

---

# Project Scope

DiffSage intentionally focuses on Git workflows.

## In Scope

- Commit generation
- Pull request generation
- Team rules for commits and pull requests
- Git hooks and CI checks
- Git diagnostics
- Workflow automation
- AI-assisted Git operations
- Extensible provider integrations, including local models

Merge assistance, repository summaries and branch naming are out of scope: coding agents
do them better with the whole codebase as context (ADR-015).

---

## Out of Scope

DiffSage intentionally does **not** aim to become:

- A Git replacement
- A code editor
- A code generation platform
- A chatbot
- A coding agent
- A project management tool
- A DevOps platform
- A general-purpose AI framework

These responsibilities belong to other tools.

---

# Design Philosophy

Every feature should answer at least one of the following questions:

- Does it improve Git workflows?
- Does it improve reliability?
- Does it simplify automation?
- Does it maintain architectural consistency?

If the answer to all four is **no**, the feature likely does not belong in DiffSage.

---

# Long-Term Goals

DiffSage's direction is a Git workflow policy layer with AI drafting, for teams
(ADR-015): every commit and pull request follows the same rules, secrets stay out of AI
requests, and cheap or local models do the drafting, inside the normal `git commit` and
CI flow. The long-term goals are:

- Commit and pull request drafting that follows the team's rules
- Git hooks, so DiffSage works inside plain `git commit`
- Team policy in the repository's `.diffsage.toml`
- A GitHub Action that checks every commit of a pull request
- Any model the company chooses (local, self-hosted or an enterprise endpoint), so code
  goes only where the company allows
- Release notes from Conventional Commits
- Machine-readable outputs and stable interfaces for scripts, CI and AI agents

The project will continue to prioritize quality, documentation, testing, and maintainability over rapid feature expansion.

---

# Open Source Philosophy

DiffSage is developed as an open-source project with an emphasis on
maintainability, clear architecture, documentation, and reliable engineering
practices.

The objective is not simply to publish code, but to provide a polished,
maintainable, and contributor-friendly developer tool with clear
documentation, architectural guidance, and consistent engineering practices.

---

# Decision Checklist

Before implementing a new feature, ask:

- Does this strengthen Git workflows?
- Does this improve reliability or consistency?
- Can this benefit both developers and automation?
- Does it align with the project's architecture?
- Does it preserve Git as the source of truth?

If the answer is "yes" to most of these questions, the feature is likely aligned with the project's vision.

---

# Success Criteria

DiffSage succeeds when a team can rely on it to make every commit and pull request follow
the same rules, whoever writes them and whatever AI tool they use.

The project values engineering quality, thoughtful architecture, and long-term maintainability over feature count.