# Wingmate: project rules

1. **Source of truth:** follow `docs/spec.md`. If the code and the spec disagree, flag it instead of silently diverging.
2. **Synthetic data only:** use the persona "Noa" in tests, fixtures and examples. No real personal data in code, tests or the repo.
3. **Errors:** every error response uses `{"error": {"code", "message", "request_id"}}`, built with `services/shared/wingmate_common/errors.py`. No ad-hoc error bodies.
4. **Mock external services:** Amazon Bedrock, web search and email are always mocked in tests. Tests never call real APIs or the network.
5. **Branches and PRs only:** never commit to `main`. Open a PR for every change.
6. **Secrets:** only in `.env` (gitignored; copy from `.env.example`) or GitHub Secrets. Never commit real values.

## Commands

- Lint: `ruff check services/<service> services/shared`
- Test one service: `cd services/<service> && pytest` (run per service, not all at once)
- Run the stack: `cp .env.example .env && docker compose up --build`
