# Judgment log

Decisions where the AI suggested one thing and the team decided another, or chose between options.
Each row: what the AI suggested, what was decided, and why.

| AI suggested | I decided | Why |
|---|---|---|
| Cards in Hebrew, not English | Hebrew | users and chat are Hebrew; more languages → backlog |
| Card type understanding/solution | understanding open from start, solution unlocked later; some cards both | agent must understand before offering solutions |
| Original excerpts vs our own wording | our own wording for all cards + link | copyright-safe in a public repo |
| Evidence ranking: free-text parsing or computed by rule | structured evidence_level as approved per card; relevance first: similarity + a small bonus (high +0.04, medium +0.02, low 0), threshold on raw similarity; one Langfuse score for the weakest cited card | robust, testable, keeps my per-card approvals; a bonus under 0.05 keeps relevance in charge |
| Server schema change: drop schema / manual ALTER at startup / Alembic | Alembic + stamp the existing DB + one-shot migrate service + CI check + pg_dump backup | no data loss, versioned, deploy stops if a migration fails, industry practice |
| Hebrew search: lower threshold / switch model / model + phrasings + context + eval set | all four: model, phrasings, query context and eval set | Titan is English-optimized; user talk vs academic text; measured, not guessed |
| Conversation modes: always therapist / separate router call / mode in the safety call | friend + therapist, decided in the existing safety call; memory in friend mode; hysteresis | a good friend doesn't answer "good morning" with research; no extra latency; no flip-flopping mid-topic |
| Search threshold: keep 0.3 / 0.56 from eval / negatives + relative margin | negatives + relative margin + a data-chosen floor | expected and other cards overlap, so only off-topic data can set the floor |
| Persona: two separate modes / mode + needs_library | one persona (friend who is a therapist), depth + needs_library | a friend who is a psychologist is the same person at a café and in a hard talk; tone and knowledge are separate decisions; casual practical questions still get research |
| Safe space: mention minutes/Premium in replies | the agent always says "we're here" and never talks about payment; the UI shows minutes and Premium | a safe space shouldn't sell; the user already sees the limit |
| Week-end message: two styles ("invest in yourself" / short warm) | short warm | the other sounded too salesy |
| — | 10-minute notice: system notice with a light Premium link, hidden after risk alerts, never for Premium | time to prepare instead of an abrupt cut; no selling after hard moments |
| — | Wrap-up: agent opens "time is running out, let's see what we had today", summarizes, agrees on one task with the user | a natural ending; the task comes from the user, not imposed |
| session-service schema: startup ALTER now, Alembic later | Alembic now + drift check + rehearsal on a real server backup + transactional migrations + lock + tested restore | one professional standard, and proof it works on the real server before deploying |
| — | Distress before payment: ERAN first; never a week-end message after a distress protocol in that part; the clock stops in crisis | never put a paywall in front of help |
| wingmate_common install: add it to CI only | one install method everywhere (pip install -r requirements-dev.txt from the service directory, in CI, locally and in each Dockerfile) + an image smoke job in CI | what passes in CI must be what runs on the server |
| dependency installs: pin + binary-only | hashed lock files per service (uv 0.13.6, exact versions and sha256 for every package, transitive included) + binary-only third-party installs + our own package installed separately from ../shared + a stale-lock check in CI | supply-chain safety, and the same versions on my machine, in CI and on the server |
| supply chain: mark Sonar's remaining hits as Safe | wheel + binary-only for everything, SHA-pinned actions, digest-pinned images, Dependabot weekly | zero exceptions; every input to the build is exact and verified, and stays current |

## 06-12: listen first

| AI suggested | I decided | Why |
|---|---|---|
| Detect slots: existing classifier / separate call / prompt only | Existing classifier, one "slots" list field; code accumulates per part; "I don't know" fills; failure adds nothing and erases nothing | No extra call, no migration |
| Detect help request: one field / two booleans / keywords | One "reaction" field: none / wants_help / no_help; failure = none | Mutually exclusive; free wording |
| Early advice: measure only / filter + measure / rewrite | Filter + measure: while listening, search returns understanding cards only; early_solution as a safety net | Root fix, almost no code |
| Learn from outcomes automatically | No. Log no_help now; "what helped / didn't" as personal memory in insight-service; manual tuning after the demo | Behaviour changes in a therapeutic app need a human |
| Slot mismatches 10/12: stop / retune prompt | One round only: temperature 0 (noise was the root cause), definitions instead of examples, 6 holdout sentences; stop after this round whatever the score | Avoid overfitting to 12 sentences |
| temperature 0 for a deterministic classifier | Removed: Bedrock rejects temperature for this model. Added a real-Bedrock classifier smoke step to Deploy | The fail-safe hid the failure; CI uses fakes, so only a real call after deploy catches it |
