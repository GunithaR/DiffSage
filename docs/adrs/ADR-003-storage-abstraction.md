# ADR-003: Storage Abstraction

## Status

Accepted; implemented in part. The storage layer exists, the common abstraction does
not (see Outcome).

---

## Context

Persistent data may evolve from JSON files to SQLite or another storage backend.

---

## Decision

Introduce a Storage layer with a common abstraction.

---

## Alternatives

- Direct JSON access throughout the application
- SQLite from the beginning

---

## Consequences

Business logic remains independent of the storage implementation.

---

## Outcome (December 2026)

What was built differs from the decision, and this records how:

- **The layer exists.** All file access lives in `diffsage.storage`: `ConfigRepository`
  reads and writes the TOML config files, `CredentialsRepository` the credentials file,
  and `files.py` holds the shared helpers that keep private files readable only by their
  owner. Services and commands use the repositories and never open these files
  themselves, so the consequence above holds.
- **The format is TOML, not JSON or SQLite.** ADR-010 chose TOML for configuration, and
  the credentials file followed. No data has needed a database.
- **There is no common abstraction.** The two repositories have different shapes
  (configuration in sections and layers, credentials in providers and profiles), so a
  shared base class would have had nothing in common to hold. Its placeholder,
  `storage/base.py`, stayed empty and was removed in v1.7.0.

A common interface is still the plan if a second backend for the same data appears, for
example the operating-system keychain for credentials, which is planned as its own
change. It would be introduced then, shaped by the two real backends.