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

## session-service decisions (PR 5)
- Config: pydantic settings with defaults in code, overridable via env. CHAT_MODEL_ID=us.anthropic.claude-haiku-5-5 (Bedrock inference profile; the id without "us." fails). EMBED_MODEL_ID default moves to code too. Idle cap = 3 min (setting).
- Auth: JWT (PyJWT, HS256, JWT_SECRET) in an httpOnly cookie only, SameSite=Lax, 7-day expiry, no refresh token. Signup logs the user in. Passwords: pwdlib[argon2]. 18+ only, consent recorded. No Authorization header path.
- Internal calls: header X-Internal-Token (INTERNAL_TOKEN), checked once for the whole /internal router, in wingmate_common. Fail closed if the token is unset. secrets.compare_digest. Missing/wrong token -> 404. /internal hidden from Swagger. Used by all services. knowledge-service guards every route except /health with the same check (require_internal_token; its paths are unchanged, so they stay in Swagger).
- Questionnaire proxy (session-service): GET /questionnaire and POST /questionnaire/answers relay knowledge-service's GET /users/{me}/questionnaire and POST /answers as they are (status and body). The user comes from the token only; a user_id in the body is a 422. knowledge-service unreachable or 5xx -> 503 service_unavailable.
- Budget: 50 min/week in parts. Server adds the gap since the previous user message, capped at 3 min. Summary only on explicit pause or when 50 min are used up. An abandoned part stays open until the weekly reset (insight-service closes it).
- Spec §6 says minutes; code stores seconds on purpose (spec = concept). Do not flag this again.
- Week rule: each user's reset day = the weekday of signup (user.created_at) in WEEK_TIMEZONE (setting, default "Asia/Jerusalem"). A week runs 7 days from 00:00 on that day. The week row (session.week, unique user_id + starts_on) is created lazily on the user's first activity in its window. Parts store seconds (session.part); minutes are shown rounded down. A part's first message adds 0 seconds; the budget (3000 s) is never exceeded.
- One LangGraph thread per week; parts in a week share it. Conversation history (FR12, step 5): list weeks, read a week's messages read-only with citations, delete a week's conversation.
- Safety (first graph node): keyword list (Hebrew + English) incl. obfuscation (symbol for a letter, optional vav/yod, spaces/dots between letters, repeated letters, niqqud, Unicode NFKC/homoglyphs) only RAISES A FLAG. Haiku classifies every message with recent context into none / history / current / imminent (structured output). Stop + ERAN 1201 only for current/imminent. history = continue gently, check in, show ERAN discreetly. If flagged AND the classifier fails -> show ERAN (fail-safe).
- Check-in: POST /safety/check-in {part_id, score 0-10}, own active part only (404 for another user's part, 409 if not active). Bands: 0-3 (CHECKIN_HELP_MAX) stay in the help screen and return HELP_THANKS; 4-6 (CHECKIN_CAREFUL_MAX) clear the crisis and turn on careful mode; 7-10 clear the crisis. Careful mode stays on for the rest of the part: then a flagged message stops even when the classifier says none or history.
- Crisis: a stop puts the part into crisis (crisis_since). While in crisis, recorded messages add 0 seconds. A check-in that clears the crisis restarts the gap, so crisis time before it is never counted.
- Risk alerts (session.risk_alert): level and time only, never text or reasoning. Level is "unclassified" when the classifier failed.
- The check-in bands and the keyword list are design defaults: a clinician sets and reviews them before launch.
- Memory: LangGraph PostgresSaver (conversation) + PostgresStore with semantic search (user facts, one namespace per user). Facts are written in the background by insight-service via an /internal endpoint, never in the chat hot path.
- RAG with verified citations: retrieve research (knowledge-service /research/search, sent with the user id so the research behind that user's answer findings is a candidate too) and top memories. Keep only sources above a relevance threshold; rank by similarity and evidence_level; phrase claims by evidence strength. Number sources [R1]/[M1]. Model returns structured output (text, cited ids, gives_advice). Code drops unknown ids; advice with no valid citation -> one retry telling the model exactly what was wrong -> else a supportive reply without advice. Save citations (kind research/memory/web).
- Questionnaire is background, not a source (PR 5 step 7b): the answers go into the respond prompt as "Background about the user", with no ids. They are never cited, never quoted back, and a [Q1] in a reply is dropped as an unknown id. Decision: this supersedes docs/spec.md, which lists "our own answer-to-research mapping" among the cited sources. The spec is not edited here, so it still says so until someone updates it.
- Langfuse: allowlist masking via mask_otel_spans. ALLOWED_KEYS in app/tracing.py is the only list of span attributes that leave unmasked; any other attribute becomes "[REDACTED]". Synthetic users: their trace ids go into a process-local set (register_synthetic_trace), and those traces skip the allowlist, but email/phone regex still applies to every trace. Numeric scores (risk_level, classifier_failed, has_citation, n_sources, stopped; external_labeled comes with web search in PR 7), user UUID never email, is_synthetic users (seed only) unmasked, plus email/phone regex.
- Tests: fake clock; Bedrock/Langfuse/other services mocked; each step ends with ruff + pytest green and a commit.
- Account delete (PR 5 step 9): DELETE /me takes {password} (401 when wrong). It sets user.deleting_at first; every write then answers 409 "account is being deleted" (the internal memory write answers 404). Knowledge and insight are asked in parallel with DELETE_TIMEOUT_S (default 10); any failure or timeout is 503 "Please try again in a moment", and the user row stays so a retry works. Locally: memory namespace, checkpoints of the week threads, citations, risk alerts, parts, weeks, and the user row last. After the response, a second sweep waits DELETE_SWEEP_DELAY_S (default 30) and clears the checkpoints and memory namespace again, for writes from requests in flight at the wipe; failures are logged, never raised.
- Hard time limits: the chat model and embeddings give up at LLM_TIMEOUT_S (default 20) with no retry; the safety classifier keeps SAFETY_TIMEOUT_S (5), because 20 s would leave no room under the deadline. A /chat past CHAT_DEADLINE_S (default 25) is a 503 and writes nothing: the graph runs on a worker thread, and its checkpoint writes stay in a buffer (app/agent/deferred.py) until the reply is in time. The app refuses to start unless CHAT_DEADLINE_S is below DELETE_SWEEP_DELAY_S.

## Known limitations
- Langfuse keeps masked traces (UUID only, no content) after an account delete.
- HTTP without TLS in the demo.
- No DB migrations yet: a new column such as user.deleting_at needs a fresh session schema.
