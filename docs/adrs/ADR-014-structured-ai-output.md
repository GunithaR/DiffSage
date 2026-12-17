# ADR-014: Structured AI Output

## Status

Accepted; shipped in v1.5.0 (2026-10-30). Recorded on 2026-12-17, after the change
shipped.

---

## Context

DiffSage turns AI replies into things Git and GitHub accept: a commit message and a pull
request. Replies written as free text broke that in several ways:

- Pull request drafts arrived wrapped in a ```` ```json ```` code fence, or with a
  sentence before or after the JSON, and were rejected as invalid.
- A reply cut off at the output token limit was used as if it were complete, so a
  half-written draft or message reached the parser.
- The parser was the only check, so a reply with missing or extra fields failed late,
  with an unclear error.

---

## Decision

**Ask for a fixed shape where the provider can enforce one, and validate every reply
whether or not it did.**

1. **Pull request drafts are JSON with a schema.** The parser defines the draft as a JSON
   Schema (`PULL_REQUEST_DRAFT_SCHEMA`, or `TEMPLATED_DRAFT_SCHEMA` when the repository has
   a pull request template). The service passes it in `ProviderRequest.response_schema`,
   and a provider with a structured-output mode enforces it; Gemini's JSON mode returns
   bare JSON in that shape.
2. **The schema lives with the parser, not the provider.** Providers only pass it on, so
   the provider interface stays free of provider-specific types (ADR-007) and a provider
   without such a mode still works.
3. **Every reply is validated.** The parser accepts bare JSON, and also finds the first
   complete JSON object in a reply with a fence or surrounding text, which a provider
   without JSON mode, or a person editing the draft, may produce. It then checks the
   fields and names any that are missing or unexpected.
4. **Commit messages stay text.** A Conventional Commits message is already a strict text
   format, and a person edits it as text. The parser removes code fences and any
   introduction, then checks the header against the format and the known types.
5. **Incomplete replies are errors.** A reply stopped by the output limit raises
   `ResponseTruncatedError`, which says how to raise `max_output_tokens`; it is never
   parsed.

A complete reply that cannot be used is an AI output error (exit code 7), and a reply cut
off at the limit is a provider error (exit code 6), because the provider stopped it
(ADR-012).

---

## Alternatives Considered

### Free text, parsed leniently

No provider features needed, but the failures in the Context remain, and each new prompt
change risks a new reply format.

### Provider function or tool calling

Also enforces a shape, but the API differs between providers more than JSON output modes
do, and DiffSage needs a document, not an action. It would tie the provider interface to
one provider's model.

### JSON for commit messages too

One format everywhere, but a commit message would have to be split into fields and joined
back for Git, and editing it as JSON is worse for people. The text format is already
checked strictly.

### Trust the provider's schema enforcement

Less code, but providers without such a mode, hand-edited drafts and provider bugs would
reach Git and GitHub unchecked.

---

## Consequences

### Positive

- Pull request drafts arrive in the expected shape, and the parser explains any problem
  in terms of the draft's fields.
- Truncated replies never become commits or pull requests.
- A new provider needs only to pass the schema to its own structured-output mode, or to
  ignore it.

### Negative

- The schema and the draft model must change together; the parser holds both, and its
  tests check them.
- Structured output depends on provider support, so the lenient JSON search must stay for
  providers and edits without it.

---

## References

- `diffsage/parsers/pull_request_parser.py`
- `diffsage/parsers/commit_message_parser.py`
- `diffsage/models/provider.py`
- `diffsage/providers/gemini_provider.py`
- ADR-007: Provider Abstraction
- ADR-008: Provider Response Normalization
- ADR-012: Shared Command Error Handling and Exit Codes
