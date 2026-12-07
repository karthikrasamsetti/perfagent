# Security policy

## Reporting a problem

Do not open a public issue for a security problem. Email the maintainers privately with:
- what you found;
- how to reproduce it;
- what an attacker could do with it.

We aim to reply within three working days.

## How PerfAgent protects data

- **Masked secrets:** passwords, tokens and keys are hidden in screens, logs, reports, downloads and anything sent to an AI provider.
- **Separated organizations:** every row carries its organization, queries are filtered automatically, and PostgreSQL row-level security enforces it. A test covers every API route.
- **Controlled load:** load is sent only to sites an organization has verified. Writes are never sent to production during exploration, and deletes and resets are never sent.
- **Locked-down reports:** HTML reports and the client summary run no scripts except a hashed Print button, under a strict Content-Security-Policy.
- **Secrets stay out of the repository:** keep them in `.env` or the hosting platform's secret store. Pre-commit blocks private keys.
- **Reviewed dependencies:** dependencies are locked, `npm audit` and Dependabot track known vulnerabilities, and CI actions are pinned to commit hashes.

## Supported versions

Security fixes go into `develop` and are released from `master`. Only the latest release is supported.
