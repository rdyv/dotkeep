# Security

dotkeep commits and pushes files from your home folder, so a bug can leak a secret. Please
report one privately.

## Report a vulnerability

Use [GitHub private vulnerability reporting](https://github.com/rdyv/dotkeep/security/advisories/new).
Do not open a public issue. Include the dotkeep version, your OS, and the steps to reproduce.
Never include a real secret: use a fake one that looks the same.

## What counts

- A secret, binary or large file that gets past the pre-commit hook.
- A push to a public repo that the public-repo check allows.
- A plugin that prints or commits a secret in plain text.
- A background run that prompts for a password or opens a pinentry window.

Only the latest release gets fixes.
