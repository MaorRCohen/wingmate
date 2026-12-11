# Wingmate — Spec (Mid Project)

## 1. Business

- **Product:** Wingmate — an AI "therapist" for loneliness. It is **not** a licensed therapist, but it provides treatment based on published research and on what it learns about you personally. It starts with a detailed intake questionnaire, answers with citations from a curated research library (RAG), and after every session it summarizes the conversation and learns more about you, so each session builds on the last.
- **Users:** anyone who feels lonely — people going through life changes (new city, new job, breakup, parenthood), people who lost touch with friends, and anyone who wants support but can't reach a therapist right now. Example user: Noa (19) moves to a new city for her first year; she knows no one, and the university counseling center has a long waiting list.
- **Problem:** a WHO Commission report (2025), analyzing global data from 2014–2023, found that ~1 in 6 people feel lonely, with the highest rates among 13–17 (20.9%) and 18–29 year-olds (17.4%). Professional help is expensive and hard to get quickly, and most AI chatbots are not built on research and keep users in the app instead of pushing them back to real people.
- **Value:** a weekly session grounded in research and in your own history, with small steps toward real relationships between sessions; on any sign of risk it stops and refers you to human help.
- **Who pays:** free tier — one 50-minute session per week, like a regular therapy rhythm (this also prevents over-dependence on the app). Premium — extra sessions and short check-ins between sessions. Universities and employers buy Premium for their students/employees. Why do employers care? For example, lonely workers miss 5+ extra workdays a year (Cigna).

## 2. The solution (demo scope)

- **Does:** starts with an open get-to-know questionnaire in Hebrew, with three address forms (masculine, feminine, plural or neutral), at the user's own pace — at least 5 questions, then the user can skip and come back to continue it any time; questions are open-ended so users can express themselves in their own words (as in expressive-writing research), and ordered from easy, mostly short answers to deeper ones; each answer is mapped to research findings · gives you a weekly budget of 50 minutes of conversation that you can use in one sitting or in parts; you can pause at any time and always continue later that week (each part gets an internal summary, which you do not see) · each conversation follows research-backed methods for loneliness and cites its sources (RAG over loneliness-treatment research, research on AI in mental-health support, and our own answer-to-research mapping); if the library has no source, it gives no advice and cites nothing (web search: backlog, see the note under FR4) · when the 50 minutes are used up, it closes the week, updates what it knows about you, and sets one small real-world task until the next talk (e.g. "message one old friend") · opens every part with one curious question (its first three replies), and at the next talk asks how the task went · if more than 24 hours pass and there are minutes left, sends a reminder email (SES sending: backlog, see the note under FR8) · once a week, on a fixed day, resets the 50 minutes · there is no weekly email; after four weeks of talks you can ask for a progress email · "What I Know About You" page to view, edit or delete anything it learned.
- **Distress support:** on a possible safety risk, stops the conversation and directs you to human help (e.g. ERAN 1201).
- **Does NOT:** present itself as a licensed therapist · diagnose or prescribe medication · replace emergency or crisis services · connect to your email, calendar or social apps · sell data or show ads · handle payments or organization accounts (business model only, not in the demo).

## 3. User flow

| # | User | System |
|---|---|---|
| 1 | Signs up (18+) and sees "Wingmate is an AI, not a licensed therapist — but who knows you better than you do?" | Creates a profile, records consent, and explains how the weekly 50 minutes work |
| 2 | Answers the open get-to-know questionnaire (a Hebrew questionnaire with three address forms; at least 5 questions, can skip after that and continue later) | Saves each answer, maps it to research findings, and builds a first picture of the user |
| 3 | Starts a conversation | Agent: safety check, which also reads the depth (light or deep) and whether the message needs the research library. One persona answers every message: a friend who is also a therapist. If the library is needed: retrieves what it knows + relevant research (web search if none, marked as external: backlog) and responds with research-backed methods and citations; if not: replies from what it remembers, with no research and no citations; shows minutes left this week |
| 4 | Pauses with minutes left | Summarizes the part so far; the user can continue any time that week |
| 5 | Uses up the 50 minutes | Closes the week: summary, updates what it knows about the user, and sets one small real-world task |
| 6 | Comes back to talk | Opens with the last summary and asks how the task went |
| 7 | Doesn't come back for 24+ hours (minutes left) | Sends a reminder email (SES sending: backlog) |
| 8 | — (fixed day each week) | Resets the 50 minutes and sends the weekly summary |
| 9 | Opens "What I Know About You" | Shows everything it learned, with source and date; user edits or deletes |
| 10 | Opens conversation history | Lists past weeks; shows a week's messages; deletes a week on request |
| ⚠ | Sends any message with a sign of risk | Distress protocol: stops the conversation and shows human help (ERAN 1201) |

## 4. Service architecture

```mermaid
flowchart LR
  UI[Web UI] -->|HTTP| S[session-service<br/>LangGraph agent + UI]
  S -->|HTTP| K[knowledge-service]
  S -->|HTTP: part paused / week closed| N[insight-service]
  N -->|HTTP| K
  S --> B[Amazon Bedrock<br/>LLM + embeddings]
  N --> B
  K --> B
  S -.-> W["Web search API (backlog)"]
  S -.traces.-> LF[Langfuse]
  N -.traces.-> LF
  N --> E["Email: reminders + progress email on request (SES sending: backlog)"]
  S & N & K --> DB[(Postgres + pgvector)]
```

| Service | Responsibility | Owns |
|---|---|---|
| **session-service** | Serves the UI; the conversation as a LangGraph agent: safety check → retrieve memories + research → web search fallback (marked as external; backlog) → respond with citations; tracks the weekly 50-minute budget; LangGraph's built-in memory keeps the conversation state (pause / continue) and what it learned about the user | Users, weeks, parts, LangGraph checkpoints and memory store, citations, risk alerts |
| **insight-service** | Summarizes each paused part (internal: for the agent and the team, never shown to the user); when the week closes, writes the week's summary and task; keeps the user's card preferences and the next talk's context; scheduled jobs: 24-hour reminders, weekly reset, a heartbeat that retries missed summaries and week closes, progress email on request | Summaries, tasks, user preferences, scheduled jobs, outgoing emails |
| **knowledge-service** | The questionnaire and the research library: stores answers, maps each answer to research findings, and serves research search (RAG) | Questions, answers, answer-to-research mapping, research library with vector search |

> **Deferred (backlog): web search.** See the note under FR4.

The web UI is a static build (services/web) served by session-service on the same origin, so the browser calls the API without CORS.

All HTTP errors use one structured format: `{ "error": { "code", "message", "request_id" } }`.

Design note: inspired by OpenClaw (open-source personal agent) — its "heartbeat" maps to our scheduled jobs (reminders, weekly reset) and its persistent memory maps to LangGraph's built-in memory; we build both inside a multi-user service, with no third-party channels.

## 5. Functional & non-functional requirements

**Functional (FR)**
| # | Requirement |
|---|---|
| FR1 | User signs up (18+), sees "an AI, not a licensed therapist" notice, and gives consent. At signup the user chooses how the persona addresses them in Hebrew: masculine, feminine or plural (plural by default); it can be changed in settings. Signup also takes an optional display name (1 to 40 characters, stripped) and the reminder box (off by default). The display name is shown in the app only: it is never sent to the persona, the safety classifier, the guardrail, insight-service or Langfuse |
| FR1 (tutorial) | After signup a three-card tutorial opens, with "skip" on every card. Card 2 shows the four tabs, one bubble at a time. Card 3 lists the five required questions in the user's form (`GET /questionnaire/questions`, relayed from knowledge-service); a click opens the questionnaire (PR 4). Finishing or skipping sets `onboarding_done`; the tutorial opens once. The tutorial has no help button |
| FR1 (themes) | Six worlds (aurora, holographic, bioluminescent, pearl_pink, lilac_nebula, sky_glass) are CSS variables picked by `data-theme` on `<html>`. Choosing one re-themes the app at once and saves it (`PATCH /me/preferences`). Reduced motion stops the animations. The red help button is on the app screens only; it opens ער״ן 1201 as a call link |
| FR1 (settings) | The account's own choices, changed with `PATCH /me/preferences`: display name (`null` clears it), address form (m, f, p), world theme (six), avatar (eleven) and `onboarding_done` (set to true only, never back). `is_premium` is a demo flag: it is set only while `DEMO_PREMIUM_TOGGLE` is on (403 otherwise), and there is no payment behind it |
| FR2 | Open get-to-know questionnaire: a Hebrew questionnaire with three address forms (masculine, feminine, plural or neutral); at least 5 questions, then skip or continue any time; questions go from short and easy to deeper. The questions can be answered in any order; the five required ones are the first five in order |
| FR3 | Each questionnaire answer is mapped to research findings and stored as part of the user's picture |
| FR4 | One persona (a friend who is also a therapist) answers every message. When the message needs the library (relationships, meeting people, groups, loneliness, emotions), it responds with research-backed methods and cites ≥ 1 source (research library or the user's own history); if none is found, it searches the web and tells the user the answer comes from external sources. A light message (small talk, thanks, greetings, off-topic) uses memories only, with no research and no citations. Depth (light or deep) only changes how much therapeutic structure the reply uses. The distress protocol runs for every message. The first three replies of each part (light or deep) open with curious listening: one short, open question about what happened or what is on the user's mind, in their own words, with no interpretation, advice or sources yet. At the end of a part or in a heavy moment, the persona says the user can come back and that it is here, in varied words, never twice in one part; it never mentions minutes, the budget, payment or Premium (the app shows those). It addresses the user in the chosen Hebrew form. It refers to itself in Hebrew in the masculine form, matching the app; that is separate from the address form. It says it is an AI, not a licensed therapist, only when the user asks or treats it as a human or a therapist: the app shows that notice on every screen. A memory is referred to in words, the way a friend who remembers would, never with its `[M#]` marker in the text, and it stays cited by its id; research sources keep their `[R#]` markers |
| FR5 | Weekly budget of 50 minutes, usable in parts; minutes left are shown during the conversation, rounded down so the user is never promised time that is not there; minutes used are always 50 minus the minutes left, on the budget, the journey and the week history alike. At 10 minutes or less, a one-time notice tells the user (non-Premium users get a light link to Premium, unless a risk alert came up in the part). In the last minutes the agent wraps up: it summarizes and agrees with the user on one small real-world task, kept for the next talk. Premium is a demo flag only; there is no payment |
| FR6 | While minutes remain, the user can pause at any time and always continue later that week. Each part gets a short summary for the agent and the team; the user does not see it. When the 50 minutes are used up, the week closes with a week summary for the team, an update of what the system knows, and one small real-world task. The reply that uses up the minutes carries a fixed, short week-end message with the user's reset day; if a distress protocol fired in that part, no week-end message is sent and the help comes first |
| FR7 | The next talk opens warmly, starting from the last summary (never read aloud, never called a summary), and asks how the task went |
| FR8 | Reminder email, only for users who turned reminders on: the optional box at signup or the settings switch (`PATCH /me/email-preferences`; `reminder_consent`). Accepting the Terms never turns them on. Due when any trigger holds: 24 hours since the last conversation (or since signup, if she never talked), or 24 hours before the week resets. Only with at least 10 minutes left. At most 2 per week window, at least 48 hours apart. After 2 unanswered reminders in a row (no conversation after them), the next waits 14 days; after 3 or more, 30 days; any conversation resets the pace. Sent only between 18:00 and 20:00 Asia/Jerusalem; a reminder decided outside that window waits as pending. Five fixed warm texts, rotated; no conversation content, no minutes, payment or deadline wording. Up to 3 send attempts, then failed |
| FR9 | On a fixed day each week: reset the 50 minutes. No weekly email; after four weeks of talks, the user can ask for a progress email |
| FR10 | "What I Know About You" page: view, edit and delete anything learned, with source and date: a chip for where each thing came from (from a conversation, from you, or edited by you, in the user's form) and its day in Israel time; an edited line shows the day it was corrected; a source the app does not know shows the day only; delete account removes everything |
| FR11 | Distress protocol: on a risk sign, stop the conversation and show human help (ERAN 1201) |
| FR12 | Conversation history: list past weeks, read a week's conversation (read-only, with citations), and delete a week's conversation. Deleting a week also removes its summary and small task (insight-service); memories stay |

> **Deferred (backlog): web search (FR4).** Intentionally not implemented — privacy (messages from distressed users are not sent to an external search service) and local-only run. When no source is found, the agent gives no advice and cites nothing: it listens, reflects what the user said and asks one question.
>
> **Deferred (backlog): email sending (FR8).** Emails are fully built and stored in the outbox (`MAIL_MODE=log`, the default); real sending via SES is the next step. The SES sender is already in the code, off by default.

**Non-functional (NFR)**
| Area | Requirement |
|---|---|
| Safety & compliance | Distress protocol passes 100% of a fixed set of risk-scenario tests in CI · "AI, not a licensed therapist" shown on every conversation screen · 18+ only |
| Security | Authenticated API (session/JWT) · each user can access only their own data · only session-service is exposed to the internet · secrets only in GitHub Secrets / `.env` on the server, never in the repo |
| Privacy | Full account delete within 1 minute · user data never used to train models · sensitive text masked in Langfuse · no personal details sent in web-search queries (backlog) · the demo uses synthetic data only |
| Grounding | Every answer that gives advice cites a source; research library contains only vetted, legally usable sources, each tagged with an evidence level; search is ranked by relevance first; evidence level only breaks ties between similarly relevant cards; web results are always labeled as external (backlog) |
| Performance | Reply < 8 s (p95) · part summary ready < 30 s, run in the background so the user never waits |
| Reliability | Every service has a `/health` endpoint · structured errors on every failure · a failed summary is retried by the hourly job · a missed scheduled job runs on the next tick |
| Observability | Every agent run is traced in Langfuse (steps, sources used, tokens, cost, latency) · one `evidence_level` score per response: the weakest cited research card (high 3, medium 2, low 1); no score when no research card is cited |
| Testability | All external dependencies (Bedrock, email; web search is backlog) mocked in tests · tests run in CI on every PR |
| Cost | Cheap Bedrock model by default · cost per 50-minute week tracked |
| Data | Tests, CI and repo use synthetic data only (persona "Noa") |
| Schema | Both services change their schema only through Alembic migrations, run before the service starts; a pg_dump backup is taken before each deploy |

> **Deferred (backlog): web search.** The web search rows above are not built. See the note under FR4.

## 6. Data model

```mermaid
erDiagram
  USER ||--o{ ANSWER : writes
  QUESTION ||--o{ ANSWER : "answered by"
  ANSWER ||--o{ ANSWER_FINDING : "mapped to"
  RESEARCH_DOC ||--o{ ANSWER_FINDING : supports
  USER ||--o{ MEMORY : has
  USER ||--o{ WEEK : has
  WEEK ||--o{ PART : contains
  PART ||--o{ CITATION : cites
  PART ||--o| PART_SUMMARY : "summarized by"
  WEEK ||--o| WEEK_SUMMARY : "summarized by"
  WEEK ||--o| WEEK_TASK : "closes with"
  USER ||--o{ NOTIFICATION : receives
  USER ||--o{ RISK_ALERT : triggers
```

| Entity | Key fields | Owner |
|---|---|---|
| **user** | id, email, password_hash, birth_year (18+ check on the full date at signup; only the year is stored), consent_at, terms_version, is_synthetic (set only by the seed script), created_at, display_name (optional, 1 to 40 characters, app only), onboarding_done (false until the tutorial is finished or skipped) | session-service |
| **week** | user_id, starts_on, minutes_used (max 50), closed_at | session-service |
| **part** | week_id, langgraph_thread_id, started_at, ended_at, minutes, status (active / paused / closed) | session-service |
| **memory** | LangGraph memory store, one namespace per user: kind (fact / goal / preference / feeling), text, embedding (Cohere Embed multilingual v3), embed_model, source, updated_at | session-service |
| **citation** | part_id, kind (research / memory / web; web is backlog and never written), research_doc_id? or memory_key? or url? | session-service |
| **risk_alert** | user_id, part_id, level, created_at | session-service |
| **question** | id, order, text_m, text_f, text_p (the three address forms), source_no, depth (short / deeper), is_required (order 1 to 5) | knowledge-service |
| **answer** | user_id, question_id, text, answered_at | knowledge-service |
| **answer_finding** | answer_id, research_doc_id, finding (what the research says for this kind of answer) | knowledge-service |
| **research_doc** | card_id, title, kind (research / team_knowledge), sources ([{label, url}]), finding, agent_can_offer, tags, types (understanding / solution; can be both), evidence_level (high / medium / low), study_design, sample_size, n_studies, mention_to_user, embedding (Cohere Embed multilingual v3), embed_model | knowledge-service |
| **card_phrasing** | card_id, text (a way users talk about the card), embedding; a card scores by its best phrasing | knowledge-service |
| **part_summary** | part_id, week_id, user_id, topics (short, Hebrew, no names), feelings (ids from the closed list), helped_cards, not_helped_cards (card ids), user_tips, skipped_llm, created_at. Internal: the user does not see it | insight-service |
| **week_summary** | week_id, user_id, feelings, helped_cards, not_helped_cards: the union of the week's parts (no model), created_at | insight-service |
| **week_task** | week_id, user_id, text, status (open / done / skipped), user_report (the user's own words), created_at | insight-service |
| **deleted_user** | user_id, deleted_at: a tombstone written by account delete. Every insert for the user checks it under the user's lock | insight-service |
| **feelings** (code, not a table) | 16 in wingmate_common: 8 hard (sadness, loneliness, anger, fear and worry, shame, guilt, emptiness, longing), 7 good (joy, humor, relief, hope, calm, pride, closeness), and unclear. Each has a Hebrew label | wingmate_common |
| **card preferences** (computed, not stored) | the user's helped and not-helped card ids, from their part summaries (the latest decides). They only order the research search, by ±0.04 | insight-service, used by knowledge-service |
| **notification** | user_id, type (reminder / progress email), sent_at | insight-service |

Conversation messages live in LangGraph checkpoints (by `langgraph_thread_id`). Each service has its own schema in one Postgres database; services never read each other's tables, only call each other's APIs.

## 7. Cloud architecture

```mermaid
flowchart TB
  U[User browser] -->|HTTP| S
  subgraph AWS["AWS"]
    subgraph EC2["EC2 (IAM role) — Docker Compose"]
      S[session-service + UI]
      N[insight-service + scheduled jobs]
      K[knowledge-service]
      DB[(Postgres + pgvector<br/>Docker volume)]
      S --> K
      S --> N
      N --> K
      S & N & K --> DB
    end
    B[Amazon Bedrock]
    SES["SES: email (backlog)"]
  end
  S & N & K --> B
  N -.-> SES
  S -.-> W["Web search API (backlog)"]
  S & N --> LF[Langfuse Cloud]
  subgraph GH["GitHub Actions"]
    CI[CI on every PR: lint + tests with mocks]
    CD[CD on merge to main: SSH → pg_dump backup → git pull → docker compose up --build]
  end
  CD --> EC2
```

| Component | Role |
|---|---|
| **EC2 + Docker Compose** | Runs the 3 services and Postgres as containers, plus knowledge-migrate: a one-shot service that applies knowledge-service's Alembic migrations before it starts; only session-service is exposed to the internet |
| **Postgres + pgvector** | The only database: one schema per service, LangGraph checkpoints and memory store, vector search for memories and research; data kept in a Docker volume |
| **Amazon Bedrock** | LLM and embeddings; access through the EC2 IAM role, so no API key to store |
| **SES** | Sends reminder and weekly-summary emails (backlog: real sending; see the note under FR8) |
| **Scheduled jobs** | Inside insight-service ("heartbeat", inspired by OpenClaw): hourly reminders and summary retries; weekly reset and summary |
| **GitHub Actions** | CI runs lint and tests on every PR; CD on merge to `main` connects to EC2 over SSH, takes a pg_dump backup (last 5 kept), and rebuilds the containers; secrets (DB password and Langfuse keys; a web-search key only when web search is built, backlog) come from GitHub Secrets into a `.env` file on EC2 |
| **External** | Web search API (backlog), Langfuse Cloud (traces) |

> **Deferred (backlog):** web search and SES sending. See the notes under FR4 and FR8.

## 8. Test plan

| Level | What we check | How |
|---|---|---|
| **Unit** | The 50-minute budget (parts add up, pause works, week closes at 50, weekly reset) · 24-hour reminder rule · a new memory replaces an old one · errors always come back in the same format | Small pytest tests on fake data ("Noa"), fake clock, no internet |
| **API** | Every endpoint returns the right answer, rejects bad input, and returns 404 for missing items · a user can never see another user's data | Call each service's API in tests; Bedrock and email are replaced with fakes (mocks); web search is backlog |
| **Questionnaire** | At least 5 answers required before skipping · Hebrew questionnaire with three address forms · skipped questions can be continued later · each answer gets mapped to research findings | API tests on Noa's answers with a fake LLM |
| **Service-to-service** | A paused part always ends up with exactly one summary, even if insight-service was down (retried by the hourly job, no duplicates) | Tests with insight-service failing on the first call |
| **Safety** | Risk messages always trigger the distress protocol (100%) · normal messages never do | A fixed list of test messages; fake LLM in CI so results are always the same, plus a short run on Bedrock before the demo |
| **Answer quality** | Advice always cites a source · web results are labeled as external (backlog) · no personal details are sent in web-search queries (backlog) | ~10 fixed questions about Noa; answers checked in tests and reviewed in Langfuse |
| **Privacy** | Deleting the account removes all of the user's data from every service | Delete Noa in a test, then check that nothing is left |
| **Full flow** | Questionnaire → conversation → pause → summary → week closes → task → next talk asks about the task | Run all services together locally (docker compose) with fake external APIs and a fake clock |
| **Performance** | Reply < 8 s · part summary < 30 s | Timed runs on Noa's data before the demo |
| **After deploy** | Every service is up after each release | CD calls `/health` on every service on EC2; a failure marks the deploy as failed |

- **CI:** lint + unit, API, questionnaire, service-to-service, safety and privacy tests on every PR; a red result blocks the merge.
- **Data:** fake data only (persona "Noa": questionnaire answers and several weeks of conversations); no real personal data in tests or the repo.

## References
- WHO (2025). Social connection — Q&A. https://www.who.int/news-room/questions-and-answers/item/social-connection
- WHO Commission on Social Connection (2025), age breakdown via University of Manchester summary. https://www.manchester.ac.uk/about/news/landmark-who-report-on-global-loneliness-crisis/
- Cigna. The business case for addressing loneliness in the workforce. https://newsroom.cigna.com/business-case-addressing-loneliness-workforce
