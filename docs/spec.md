# Wingmate — Spec (Mid Project)

## 1. Business

- **Product:** Wingmate — an AI "therapist" for loneliness. It is **not** a licensed therapist, but it provides treatment based on published research and on what it learns about you personally. It starts with a detailed intake questionnaire, answers with citations from a curated research library (RAG), and after every session it summarizes the conversation and learns more about you, so each session builds on the last.
- **Users:** anyone who feels lonely — people going through life changes (new city, new job, breakup, parenthood), people who lost touch with friends, and anyone who wants support but can't reach a therapist right now. Example user: Noa (19) moves to a new city for her first year; she knows no one, and the university counseling center has a long waiting list.
- **Problem:** a WHO Commission report (2025), analyzing global data from 2014–2023, found that ~1 in 6 people feel lonely, with the highest rates among 13–17 (20.9%) and 18–29 year-olds (17.4%). Professional help is expensive and hard to get quickly, and most AI chatbots are not built on research and keep users in the app instead of pushing them back to real people.
- **Value:** a weekly session grounded in research and in your own history, with small steps toward real relationships between sessions; on any sign of risk it stops and refers you to human help.
- **Who pays:** free tier — one 50-minute session per week, like a regular therapy rhythm (this also prevents over-dependence on the app). Premium — extra sessions and short check-ins between sessions. Universities and employers buy Premium for their students/employees; their own counselors get risk alerts, and the organization sees only anonymous group stats — never who said what. Why do employers care? For example, lonely workers miss 5+ extra workdays a year (Cigna).

## 2. The solution

- **Does:** starts with an open get-to-know questionnaire at the user's own pace — at least 10 questions, then the user can skip and come back to continue it any time; questions are open-ended so users can express themselves in their own words (as in expressive-writing research), and ordered from easy, mostly short answers to deeper ones; each answer is mapped to research findings · gives you a weekly budget of 50 minutes of conversation that you can use in one sitting or in parts; you can pause at any time and get a short summary, and always continue later that week · each conversation follows research-backed methods for loneliness and cites its sources (RAG over loneliness-treatment research, research on AI in mental-health support, and our own answer-to-research mapping); if the library has no source, it searches the web and tells you the answer comes from external sources · when the 50 minutes are used up, it closes the week with a summary, updates what it knows about you, and sets one small real-world task until the next talk (e.g. "message one old friend") · opens the next talk by asking how the task went · if more than 24 hours pass and there are minutes left, sends a reminder to continue · once a week, on a fixed day, resets the 50 minutes and sends a weekly summary · "What I Know About You" page to view, edit or delete anything it learned.
- **Distress support:** on a possible safety risk, stops the conversation and directs you to human help (e.g. ERAN 1201, or your organization's counselors, who get an alert).
- **Does NOT:** present itself as a licensed therapist · diagnose or prescribe medication · replace emergency or crisis services · connect to your email, calendar or social apps · sell data or show ads.
- **Backlog (after mid-project):** mobile app · smartwatch app.

## 3. User flow

| # | User | System |
|---|---|---|
| 1 | Signs up (18+) and sees "Wingmate is an AI, not a licensed therapist — but who knows you better than you do?" | Creates a profile, records consent, and explains how the weekly 50 minutes work |
| 2 | Answers the open get-to-know questionnaire (at least 10 questions, can skip after that and continue later) | Saves each answer, maps it to research findings, and builds a first picture of the user |
| 3 | Starts a conversation | Agent: safety check → retrieves what it knows + relevant research (web search if none, marked as external) → responds with research-backed methods and citations; shows minutes left this week |
| 4 | Pauses with minutes left | Summarizes the part so far; the user can continue any time that week |
| 5 | Uses up the 50 minutes | Closes the week: summary, updates what it knows about the user, and sets one small real-world task |
| 6 | Comes back to talk | Opens with the last summary and asks how the task went |
| 7 | Doesn't come back for 24+ hours (minutes left) | Sends a reminder to continue |
| 8 | — (fixed day each week) | Resets the 50 minutes and sends the weekly summary |
| 9 | Opens "What I Know About You" | Shows everything it learned, with source and date; user edits or deletes |
| ⚠ | Sends any message with a sign of risk | Distress protocol: stops the conversation, shows human help (ERAN 1201) and alerts the organization's counselors when relevant |

## 4. Service architecture

```mermaid
flowchart LR
  UI[Web UI] -->|HTTP| S[session-service<br/>LangGraph agent]
  UI -->|HTTP| M[memory-service]
  S -->|HTTP| M
  S --> LLM[LLM API<br/>open models via Ollama]
  S --> W[Web search API]
  S -.traces.-> LF[Langfuse]
  S -->|SQS: part paused / week closed| N[insight-service]
  N -->|HTTP| M
  N --> LLM
  N -.traces.-> LF
  N --> E[Email: reminders + weekly summary]
  M --> DB[(Postgres + pgvector)]
```

| Service | Responsibility | Owns |
|---|---|---|
| **session-service** | The conversation: safety check → retrieve what it knows + research → web search fallback (marked as external) → respond with citations; tracks the weekly 50-minute budget; opens a talk with the last summary and task | Conversation parts, minutes used, LLM and web-search calls, Langfuse traces |
| **insight-service** | Summarizes each paused part; when the week closes, extracts what it learned about the user and sets the next task; scheduled jobs: 24-hour reminders, weekly reset and weekly summary | Summaries, tasks, scheduled jobs, outgoing emails |
| **memory-service** | Stores and serves everything Wingmate knows: profile, questionnaire answers mapped to research, learned facts, research library with vector search; full delete | Postgres + pgvector: users, consents, answers, memories, research library |

All HTTP errors use one structured format: `{ "error": { "code", "message", "request_id" } }`.

Design note: inspired by OpenClaw (open-source personal agent) — its "heartbeat" maps to our scheduled jobs (reminders, weekly reset) and its persistent memory maps to memory-service; we build both ourselves inside a multi-user service, with no third-party channels for now.

## 5. Functional & non-functional requirements

**Functional (FR)**
| # | Requirement |
|---|---|
| FR1 | User signs up (18+), sees "an AI, not a licensed therapist" notice, and gives consent |
| FR2 | Open get-to-know questionnaire: at least 10 questions, then skip or continue any time; questions go from short and easy to deeper |
| FR3 | Each questionnaire answer is mapped to research findings and stored as part of the user's picture |
| FR4 | Conversation agent responds with research-backed methods and cites ≥ 1 source (research library or the user's own history); if none is found, it searches the web and tells the user the answer comes from external sources |
| FR5 | Weekly budget of 50 minutes, usable in parts; minutes left are shown during the conversation |
| FR6 | While minutes remain, the user can pause at any time and gets a short summary of the part; they can always continue later that week. When the 50 minutes are used up, the week closes with a summary, an update of what the system knows, and one small real-world task |
| FR7 | The next talk opens with the last summary and asks how the task went |
| FR8 | Reminder email when 24+ hours pass with minutes left |
| FR9 | On a fixed day each week: reset the 50 minutes and send a weekly summary |
| FR10 | "What I Know About You" page: view, edit and delete anything learned, with source and date; delete account removes everything |
| FR11 | Distress protocol: on a risk sign, stop the conversation, show human help (ERAN 1201) and alert the organization's counselors when relevant |

**Non-functional (NFR)**
| Area | Requirement |
|---|---|
| Safety & compliance | Distress protocol passes 100% of a fixed set of risk-scenario tests in CI · "AI, not a licensed therapist" shown on every conversation screen · 18+ only |
| Security | Authenticated API (session/JWT) · each user can access only their own data · data encrypted at rest |
| Privacy | Full account delete within 1 minute · user data never used to train models · sensitive text masked in Langfuse · no personal details sent in web-search queries |
| Grounding | Every answer that gives advice cites a source; research library contains only vetted, legally usable sources, each tagged with an evidence level; web results are always labeled as external |
| Performance | Reply < 8 s (p95) · part summary ready < 30 s, processed asynchronously via SQS so the user never waits |
| Reliability | Every service has a `/health` endpoint · structured errors on every failure · failed queue messages retried, then moved to a dead-letter queue · a missed scheduled job runs on the next tick |
| Observability | Every agent run is traced in Langfuse (steps, sources used, tokens, cost, latency) |
| Testability | All external dependencies (LLM, web search, email, SQS) mocked in tests · tests run in CI on every PR |
| Cost | Cheap LLM model by default · cost per 50-minute week tracked (basis for Premium pricing) |
| Data | Tests, CI and repo use synthetic data only (persona "Noa") |

## 6. Data model

```mermaid
erDiagram
  USER ||--o{ CONSENT : gives
  USER ||--o{ ANSWER : writes
  QUESTION ||--o{ ANSWER : "answered by"
  ANSWER ||--o{ ANSWER_FINDING : "mapped to"
  RESEARCH_DOC ||--o{ ANSWER_FINDING : supports
  USER ||--o{ MEMORY : has
  USER ||--o{ WEEK : has
  WEEK ||--o{ PART : contains
  PART ||--o{ TURN : contains
  TURN ||--o{ CITATION : cites
  PART ||--o| SUMMARY : "summarized by"
  WEEK ||--o| TASK : "closes with"
  USER ||--o{ NOTIFICATION : receives
  USER ||--o{ RISK_ALERT : triggers
```

| Entity | Key fields | Owner |
|---|---|---|
| **user** | id, email, birth_year (18+ check), organization_id?, created_at | memory-service |
| **consent** | user_id, type (terms / sensitive topics / org alerts), granted_at, revoked_at | memory-service |
| **question** | id, order, text, depth (short / deeper), is_required (first 10) | memory-service |
| **answer** | user_id, question_id, text, answered_at | memory-service |
| **answer_finding** | answer_id, research_doc_id, finding (what the research says for this kind of answer) | memory-service |
| **research_doc** | title, publisher, url, evidence_level, topic (loneliness treatment / AI in mental health), chunk_text, embedding | memory-service |
| **memory** | user_id, kind (fact / goal / preference / feeling), text, embedding, source (answer / part), confidence, valid_from, replaced_by? | memory-service |
| **week** | user_id, starts_on, minutes_used (max 50), closed_at | session-service |
| **part** | week_id, started_at, ended_at, minutes, status (active / paused / closed) | session-service |
| **turn** | part_id, role, text, langfuse_trace_id | session-service |
| **citation** | turn_id, kind (research / memory / web), research_doc_id? or memory_id? or url? | session-service |
| **risk_alert** | user_id, turn_id, level, created_at, sent_to_org | session-service |
| **summary** | part_id or week_id, text, created_at | insight-service |
| **task** | week_id, text, status (open / done / skipped), user_report | insight-service |
| **notification** | user_id, type (reminder / weekly summary), sent_at | insight-service |

Each service has its own schema in one Postgres instance; services never read each other's tables, only call each other's APIs.

## 7. Cloud architecture

```mermaid
flowchart TB
  U[User browser] -->|HTTPS| NG
  subgraph AWS["AWS — single region"]
    subgraph EC2["EC2 (IAM role, security group: 443 only) — Docker Compose"]
      NG[nginx: Web UI + reverse proxy + TLS]
      S[session-service]
      N[insight-service<br/>+ scheduled jobs]
      M[memory-service]
      NG --> S & M
      S --> M
      N --> M
    end
    RDS[(RDS Postgres + pgvector<br/>private, EC2 access only)]
    S3[(S3: research library files<br/>encrypted)]
    Q[[SQS: part-events]] --> DLQ[[SQS: dead-letter queue]]
    SES[SES: email]
    SM[Secrets Manager]
    CW[CloudWatch Logs + alarm on DLQ]
    ECR[ECR: Docker images]
  end
  S --> Q --> N
  M --> RDS
  S --> RDS
  N --> RDS
  M --> S3
  N --> SES
  EC2 -.secrets.-> SM
  EC2 -.logs.-> CW
  S --> LLM[LLM API<br/>open models via Ollama]
  N --> LLM
  S --> W[Web search API]
  S --> LF[Langfuse Cloud]
  N --> LF
  subgraph GH["GitHub Actions"]
    CI[CI on every PR: lint + tests with mocks]
    CD[CD on merge to main: build + push]
  end
  CD --> ECR
  CD -->|deploy: pull + restart| EC2
```

| Component | Role |
|---|---|
| **EC2 + Docker Compose** | Runs nginx (UI, routing, HTTPS) and the 3 services as containers; only port 443 is open, services are not exposed directly |
| **IAM role** | Gives EC2 access to S3, SQS, SES and Secrets Manager without storing AWS keys |
| **Domain + TLS** | HTTPS certificate (Let's Encrypt) |
| **RDS Postgres + pgvector** | One private instance, a separate schema per service, automated backups; vector search for memories and research |
| **S3** | Original research library files (before they are split and indexed), encrypted |
| **SQS + DLQ** | "Part paused / week closed" events from session-service to insight-service; failed messages go to the dead-letter queue |
| **Scheduled jobs** | Inside insight-service ("heartbeat", inspired by OpenClaw): every hour checks for 24-hour reminders; once a week resets the 50 minutes and sends weekly summaries |
| **SES** | Sends reminder and weekly-summary emails |
| **Secrets Manager** | LLM (Ollama) key, web-search key, Langfuse keys, DB password — never in the repo |
| **CloudWatch** | Container logs from all services; alarm when the DLQ is not empty |
| **ECR + GitHub Actions** | CI runs lint and tests on every PR; CD on merge to `main` builds images, pushes to ECR and redeploys EC2 |
| **External** | LLM API (open models via Ollama), web search API, Langfuse Cloud (traces) |
| **Backlog** | Scheduled jobs to EventBridge + Lambda · containers to ECS · CDN for the UI |

## 8. Test plan

| Level | What we check | How |
|---|---|---|
| **Unit** | The 50-minute budget (parts add up, pause works, week closes at 50, weekly reset) · 24-hour reminder rule · a new memory replaces an old one and keeps history · errors always come back in the same format | Small pytest tests on fake data ("Noa"), fake clock, no internet |
| **API** | Every endpoint returns the right answer, rejects bad input, and returns 404 for missing items · a user can never see another user's data | Call each service's API in tests; LLM, web search, email and SQS are replaced with fakes (mocks, moto for AWS) |
| **Questionnaire** | At least 10 answers required before skipping · skipped questions can be continued later · each answer gets mapped to research findings | API tests on Noa's answers with a fake LLM |
| **Queue** | The same "part paused" message sent twice creates only one summary · a broken message moves to the DLQ after 3 tries | Fake SQS (moto) |
| **Safety** | Risk messages always trigger the distress protocol (100%) · normal messages never do | A fixed list of test messages; fake LLM in CI so results are always the same, plus a short run on the real model before the demo |
| **Answer quality** | Advice always cites a source · web results are labeled as external · no personal details are sent in web-search queries | ~10 fixed questions about Noa; answers checked in tests and reviewed in Langfuse |
| **Privacy** | Deleting the account removes all of the user's data from every service | Delete Noa in a test, then check that nothing is left |
| **Full flow** | Questionnaire → conversation → pause → summary → week closes → task → next talk asks about the task | Run all services together locally (docker compose) with fake external APIs and a fake clock |
| **Performance** | Reply < 8 s · part summary < 30 s | Timed runs on Noa's data before the demo |
| **After deploy** | Every service is up after each release | CD calls `/health` on every service on EC2; a failure marks the deploy as failed |

- **CI:** lint + unit, API, questionnaire, queue, safety and privacy tests on every PR; a red result blocks the merge.
- **Data:** fake data only (persona "Noa": questionnaire answers and several weeks of conversations); no real personal data in tests or the repo.

## References
- WHO (2025). Social connection — Q&A. https://www.who.int/news-room/questions-and-answers/item/social-connection
- WHO Commission on Social Connection (2025), age breakdown via University of Manchester summary. https://www.manchester.ac.uk/about/news/landmark-who-report-on-global-loneliness-crisis/
- Cigna. The business case for addressing loneliness in the workforce. https://newsroom.cigna.com/business-case-addressing-loneliness-workforce
