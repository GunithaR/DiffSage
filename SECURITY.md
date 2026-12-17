# Security Policy

DiffSage handles API keys and sends parts of your code to an AI provider, so security
reports are taken seriously.

## Supported Versions

Security fixes are made for the latest release only. Upgrade with:

```bash
pipx upgrade diffsage
```

## Reporting a Vulnerability

**Do not open a public issue.** Report it privately through GitHub:

1. Open the repository's **Security** tab.
2. Choose **Report a vulnerability**.
3. Describe the problem, how to reproduce it, and what an attacker could do with it.

You will get an answer within 7 days. If the report is confirmed, a fix is released as
soon as possible, and you are credited in the release notes unless you prefer not to be.

## What Counts

Examples of what to report:

- An API key or a stored credential that is printed, logged, sent anywhere other than its
  provider, or written to a file others can read.
- Secrets in a diff that reach the AI provider although DiffSage should have redacted
  them or left the file out (see "What Is Sent to the AI Provider" in the README).
- A way to make DiffSage run commands or change a repository that the user did not ask
  for, for example through a crafted repository, branch name or AI reply.

Not a vulnerability: what the AI provider itself does with a request, which its own terms
govern, and problems that need an attacker who already controls your user account.

## Keeping Your Key Safe

- Store keys with `diffsage auth set`, which keeps them in a file readable only by you,
  or give them as `DIFFSAGE_API_KEY` from your CI system's secrets.
- Never put a key in `config.toml`, `.diffsage.toml` or a command line; DiffSage never
  reads keys from those places.
