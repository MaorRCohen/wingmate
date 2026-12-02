# Wingmate — Spec (Mid Project)

## 1. Business

- **Product:** Wingmate — an AI friend that, over time, becomes a digital mirror of you. It learns your life from your conversations with it and from the platforms you connect (Gmail, Google Calendar, WhatsApp, Instagram, LinkedIn, smartwatch and more).
- **Users:** everyone who wants a friend who truly knows them, almost like a second self — people going through life changes (new city, new job, breakup, parenthood), busy people who lose touch without noticing, and anyone facing a hard decision or a rough week. Example user: a student. Noa (19) moves to a new city for her first year; she knows no one, and her high-school best friend is drifting away. Wingmate notices 5 weeks of silence and suggests a call.
- **Problem:** life gets busy and the important things slip: friendships fade quietly, stress builds up unnoticed, and when you are stuck on a decision, no one knows your full story well enough to advise you. Loneliness is the clearest sign: a WHO Commission report (2025), analyzing global data from 2014–2023, found that ~1 in 6 people feel lonely, with the highest rates among 13–17 (20.9%) and 18–29 year-olds (17.4%).
- **Value:** keeps you close to the people who matter, and serves as a personal "psychologist" (not real therapy) and a good friend for advice when needed — after all, who knows you better than you do?
- **Who pays:** individuals get a free tier (chat + one source, e.g. a guided Instagram data upload) or pay for Premium (all sources, proactive nudges, voice, smartwatch). Universities and employers buy Premium for all their students/employees. In return, users in distress are referred to the organization's own counselors, and the organization gets anonymous group stats (e.g. "40% of first-years felt lonely this month") — never who said what. Why do employers care? For example, lonely workers miss 5+ extra workdays a year (Cigna).

## 2. The solution

- **Does:** chats with you and turns details about people, goals and feelings into editable memories ("What I Know About You" page) · tracks how often you stay in touch (Gmail, Google Calendar, guided Instagram data upload) · notices when a friendship fades and suggests reconnecting, e.g. drafts a message for you to send · gives advice grounded in your past and a curated research library (RAG).
- **Distress support:** on a possible safety risk, pauses the regular flow and directs you to human help (e.g. ERAN 1201).
- **Does NOT:** diagnose or provide therapy · ask for your social-media passwords · record or listen to calls · send messages on your behalf · sell data or show ads · store more about other people than needed (name, relationship, contact dates).
- **Backlog (after mid-project):** mood check-in and mood-vs-meetings view · CBT "check a thought" exercise · smartwatch heart-rate vs. events · WhatsApp export · live platform connections via MCP (direct Instagram when the platform allows, LinkedIn and more) · proactive nudges · voice · mobile app · organization accounts and group stats.

## 3. User flow

| # | User | System |
|---|---|---|
| 1 | Signs up (18+) and sees "Wingmate is an AI, not a therapist" | Creates a profile and records consent per source |
| 2 | Connects Gmail + Google Calendar and/or follows a 3-step guide to download and upload their Instagram data | Imports in the background, parses the files and computes contact frequency per person |
| 3 | Opens the Friends dashboard | Shows drifting contacts ("You talked with Dani weekly; 6 weeks of silence") and offers a draft message |
| 4 | Asks for advice: "Should I talk to my manager?" | Agent: safety check → retrieves memories + research → answers with citations |
| 5 | Shares something new in the chat | After the chat, extracts memories; confirms sensitive ones and asks when unsure |
| 6 | Opens "What I Know About You" or "My Sources" | Shows every memory with its source and date; user edits or deletes a memory, or disconnects a source (deletes all its data) |
| ⚠ | Sends any message with a sign of risk | Distress protocol: stops the normal flow and shows human help (ERAN 1201) |

## 4. Service architecture

```mermaid
flowchart LR
  UI[Web UI] -->|HTTP| F[friend-service<br/>LangGraph agent]
  UI -->|HTTP| M[memory-service]
  UI -->|HTTP| I[ingest-service]
  F -->|HTTP| M
  F --> LLM[LLM API]
  F -.traces.-> LF[Langfuse]
  I --> G[Gmail / Calendar APIs]
  I -->|raw data + uploads| S3[(S3)]
  I -->|SQS: contact events| M
  M --> DB[(Postgres + pgvector)]
```

| Service | Responsibility | Owns |
|---|---|---|
| **friend-service** | Agent: safety check → retrieve → advise with citations → turn drift alerts into a friendly nudge + draft message → extract memories after chat | Conversations, LLM calls, Langfuse traces |
| **memory-service** | Stores everything Wingmate knows; links contact events to one person; computes each person's usual contact rhythm and flags drift (> 2× usual gap and ≥ 3 weeks; plain rules, no AI); full delete per source | Postgres + pgvector: memories, people, contact events and stats, research library, consents |
| **ingest-service** | Pulls Gmail + Calendar, parses guided Instagram data uploads, extracts contact events (who, when, type) and forwards them | Google OAuth tokens, raw data and uploads in S3, SQS producer |

All HTTP errors use one structured format: `{ "error": { "code", "message", "request_id" } }`.

## 5. Functional & non-functional requirements

**Functional (FR)**
| # | Requirement |
|---|---|
| FR1 | User signs up (18+), sees an "AI, not a therapist" notice, and gives consent per source |
| FR2 | User connects Gmail + Google Calendar (OAuth) and/or uploads an Instagram data export via a 3-step guide |
| FR3 | System extracts contact events (who, when, type), links them to one person, and asks the user when unsure ("Is @dani_k Dani from the army?") |
| FR4 | System computes each person's usual contact rhythm and flags drift (> 2× usual gap and ≥ 3 weeks) |
| FR5 | Friends dashboard shows drifting contacts and offers a draft message (never sent automatically) |
| FR6 | Chat agent answers advice questions with citations from the user's memories and the research library (each document tagged with its evidence level) |
| FR7 | After each chat, the agent extracts memories (fact / goal / preference / feeling); a newer memory replaces an outdated one while history is kept; sensitive memories (health, relationships, money) are saved only after confirmation |
| FR8 | "What I Know About You" page: view, edit and delete any memory, with its source and date |
| FR9 | "My Sources" page: disconnect a source, which deletes all data from it |
| FR10 | Distress protocol: on a risk sign, stop the normal flow and show human help (ERAN 1201) |

**Non-functional (NFR)**
| Area | Requirement |
|---|---|
| Safety & compliance | Distress protocol passes 100% of a fixed set of risk-scenario tests in CI · AI disclosure on every chat screen · 18+ only |
| Security | Authenticated API (session/JWT) · each user can access only their own data · OAuth tokens encrypted at rest · no social-media passwords, ever |
| Privacy | Full delete per source within 1 minute · user data never used to train models · sensitive text masked in Langfuse · other people stored only as name, relationship and contact dates |
| Grounding | Every advice answer cites ≥ 1 source, or says "I have no source for this" |
| Performance | Chat reply < 8 s (p95) · importing 3 months of data < 2 min, asynchronously via SQS; the UI never blocks |
| Reliability | Every service has a `/health` endpoint · structured errors on every failure · failed queue messages retried, then moved to a dead-letter queue |
| Observability | Every agent run is traced in Langfuse (steps, tokens, cost, latency) |
| Testability | All external dependencies (Gmail, Calendar, LLM, S3, SQS) mocked in unit tests · tests run in CI on every PR |
| Cost | Cheap LLM model by default · token use and cost per chat tracked |
| Data | Tests, CI and repo use synthetic data only (persona "Noa") |

## 6. Data model

```mermaid
erDiagram
  USER ||--o{ SOURCE : connects
  USER ||--o{ CONSENT : gives
  USER ||--o{ PERSON : knows
  USER ||--o{ MEMORY : has
  USER ||--o{ CONVERSATION : has
  SOURCE ||--o{ CONTACT_EVENT : produces
  SOURCE ||--o{ MEMORY : "origin of"
  PERSON ||--o{ CONTACT_EVENT : "involved in"
  PERSON ||--o{ MEMORY : about
  PERSON ||--o{ NUDGE : receives
  CONVERSATION ||--o{ TURN : contains
  TURN ||--o{ CITATION : cites
  CITATION }o--o| MEMORY : "memory or"
  CITATION }o--o| RESEARCH_DOC : "research doc"
```

| Entity | Key fields | Owner |
|---|---|---|
| **user** | id, email, birth_year (18+ check), created_at | memory-service |
| **consent** | user_id, source_id?, type (source / sensitive topics), granted_at, revoked_at | memory-service |
| **source** | user_id, kind (gmail / calendar / instagram), status, raw_s3_key, connected_at — delete cascades to its events and memories | memory-service |
| **person** | user_id, display_name, relationship, identifiers (emails, handles), usual_gap_days, last_contact_at, is_drifting | memory-service |
| **contact_event** | person_id, source_id, type (email / meeting / message), occurred_at — no message content | memory-service |
| **nudge** | person_id, created_at, status (shown / draft copied / dismissed), followed_by_contact_at — feeds the North Star metric | memory-service |
| **memory** | user_id, person_id?, source_id?, kind (fact / goal / preference / feeling), text, embedding, confidence, is_sensitive, valid_from, replaced_by? | memory-service |
| **research_doc** | title, publisher, url, evidence_level, chunk_text, embedding (shared library, not per user) | memory-service |
| **conversation / turn** | user_id, started_at · turn: role, text, langfuse_trace_id | friend-service |
| **citation** | turn_id, memory_id or research_doc_id | friend-service |

Each service has its own schema in one Postgres instance; services never read each other's tables, only call each other's APIs.

## 7. Cloud architecture

```mermaid
flowchart TB
  U[User browser] -->|HTTPS| NG
  subgraph AWS["AWS — single region"]
    subgraph EC2["EC2 (IAM role, security group: 443 only) — Docker Compose"]
      NG[nginx: Web UI + reverse proxy + TLS]
      F[friend-service]
      M[memory-service<br/>+ daily drift job]
      I[ingest-service]
      NG --> F & M & I
      F --> M
    end
    RDS[(RDS Postgres + pgvector<br/>private, EC2 access only)]
    S3[(S3: raw data + uploads<br/>encrypted)]
    Q[[SQS: contact-events]] --> DLQ[[SQS: dead-letter queue]]
    SM[Secrets Manager]
    CW[CloudWatch Logs + alarm on DLQ]
    ECR[ECR: Docker images]
  end
  I --> S3
  I --> Q --> M
  M --> RDS
  F --> RDS
  EC2 -.secrets.-> SM
  EC2 -.logs.-> CW
  F --> LLM[LLM API]
  F --> LF[Langfuse Cloud]
  I --> G[Google APIs]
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
| **IAM role** | Gives EC2 access to S3, SQS and Secrets Manager without storing AWS keys |
| **Domain + TLS** | HTTPS certificate (Let's Encrypt), also required for the Google OAuth redirect |
| **RDS Postgres + pgvector** | One private instance, a separate schema per service, automated backups; vector search for memories and research |
| **S3** | Raw Gmail/Calendar data and Instagram uploads, encrypted; deleted with the source |
| **SQS + DLQ** | Async contact events from ingest to memory; failed messages go to the dead-letter queue |
| **Daily drift job** | Scheduled job in memory-service that recomputes drift every day, since silence grows even without new events |
| **Secrets Manager** | LLM key, Google OAuth secrets, DB password — never in the repo |
| **CloudWatch** | Container logs from all services; alarm when the DLQ is not empty |
| **ECR + GitHub Actions** | CI runs lint and tests on every PR; CD on merge to `main` builds images, pushes to ECR and redeploys EC2 |
| **External** | LLM API, Langfuse Cloud (traces), Google APIs |
| **Backlog** | Move the daily job to EventBridge + Lambda · containers to ECS · CDN for the UI |

## 8. Test plan

| Level | What we check | How |
|---|---|---|
| **Unit** | The drift rule flags the right people · the same person from Gmail and Instagram becomes one person · a new memory replaces an old one and keeps history · errors always come back in the same format | Small pytest tests on fake data ("Noa"), no internet |
| **API** | Every endpoint returns the right answer, rejects bad input, and returns 404 for missing items · a user can never see another user's data | Call each service's API in tests; Gmail, Calendar, LLM, S3 and SQS are replaced with fakes (mocks, moto for AWS) |
| **Queue** | The same message sent twice is saved only once · a broken message moves to the DLQ after 3 tries | Fake SQS (moto) |
| **Privacy** | Disconnecting a source deletes its files, contact events and memories · message content is never stored | Delete a source in a test, then check that nothing from it is left |
| **Safety** | Risk messages always trigger the distress protocol (100%) · normal messages never do | A fixed list of test messages; fake LLM in CI so results are always the same, plus a short run on the real LLM before the demo |
| **Answer quality** | Every advice answer cites at least one source, or says "I have no source for this" | ~10 fixed questions about Noa's data; answers checked in tests and reviewed in Langfuse |
| **Full flow** | Upload Instagram data → contact events → drift → nudge → chat answer with a citation | Run all services together locally (docker compose) with fake external APIs |
| **Performance** | Chat reply < 8 s · importing 3 months of data < 2 min | Timed runs on Noa's data before the demo |
| **After deploy** | Every service is up after each release | CD calls `/health` on every service on EC2; a failure marks the deploy as failed |

- **CI:** lint + unit, API, queue, privacy and safety tests on every PR; a red result blocks the merge.
- **Data:** fake data only (Noa: 3 months of emails, calendar events and Instagram messages); no real personal data in tests or the repo.

## References
- WHO (2025). Social connection — Q&A. https://www.who.int/news-room/questions-and-answers/item/social-connection
- WHO Commission on Social Connection (2025), age breakdown via University of Manchester summary. https://www.manchester.ac.uk/about/news/landmark-who-report-on-global-loneliness-crisis/
- Cigna. The business case for addressing loneliness in the workforce. https://newsroom.cigna.com/business-case-addressing-loneliness-workforce
