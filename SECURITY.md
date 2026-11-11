# Security Policy

## Reporting a vulnerability

If you discover a security issue in this project, please report it privately rather than opening a public issue. Use GitHub's **Private vulnerability reporting** (the "Report a vulnerability" button under the repository's Security tab). GitHub offers it on public repositories; it is switched on when the repository is published (docs/GATE-DRY-RUN.md, settings list).

Please include enough detail to reproduce the issue. We will acknowledge the report and respond as the challenge timeline allows.

## Handling of secrets

The project needs no API key, password or token to set up, test or run (Rules Gate R18), and none is committed.

- **Every commit:** the pre-commit hook that `make setup` installs (`.githooks/pre-commit`) runs the Rules Gate on the staged changes, including a gitleaks scan (R1), and refuses the commit on a finding.
- **Full history:** `make rules-check` and the CI `rules` job run gitleaks over every commit on every ref.
- **GitHub secret scanning and push protection:** switched on in the repository settings (Settings, Code security) when the repository is published; a private repository owned by a user account does not have them without a paid plan. Until then the two scans above are the secret scanning (docs/GATE-DRY-RUN.md, gate 3b).

If a credential is ever committed, it must be rotated (invalidated) immediately; removing it from history alone is not sufficient once it has been pushed.
