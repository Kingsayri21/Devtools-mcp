# Security policy

This project exposes developer tools to AI agents, so security reports are taken seriously.

- Report vulnerabilities privately through GitHub's "Report a vulnerability" (Security tab)
  instead of opening a public issue.
- Include reproduction steps and the scopes/configuration involved.
- Design assumptions and known gaps are documented in `docs/threat-model.md`.

Never commit real tokens, JWT secrets or `.env` files. CI runs gitleaks, bandit and pip-audit.
