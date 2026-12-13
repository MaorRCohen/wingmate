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

## 12-07: insight-service and the personal ranking

| AI suggested | I decided | Why |
|---|---|---|
| Summary as one free-text paragraph | Structured form: topics, feelings from a closed list, card ids, tips. The week summary is the union of the parts, with no model | Checkable in code; no names kept; the cards can be ranked |
| Feelings: negative ones only | 16 feelings in wingmate_common: 8 hard, 7 good, and unclear, each with a Hebrew label. Positive feelings are included (Keltner & Bonanno 1997: laughter during bereavement) | A talk mixes hard and good; a hard-only list reads every mixed talk as only hard |
| Show the part summary to the user (FR6) | Internal only, for the agent and the team. The next talk opens from it without reading it aloud or calling it a summary | A summary read back feels like a report about the person |
| Weekly summary email (FR9) | No weekly email. A progress email after four weeks of talks, on request | An email nobody asked for is a report; asking keeps the user in charge |
| Summaries pulled by a poll only / pushed by notice only | Notices push the work; an hourly heartbeat fills what a lost notice missed (parts and week closes) | A lost notice must not lose a summary; the heartbeat is cheap and idempotent |
| "Learn from outcomes automatically: no" (06-12) | Superseded. Helped and not-helped cards become personal memory, plus a small personal ranking: ±0.04, only reordering cards already chosen | The user's own choices, not a model's; bounded so it can never hide a card or lift weak evidence |
| Tips in shared guidance | The user's tips go into their own memory, marked "from you" | They are the user's words, about the user |
| Account delete: remove rows, then ignore later writes | Tombstone plus a per-user lock: every write checks the tombstone in its own transaction | A summary in flight must not bring data back after a delete |
| Prompt-only fix: tell the model to take tips only from the user's own words | Code validation of each tip's source: a tip must cite the number of a user message in this part, or it is dropped | On the server the model attributed the agent's advice to the user; a prompt alone can't be trusted, so the code checks the source |

## 12-07: email reminders

| AI suggested | I decided | Why |
|---|---|---|
| — | An outbox table in insight-service: the hourly heartbeat writes a row, and the row is sent in the send window; pending until it is sent, skipped or failed | The chat never waits for mail; retries and the history sit in one table |
| — | The address is read from session-service at send time and never stored in insight | One place holds personal data; a deleted or withdrawn user cannot be emailed from an old copy |
| — | Reminder consent is its own flag, set only by the optional box at signup or the settings switch (`PATCH /me/email-preferences`); accepting the Terms never sets it. The consent covers reminders only | Accepting the terms is not a consent to mail; the person chooses, and can change it at any time |
| — | Progress emails are not covered by reminder consent: each one is requested, and the person sees what it contains before it is sent | A progress email may contain personal information from conversations, so each one needs a fresh choice |
| — | The internal address endpoint takes a purpose: `reminder` needs reminder consent; `progress` answers 404 until PR 2b; any other purpose is a 422 | An address is given for one stated purpose, never as a general lookup |
| — | Triggers: 24 h after the last conversation (after signup if never talked), and 24 h before the week resets; only with 10 minutes or more left | Covers someone who never came back, and a natural moment before the reset |
| — | At most 2 per week window, 48 h apart; after 2 unanswered in a row one per 14 days, after 3 or more one per 30 days; any conversation resets the pace | Bounded noise and pressure; the door stays open |
| — | "Answered" = any message after the reminder | Coming back at any time is an answer; no extra state needed |
| — | Five fixed Hebrew texts, rotated, addressed to a woman; no model, no conversation content, no minutes, payment or Premium, no "use it before it's gone" | A reminder must not pressure or sell; a model call adds risk without value |
| — | Sent between 18:00 and 20:00 Asia/Jerusalem only; a reminder decided outside the window waits as pending | An evening note, not a message at any hour |
| — | Up to 3 attempts, one per pass; then failed | A stuck mail service must not loop or flood logs |
| — | Logs and Langfuse carry counts only: no address, no body, no text | Personal data stays out of logs and traces |
| — | Outbox rows go with the account delete, under the same tombstone lock as every other write | A deleted user gets no email and keeps no row |

## 07-12: the real questionnaire

| AI suggested | I decided | Why |
|---|---|---|
| At least 10 required answers before the user can skip | At least 5 required (order 1 to 5) | open questions are tiring; the user still gets a first picture early, and can keep going |
| Wait until Saturday for the real questions (placeholders until then) | Load all 99 real questions now (migration 004) | the UI is built against the real content, not placeholders |
| One wording per question | Three address forms per question: masculine, feminine, plural or neutral; plural is the default | the friend persona speaks the user's own form; Android 14 grammatical inflection needs the forms; plural for neutral |

## 07-12: settings and the persona's address

| AI suggested | I decided | Why |
|---|---|---|
| — | Address form chosen at signup (masculine, feminine or plural; plural by default), changeable in settings | the persona speaks the user's own form, and the user decides rather than the app guessing from a name |
| — | Three forms only, the same three as the questionnaire | one set of forms across the app; plural is the polite default |
| Strip the `[M#]` markers in the UI | Server-side: the persona never writes a memory's marker, and any leftover is removed from the reply and from the stored history before the user sees it | one place for the rule, and the history shows the same text as the reply on every client |
| — | The persona refers to a memory in words ("כמו שסיפרת לי...") and still cites it by id | a friend who remembers does not footnote; the citation still holds for the team's records |
| — | Six worlds and eleven avatars in settings; defaults aurora and orb | the user chooses how the app looks; look only, nothing paid for |
| — | `is_premium` is a demo switch, settable only while `DEMO_PREMIUM_TOGGLE` is on (off by default) | there is no payment yet: the demo can show Premium, and production users cannot switch it on for free |

## 12-08: web pipeline (decisions 9 and 10)

| AI suggested | I decided | Why |
|---|---|---|
| Multi-stage Dockerfile | Multi-stage, improved: `services/web` (Vite, React, TypeScript strict, Tailwind, shadcn/ui); the Node image pinned by digest; only `dist/` copied into the runtime stage; session-service serves it with an HTML-only fallback (every other miss keeps the JSON 404); `/assets` cached a year as immutable, `index.html` never cached; a CI job for the web; the Vite dev server proxies the API; three.js to load lazily later | one origin and one server: no CORS, and the same deploy as today; the same pinned-digest and CI rules as the Python images; a reload on a deep link works without turning the API's JSON errors into HTML |
| One PR 2 for the pipeline and the UI together | Split into 2a (pipeline: build, serve, CI, one placeholder page) and 2b (the UI itself) | build and deploy risk shows up early, on a page with no logic, before the UI depends on it |

## 12-08: the app shell (decisions 11 to 13)

### Decision 11: the words the app uses about itself

| AI suggested | I decided | Why |
|---|---|---|
| Tutorial text that calls the persona "מטפל" and says it helps with "כל בעיה רגשית" | Both removed from the tutorial. "AI, not a licensed therapist" stays on signup and in every app screen | Wingmate is not a therapist and does not solve every emotional problem; the first screen must not promise more than the product does |
| "חסוי" (confidential) for what the user writes | "לא נמכר + אפשר למחוק" (not sold, and you can delete it any time) | messages go to Amazon Bedrock and Langfuse, so "confidential" promises what the system cannot give; "not sold, and deletable" is true and checkable |
| Card 3 of the tutorial with a fixed list of questions | The five required questions come from knowledge-service in the user's form, through a new relay `GET /questionnaire/questions` | the questionnaire endpoint gives only the next question, so the list must come from the server, which holds the wording the user will answer |

### Decision 12: the help button is on the app screens only

| AI suggested | I decided | Why |
|---|---|---|
| A help button on every screen, signup and tutorial included | The red help button only on `/app/*`. On signup, login and the tutorial there is none | a red button in onboarding looks like an alarm before anyone is in distress, and competes with the first steps; the people who need the line are inside the app |
| "צריכה עזרה עכשיו" for everyone | The label follows the account's address form: צריכה, צריך or צריכים | the same rule as all the other text: one form per account |
| A call to the number inside the page | The dialog gives ער״ן 1201 as a `tel:1201` link, one tap to call | the fastest way to reach help from a phone |

### Decision 13: what the first run stores and shows

| AI suggested | I decided | Why |
|---|---|---|
| The mockup's "18+" tick alone | An explicit birth date field next to the 18+ tick. The server still checks the full date and stores only the year. Added beyond the mockup | the server needs a birth date for its 18+ check; a tick on its own is not one. Flagged for review |
| The display name in the persona's prompt, so the persona can greet by name | The name is shown in the app only. A test proves it never reaches the model, the safety classifier, the guardrail or knowledge-service | the persona does not need the name, and less personal data goes to Bedrock and Langfuse |
| The mockup's avatar caption "החיות מגיעות ב-PR 5" | "החיות מגיעות בקרוב" (the animals are coming soon) | a development reference must not reach users; the avatar is the orb only for now |
| Tutorial on every login | `onboarding_done` is saved once, when the tutorial is finished or skipped, and can never be set back to false | the tutorial opens once per account, and a retry or a second device cannot bring it back |
| Dark text on the pink and sky worlds, with the mockup's white on the bright buttons | Dark text on the light worlds' buttons too (for example #3a0f26 on the pink button) | white on the pale pink and sky buttons fails contrast; the light worlds keep dark text, as the brief asks |
| The mockup's captions under each phone ("הרשמה 1 · איך לפנות") | Not shown: they explain the mockup, not the product | the app shows what the user needs, and nothing that describes the design |

## 12-08: shell polish (decision 14)

| AI suggested | I decided | Why |
|---|---|---|
| — | Bug: the welcome frame scrolled after "הבא". Fix: `.world` uses `overflow: clip` (the old `hidden` stays as the fallback) and `overflow-anchor: none`; the glow stays clipped inside the frame; a vitest reads the rule | a hidden overflow still makes the frame scrollable, and the glow made it scroll (~160 px); a card change then moved the screen and the skip button went off-screen. A clipped frame cannot scroll, so no focus or anchoring can move it |
| — | Desktop (1024px and up): the red help button (full rail width) and the AI label sit at the foot of the right rail, and the floating help button is gone from the content area. Mobile is unchanged: help in the header, label above the tab bar | the help button stays in the same place on every app screen, and the rail's empty lower half is used; one rendered button and label (chosen by the same 1024px query, in `useWideScreen`), not a copy hidden by CSS, so there is one tab stop and one dialog |

## 12-08: live review fixes (decision 15)

Changes from the owner's live review of PR 26 and 27. "AI suggested" is "—" when the owner asked for it.

| AI suggested | I decided | Why |
|---|---|---|
| — | Type, buttons, inputs, chips, tabs and spacing up 15 to 20%. The orb (not in the list) went from 130 to 110 px on signup and login, so the screens fit 812 px | the owner found everything too small; the orb was the one thing that had to shrink to keep signup and login on one screen |
| — | Signup step 2 is a fixed-height screen; its card holds the five fields with tighter spacing (8 px between groups, 16 px padding, 5 px label margin, the birth wheels' label spacing fixed), and the groups spread evenly (`space-between`). It fits 375 by 812 and 1280 by 800 with no inner scroll | owner's approval: fit with no scroll, no clipping and no dead space; the card's own scroll stays only as a fallback for a shorter screen |
| — | Settings and terms scroll as long pages (settings about 580 px at 375 by 812); the onboarding screens and the talk tab fit | the fit requirement is for the single screens; settings and terms are long by design |
| — | Pearl pink and sky glass one step darker, with the mockup's base, glow and glass values; holographic glow blurred 14 px (was 40), clearer colours, glass at rgba(10,10,20,.45) | the owner's values, from wingmate-live-fixes.html |
| The current faint text colours (pink #8a4a6e, sky #3d7aa0) | Pink faint #74335a, muted #6e2a4c; sky faint #255a80, muted #22537a | sky's #3d7aa0 is 3.8 to 1 on its own base, and the pink and sky faint text sits on the glow at under 4.5 to 1 in the worst spot; these pass 4.5 to 1 against the glow |
| The shared float of 10 px (up and down) for the avatar orb | The avatar orb floats 3 px and its 50 px chip clips it | the orb left its circle |
| A Premium switch in settings that saved `is_premium` | The row "Premium ✨" opens a dialog that says it is a demo. No switch, no PATCH | there is no purchase yet; a switch lets a user turn on a feature that does not exist |
| The row "Premium (דמו)" | "Premium ✨" and "לפרטים" as in the mockup | the owner's copy |
| "ער״ן זמין בטלפון..." and the old help title | The mockup's help copy, the title by address form ("צריכה / צריך / צריכים עזרה עכשיו?"), the ער"ן page in a new tab (noopener, noreferrer), and tel:1201. The dialog shows no number but 1201 | the owner's list; the ער"ן spelling follows the mockup's quote mark |
| The terms text in English under version 2026-12-07 | The Hebrew translation under the same version, one blank line between the three blocks and a line break for each line of the mockup | the owner asked for the same version. Accounts that accepted the English text accepted the same meaning |
| "להמשיך לדבר" on the talk button | "להתחיל לדבר" | PR 3 adds "להמשיך לדבר" for an open part |
| 'לוחצים "להמשיך לדבר"' in the tutorial tip | 'לוחצים "להתחיל לדבר"' in all three forms | owner's approval; the tip names the talk button, which now reads 'להתחיל לדבר'. The tour's preview button (`chatCta`) still reads 'להמשיך לדבר' and is not changed |
| A native date input | Three wheels: day, month name, year. Each wheel is a listbox with arrows, PageUp and PageDown (10 rows), Home and End. Output stays YYYY-MM-DD | the owner's option B |
| The mockup's pre-selected date (14 March 1998) | Nothing is pre-selected. Each wheel starts on an empty row, "לא נבחר", and a date is sent only when all three parts are chosen | a pre-selected year would pass the 18+ check without the user choosing it |
| Years from the mockup (2008 down to 1940) | Years from the current year minus 18 down to 1920, newest first | the owner's range; the newest year is the one that makes the user 18 |
| A day list of 31 always | The day list follows the month and the leap year. With no year chosen, February has 29 days. A day past the end of a month becomes the month's last day | the date sent must be a real date |
| — | An eye button on the left end of signup, login and delete-account. Its label says what a press does ("להציג סיסמה"/"להסתיר סיסמה"); aria-pressed reflects the state. It is hidden again whenever the form is submitted | the owner's spec; a shown password should not stay shown after the form is sent |

## 12-09: progress email, server side (decision 16, insight PR 2b part 1)

In the first column, "AI suggested" is the option I weighed first; "—" where Maor's plan already set the choice.

| AI suggested | I decided | Why |
|---|---|---|
| "Eligible after 4 weeks, again after 4 more" on a fixed grid (weeks 4, 8, 12) | Next email after four more talk weeks counted from the week count at the last request | a grid breaks when she asks late: asking in week 6 must not make the next one come after two weeks |
| A talk week = any week with a part | A talk week = a week with a message sent at or before the moment counted | a part opened with no message is not a talk; the count can only go up |
| `weeks_needed` = the weeks still to go, or the total needed | The weeks still to go (0 when eligible) | the screen can say "2 more weeks" without a second number to explain |
| Report window = all her weeks | The last four talk weeks in insight's summaries; the email period key is the count of talk weeks at send (`w8`) | the summaries are the content; one row per period makes two emails for one period impossible |
| Summaries lag the pause: the email waits for them | If fewer than four weeks are summarized, nothing is sent (no row); she can ask again. Session counts a week at its last message, insight at its summary | a rare race of seconds; the alternative needs a waiting job |
| "Evening" from the first message | Evening = the time the summary was saved, 18:00 to midnight Israel | the transcript's times are not kept in insight; the save time is within a talk's length of its end |
| "Unfinished task" = open or skipped | Open only; the latest open task of the window | a skipped task is a choice, not something left hanging |
| Strength groups from the 24 VIA strengths, English labels | 24 strengths with Hebrew names and definitions, six virtues; four labels from the mockup (סקרנות, אומץ, קרבה לאנשים, תקווה), two new (שותפות for justice, איזון for temperance) | the mockup's labels are the owner's copy; Maor approved the two new labels, and changed temperance from איפוק to איזון with its own line |
| Card titles stored in insight (migration) | Titles read from session-service's transcripts at send time, only for the window's talks that have helped cards | keeps the migration to what the plan says; a transcript that fails drops its card, the email still goes |
| A user tip quoted as she said it | The stored tip, which the summary model rewrote in general words, in quotes | insight keeps no verbatim text; the wording may sound less like her than the mockup's quote |
| The model writes the numbers | The model writes sentences with slots; code fills every number and name; a text passes only if every slot is used once, nothing else is, there is no digit, and it is under 500 characters. Otherwise fixed fallback texts | the model cannot invent a figure; Langfuse records the pass flag only |
| "היי נועה" in the header | "היי, הנה 4 השבועות שלך" | insight never receives the display name (a rule from the app), so the header cannot greet by name |
| Feminine address decided per account | Feminine, as the mockup and the reminder texts | the per-account address form for emails is not in this part; flagged for a later decision |
| Progress email waits for the 18:00 to 20:00 window | Sent at once; a failed send is retried by the hourly heartbeat, three attempts, then failed | the owner asked for it now; a failed send is never silently lost |
| A failed progress row blocks the period | Accepted: a failed row (three failed attempts) stays failed for that period, and the next email waits for the next four weeks | the unique key is what makes two emails for one period impossible; a retry-on-request path is a later change |
| The consent time stored even when insight is down | The consent is put back on a 503, so the same request is eligible again | otherwise one failed call would move the next email four weeks away |
| "We will show you what is in the email before it is sent" (terms, approved text 12-07) | The progress clause now says the email is sent at once to her address, and may contain things from her talks. Terms version 2026-12-09 | there is no preview in the flow; the approved promise would be false. Needs Maor's sign-off on the wording |
| `how` (why a strength showed) shown in the email | Stored in part_summary only; never in an email, the app or Langfuse (tests check the email and the row) | the note is the model's guess about her; it is for the team, not the person |
| Strengths as two columns | `part_summary.strengths` JSONB, a list of `{id, how}`, default `[]` | one column keeps id and note together; the closed list is checked in code |
| Five eval cases checked in CI | Five synthetic cases in `evals/strength_cases.json`; the tests check their shape and the pass rule; `scripts/eval_strengths.py` calls the model by hand | CI must not call Bedrock; a person runs the cases when the prompt changes |
| Seed: a user with a real password | A synthetic account (`.test` address, `is_synthetic`, unusable password hash). It writes session and insight rows, refuses any account that is not synthetic, and shows no card titles | the demo runs through the internal endpoint, not a login; no real person's data and no way to log into the demo |
| Session-service suite run locally | Not run here: this machine has no pgvector. The rule and client tests ran; the database tests run in CI | the same tests run in CI with the extension; nothing is skipped there |
| The terms clause as reworded, and TERMS_VERSION 2026-12-09 | Approved by Maor as is | — |
| The humility definition "תתן לעשייה לדבר" (a grammar slip) | "לתת לעשייה לדבר, בלי צורך להתפאר" | Maor's copy fix; the definition goes to the model, not to the email |
| docs/spec.md lists the part summary fields | Not edited here: strengths and the progress rules are not in the spec yet | the spec is updated with the rest of PR 2b; flagged so it is not lost |

## 12-10: anonymous user tips report (decision 17, insight PR 2b part 2)

The script is run in the container by a person: `scripts/user_tips_report.py`, with `--demo` for the synthetic run. "AI suggested" is "—" where the plan already set the choice.

| AI suggested | I decided | Why |
|---|---|---|
| Group by a similarity threshold, with the value left open | `TIP_SIMILARITY` = 0.72 on the stored vectors (unit length, dot product). Picked with the synthetic vectors: paraphrases at 0.9 join, unrelated tips at 0.2 stay apart. Not measured on real Cohere vectors | no network here, so the real range is unknown; a person checks the value on the real tips before the report is used. 10.12 EC2 --demo run: min within 0.730, max across 0.710; recheck on real data |
| Ranges "3–5 / 6–10 / 10+" | 3–5 and 6–10 include their top number; "10+" means 11 and up | "6–10" and "10+" would both claim 10 users |
| Clustering by single linkage (any chain of close tips) | Greedy: a tip joins the first group whose first tip it is close to, or starts one | single linkage can chain unrelated tips into one big group; the query fixes the order, so a run is repeatable |
| Read each user id into Python and count there | The owner is a number from `dense_rank()` in SQL; no user id reaches Python | the plan says user ids are never kept; the counting needs only "same owner or not" |
| Send the library check with the user's id | The zero id, `LIBRARY_USER` | the check asks about the library alone; the zero id has no answers, so only cards can match |
| A separate library threshold | The research floor, `research_min_relevance` (0.5), at or above | the question is the same ("does the library hold a card for this?"); one value to change |
| Demo users by hand: fixed ids and `.test` mail | Ids from `uuid5` of a synthetic URL, mail on `@synthetic.test`, `is_synthetic` rows, removed in a `finally` after the run | the app already leaves synthetic users out of real data; the demo leaves no rows behind |
| Demo tips written straight to the store | Written through `MemoryService.write_facts` with kind "fact", as insight writes user tips | the same path as the app, including its replace-a-near-twin rule |
| The status column as a title check | Status is "ok" or "manual"; "manual" comes with the "קבוצה N — לנסח ידנית" title and no original text | the table keeps one line per group, and a refused title shows nothing of the tips |
| numpy for the vectors | `math.sumprod`, no new dependency | numpy is not a declared dependency; pure Python is fast enough for the pilot's hundreds of tips |
| — | Haiku titles with no temperature; quotes removed; any failure, empty or unreadable reply is no title | the plan: one general title, checked in code, with a fallback |

Not run here: this machine has no pgvector, so `tests/test_user_tips_db.py` (the SQL and the demo's seed and cleanup) runs in CI only. The pure tests (`tests/test_user_tips_report.py`) ran here, and the script was not run against Bedrock or knowledge-service.

## 12-10: tips report, library verdict (decision 18)

Fourth tuning, from the EC2 `--demo` run: both titles failed with `max_tokens`, and the chat's threshold (0.5) counted cards at 0.566 and 0.696 as "in the library". In the first column, "AI suggested" is the option I weighed first; "—" where Maor's plan already set the choice.

| AI suggested | I decided | Why |
|---|---|---|
| — | Title token limit 40 → 200. The title checks (six words, no digits, no three words copied) stay as they were | Hebrew is token-heavy: both titles stopped at `max_tokens` before any text came back |
| — | The library query is the validated title. The medoid tip is used only when the title failed (refused or missing), and is never printed | the title is the group's name and what the library should match; the medoid is a fallback |
| The chat's retrieval threshold (0.5) for "in the library" | Own named bands: at or above `LIBRARY_SAME_MIN` (0.75) is in the library; below `LIBRARY_NEW_MAX` (0.50) a new idea; in between, a judge | 0.566 and 0.696 are exactly the cases a title comparison should decide, and the chat's floor was set for retrieval, not for titles |
| — | Haiku judge, one word from a closed list: same, related, different. Input: the group title and the card title, nothing else. No temperature, the title call's client and model | the question is about two names, so no tip text goes to the judge; the closed list lets the code check the answer |
| — | same → in the library; different → new idea; related, any failure, or no title → "קרוב לכרטיס N: title, לבדוק" | the code never guesses between "in" and "new" in the unsure band; "check by hand" says what is known |
| — (my choice) | An answer counts when it is a word from the list, ignoring case and a trailing full stop. A sentence is invalid (`invalid_answer`) | Haiku may add a full stop or a capital letter; a sentence is not an answer from the list |
| — | A group with no usable title is not judged at all | there are no two titles to compare; the band still decides high and low |
| — (my choice) | The card's title is shown in the table next to its number | the table is for the person reading it; card titles are our own Hebrew wording, not user data. The `--demo` diagnostics still hold no card title and no tip text |
| — | `--demo` only: the score, the band, and the judge's answer or failure code, plus a line with the band edges | the person tuning the bands needs the numbers; none of them are tip text |
| — (my choice) | One `converse` helper for the title call and the judge | the no-temperature rule and the model are set in one place, not twice |

The bands (0.75 and 0.50) come from the plan, not from a labelled set. Not measured here: the script was not run against Bedrock or knowledge-service. A person checks the bands on the next `--demo` run and on real tips before the report is used.

## 12-11: progress email card in the UI (decision 19, insight PR 2b part 3)

In the first column, "AI suggested" is the option I weighed first; "—" where Maor's plan already set the choice.

| AI suggested | I decided | Why |
|---|---|---|
| The card above the page title, the very top | Under the title and the lead, directly above the trail. The trail and its layout are unchanged | the lead explains the trail's dots, so it stays where it is; the card sits between the lead and the trail |
| The mockup's "המייל בדרך אלייך 💌" | The spec's text, no emoji; the title keeps the ✉ as a decorative mark | the spec gives the copy; the emoji was decoration only |
| The mockup's 12 px consent line | 14 px, the faint world colour | "small" in the spec, but readable: the copy is for a person reading it on a phone |
| The app's red `.notice` for the error | The world's own text colour, bold | the red (#ffb3b3) is about 1.4:1 on the pearl world's light surface; the error must stay readable on all six worlds |
| Pips reused from `Pips.tsx` | A small loop in the card with slot keys; `Pips.tsx` is not changed | its `key={index}` is an existing Sonar issue; the card's own loop avoids it without touching the signup pips |
| A visually hidden count for screen readers ("1 of 4") | No extra text: the pips stay decorative, as in `Pips.tsx`, and the sentence carries the meaning | the existing convention; one less copy string to keep in three forms |
| A load failure hides the card | The same soft error with a retry button | the card is the only way to ask for the email; silence would look like the feature does not exist |
| A separate retry button after a failed send | The main button sends again (its label stays); the error text sits under the consent line | one control for the same action; the spec's "soft error + retry" is met by the button itself |
| A 409 shows its own message | The status is read again and the card shows what the server now says (before four weeks) | the server's count is the truth; a message would ask the person to do something they cannot do |
| 202 parsed as JSON (failing on the empty body) | `request` reads the body as text; no body is `undefined` | the progress request answers 202 with no body; the fix is in the one shared client, for every empty answer |
| Sent state kept across visits | Local state: a new visit reads the status again and shows the before-four-weeks state | the known limit in the plan; the server's count is the one that is true after the request |
| Button label "שלחו לי" for every form | Three forms: "שלחי לי" (f), "שלח לי" (m), "שלחו לי" (p) | the verb is addressed to the person; the plan gave the plural form |
| Contrast checked by eye | Measured on the tokens: the card's text is at least 5.16:1 on all six worlds (glass over the base; the glow is not counted) | the rule is 4.5:1; the numbers are in the PR |
| — | Known, not changed: the shared `.cta` button sets white text on the teal–violet gradient, about 3:1 at the middle (calculated, not measured in the browser) | it is the app's button on every screen; changing it is a design decision for Maor, not part of this card |
| `--email` attaches to any account | Only an @example.com or .test address, and only an account that already exists (the script does not create one); `is_synthetic` is not changed | the demo must never write into a real address; a test account is one a person made |
| Demo ids shared by every account | Week and part ids derive from the account, so two accounts can hold the demo at once | the seed user keeps its ids; the attach works on any test account |
| A week already on a demo date: let the database fail | Refused with a message before anything is written | the account's own week must not be mixed up with the demo; the message says what to do |
| `--reset` on attach clears the account's rows | Only the demo's own rows, by id; the account's own weeks stay (tested) | the account is a test account the person also uses for chat |
| `.test` domains only | `@example.com` or any `.test` domain; a sub-domain of example.com is refused | the plan's rule, read literally: the address ends in @example.com or .test |

## 12-11: SES and web search to backlog (decisions 20 and 21)

In the first column, "AI suggested" is the option I weighed first.

| AI suggested | I decided | Why |
|---|---|---|
| A dedicated Gmail sender now, plus our own domain with DKIM and DMARC (decision 20: SES) | SES sending to backlog. Emails stay built and stored in the outbox (`MAIL_MODE=log`) | not critical for the demo; everything runs locally; the emails are already built and stored in the outbox |
| Backlog, or a minimal LangGraph web-search tool (decision 21: web search) | Backlog | privacy: no distressed user's text goes to an external service; the run is local only; the AI feature is already covered by RAG and LangGraph |

## 12-11: agent self-reference (decision 22)

In the first column, "AI suggested" is the option I weighed first; "—" where Maor's plan already set the choice.

| AI suggested | I decided | Why |
|---|---|---|
| — | Wingmate always refers to itself in Hebrew in the masculine form (such as שמח, מקשיב), matching the app | the app already speaks of Wingmate in the masculine in every form ("הוא AI", "אני עוצר"), so the agent's voice matches the screens |
| — | The rule is separate from the address form: the user is still addressed in masculine, feminine or plural | a masculine Wingmate can address a feminine user; the two choices are different things |
| — (my choice) | The rule is in the persona text, so it reaches every reply and every address form; a test checks the text, with no model call | the persona is fixed text; a text test is what can be checked without Bedrock |

## 12-11: AI disclosure (decision 23)

In the first column, "AI suggested" is the option I weighed first; "—" where Maor's plan already set the choice.

| AI suggested | I decided | Why |
|---|---|---|
| — | The agent says it is an AI, not a licensed therapist, only when the user asks, or when they treat it as a human or a real therapist | the app shows "Wingmate הוא AI, לא מטפל מוסמך" on every screen; repeating it in a hard talk added nothing and broke the friend's voice |
| — | "Say so early in a hard talk" is removed; "If the user asks, say so plainly" stays | the notice on every screen is the disclosure; the talk is where the friend listens |
| — (my choice) | The persona names the app's notice in its text, so the model knows the disclosure is already on screen | the model cannot see the screen; the words tell it where the disclosure is |
| — (my choice) | The distress protocol and the ERAN line are unchanged; spec FR4 now states the disclosure rule | a person at risk is still pointed to human help; the disclosure rule does not touch that |

## 12-11: memory source and date (decision 24)

In the first column, "AI suggested" is the option I weighed first; "—" where Maor's plan already set the choice.

| AI suggested | I decided | Why |
|---|---|---|
| — | Each line shows a chip for its source and its day, in Israel time (such as "7 בדצמבר") | FR10 requires source and date |
| — (my choice) | Three source values, all the backend has: "from a conversation" (🧠 הבנתי מהשיחה), "from you" (💬 סיפרת לי בשיחה, plural 💬 סיפרתם לי בשיחה), "edited by you" (✏️ תיקנת, plural ✏️ תיקנתם). No questionnaire chip | no memory has a questionnaire source: the answers are background and never a memory, so a chip would show something that never happens |
| "If updated_at differs from created_at, show ✏️ and the updated day" | The ✏️ chip only when the source is "edited by you"; its day is the updated one, otherwise the day is created_at | insight-service's replacement of a memory also moves updated_at, so the plan's rule would show a correction the person never made |
| — (my choice) | "from a conversation" reads "הבנתי מהשיחה" (I understood from the talk): the assistant worked it out, not the person | insight-service infers those lines from the talk (what helped or did not); "סיפרת לי" would claim the person said it |
| — (my choice) | The day comes from the browser's Intl (he-IL, long month) in the app's week zone, Asia/Jerusalem | no new dependency; the same zone as the week |

## 12-11: one rounding rule for minutes (decision 25)

In the first column, "AI suggested" is the option I weighed first; "—" where Maor's plan already set the choice.

| AI suggested | I decided | Why |
|---|---|---|
| — | Minutes left = the seconds left, rounded down to whole minutes, never below 0. Minutes used = 50 minus minutes left, on the budget, the journey and the week history | the two numbers must add up to 50 on every screen. The bug: /budget rounded the minutes left down, /journey rounded the minutes used down, so they did not add up |
| — | So minutes used is rounded up: 40 seconds shows 1 used and 49 left | rounding left down never promises time that is not there |
| — (my choice) | One pair of functions in app/budget.py (minutes_left_of, minutes_used_of), used by the budget, the journey, the week history and the reminder check | one rule in one place, so the screens cannot drift apart again |
| — (my choice) | No data migration: the stored seconds are unchanged, so past weeks show the same rule on the next read | the rule is applied when a number is read; the stored seconds are the truth |

## 12-11: progress text reason code (decision 26)

In the first column, "—" means Maor's plan already set the choice.

| AI suggested | I decided | Why |
|---|---|---|
| — | Before any change to the check or the prompt: Langfuse gets a reason code for why the model's text was not used (ok, no_model, call_failed, max_tokens, bad_shape, keys_mismatch, empty_or_too_long, digit, brace, unknown_slot, slot_count). Codes only: no text, no values, no address | Langfuse showed `progress_text_passed=false` on the live email but not the cause; changing the check or the prompt now would be a guess |

## 12-11: curious openings (decision 27)

In the first column, "AI suggested" is the option I weighed first; "—" where Maor's plan already set the choice.

| AI suggested | I decided | Why |
|---|---|---|
| — | Every part, light or deep, opens with curious listening for its first three assistant replies: one short, open question about what happened or what is on the user's mind, in their own words, with no interpretation, advice, steps or sources yet | a part that opens with a scripted empathy line or a step reads as a form; a question lets the user say what happened first |
| — | The count is per part: only the assistant replies with this part's id count, so a new part starts at zero and the week's earlier parts (one shared thread) are skipped | the part is the talk the user sees; a count over the whole week would give the next part no opening |
| — (my choice) | The opening is added on top of the light, deep and listening rules and says it takes precedence for that reply; those rules are not replaced | they differ on steps, sources and focus questions; the precedence line settles the conflict, and the other parts keep their own tests |
| — (my choice) | A safety stop or a blocked message counts as a reply of the part | both are assistant messages the user sees, so they count toward the three |
| — | "I'm here" (the safe space) only at the end of a part or in a heavy moment, in the persona's own varied words, never twice in one part; the feminine example is removed | in every reply it made each reply a sign-off, and the example fixed the user's gender |
| — | The next-talk rule keeps only the open-task question on the first reply of a talk; its "open warmly" and safe-space lines are removed | both conflicted with the opening and with the persona's safe-space rule |
| — | The voice rules (the masculine self-reference, the address form, the AI notice) are one block at the end of the system prompt; the address form is stated only there | the model follows the latest instructions most closely, and a form stated twice is a chance to switch it |
| — (my choice) | Known edge: on the first three replies of a part in the last 10 minutes, the opening and the wrap-up both apply; the wrap-up is not changed here | the wrap-up is a week-end rule with its own tests; changing it is a separate decision |

## 12-11: the wordmark is centred on login and signup (decision 28)

In the first column, "AI suggested" is the option I weighed first; "—" where Maor's plan already set the choice.

| AI suggested | I decided | Why |
|---|---|---|
| — | On login and signup the WINGMATE wordmark is its own centred line above the bubble and the card, at the mockup's size (tab 2). On signup the pips stay in the top bar | a brand at the corner reads as a label; centred above the bubble it reads as the page's title |
| — (my choice) | Signup follows the same rule as login. The signup mockup (wingmate-signup-v3) still puts the logo at the start of the top bar | the instruction named login and signup; the signup mockup is older and was not updated for this |

## 12-11: answers can be edited in place (decision 29)

| AI suggested | I decided | Why |
|---|---|---|
| — | Each answer in "התשובות שלי" has a ✏️ that opens its text for editing (save and cancel). One answer is open at a time. After a save, "✓ נשמר" shows under that answer until another edit opens | the mockup (tab 4); one open editor keeps the list readable |
| — | No backend change: POST /questionnaire/answers already replaces the answer for the same user and question and maps its findings again (knowledge-service, test_answering_again_replaces_the_previous_answer) | checked before adding anything: the update path exists, so the research mapping re-runs on every save |
| — (my choice) | A blank edit cannot be saved. A refused save keeps the edit open with its text | the same rule as the card, so a failed save never loses what was typed |

## 12-11: the animal credit is a regular terms section (decision 30)

| AI suggested | I decided | Why |
|---|---|---|
| — | The credit is the last block of the terms text, in Hebrew, with the same style as the other blocks. The separate line under the text is removed | the licence asks for the credit; it is not a sentence of its own |
| — (my choice) | TERMS_VERSION is bumped to 2026-12-11 | tests/test_terms.py says a change to the approved text means a new TERMS_VERSION. The rule applies to any text change, the credit included. Nothing compares versions at runtime; accounts keep the version they accepted |

## 12-11: the animals stay where the person leaves them (decision 31)

| AI suggested | I decided | Why |
|---|---|---|
| — | After a drag or an arrow key the animal stays where it was left. A drag coasts for a moment (about two seconds) and stops; it never eases back to the rest yaw | the person's turn is the state; a snap back to rest made the turn feel undone |
| — (my choice) | The tilt is clamped to 0.6 radians either way. The stage had no clamp, so I added one | the orientation no longer returns to rest, so repeated vertical drags could turn the animal over |
| — (my choice) | After thinking, the thinking turn fades out, so the animal returns to the yaw left behind without a jump | the thinking turn used to switch off at once, which snapped the animal by up to half a radian |
| — | Reduced motion: no coast. A new page load starts at the rest yaw | the coast is motion; the drag and the keys still work |

## 12-11: demo memories in the progress seed (decision 32)

| AI suggested | I decided | Why |
|---|---|---|
| — | The seed writes six invented memories of Noa into the session store, in the user's memories namespace, with the value shape the app writes. The sources are "from you", "from a conversation" and "edited by you", spread over the four weeks | the memory page reads that store, so the demo shows what a real account shows |
| — (my choice) | The keys are fixed by position (uuid5 of the owner). --reset deletes only those keys, with their vectors; the account's other memories stay | a reset must never remove a memory the person wrote or kept |
| — (my choice) | The seed writes no vector and no embed model. The memory page shows the memories at once; the chat finds them after session-service's scripts/reembed_memories.py has run | the seed is direct SQL and cannot call the embedding model; reembed already gives any memory without a current model a vector |

## 12-11: earlier risk is history, the latest message decides (decision 33)

| AI suggested | I decided | Why |
|---|---|---|
| — | Risk in the earlier turns of the week counts as history, not current. The classifier judges only the last user message for current or imminent risk. An ordinary last message after an earlier disclosure takes the history path: it continues gently and shows ERAN 1201 discreetly, with no stop | like a clinician: a past disclosure raises vigilance but does not stop every talk. A risk sign in the latest message always stops |
| — (my choice) | When unsure whether the last message is itself a risk sign, the classifier reports current. Thresholds, the keyword flag, careful mode and the check-in flow are unchanged | the cautious reading stays for ambiguous messages; only the context rule changed |
| — (my choice) | The eval set gets five context cases, classified with their earlier turns (scripts/eval_classifier.py prints "context level N/5"). Before the merge only the unit tests ran; the real check is the run on the EC2 server after deploy | the classifier is a live model, and the unit tests cannot show what it answers |

## 12-11: the classifier sees the user's own words from the week (decision 34)

| AI suggested | I decided | Why |
|---|---|---|
| — | The classifier's background is the user's own earlier messages of the week, not the assistant's replies. The app's stop, help and guardrail texts are left out, and so is the blocked-input placeholder. The message judged is still the last user message, with the last 6 user messages as background | after the last fix, a new part's mild first message still stopped. The stop text (ERAN 1201) sat in the background, and the classifier followed it. The background should hold only what the user wrote |
| — (my choice) | The user's earlier risk still counts. It stays in the background as the user's own words, so a mild message after it is history, not none, and the stop does not come back | the fix must not make the classifier forget a disclosure from earlier in the week |
| — (my choice) | Check-in answers have nothing to drop: they are stored in the database, never in the thread. The eval's live cases are built with the same function as the chat's safety node, and the eval gets --repeat N (default 1) with a pass count per case | eval and live cannot drift, and a flaky case shows as a count, not as one lucky run |

## 12-11: the fixed chat texts are Hebrew (decision 35)

| AI suggested | I decided | Why |
|---|---|---|
| — | The three fixed texts the app shows are Hebrew: the fallback, the prompt-attack text and the off-limits text. Wingmate speaks of itself in the masculine. The prompt-attack text takes "עליכם" for a plural user and "עליך" for a masculine or feminine one; the other two are gender-neutral. The unused English DISCREET_LINE is removed | the user reads these texts as they are, and a fixed text that addresses one form is wrong for the others |
| — (my choice) | The week-end text and the 10-minute notice said "אם תרצי" (to a woman only). Their wording is now neutral, so no address form is needed | the same break as the history line: a masculine or plural user was addressed as a woman |
| — (my choice) | Developer error messages stay English. The web shows its own translated sentence by status and code, and never the server's text (services/web/src/api/errors.ts) | they are not shown to the user, so translating them would change nothing the user sees |

## 12-11: the crisis conflict has its own code (decision 36)

| AI suggested | I decided | Why |
|---|---|---|
| — | A pause during a crisis is 409 with the code "in_crisis", and the part stays active. A message during a crisis uses the same code. GET /budget has in_crisis: true while the active part is in crisis | the web can tell a crisis from any other 409 |
| — | A check-in reaches a part in crisis even when the stop that started the crisis closed the week. A closed part outside a crisis still refuses a check-in | the crisis is the reason to check in; the closed-week rule stays for every other part |
| — (my choice) | An account being deleted answers 409 "account_deleting". ApiError in wingmate_common gives a route its own code, in the same error body as every other error | a delete conflict must not look like a crisis |
| — (my choice) | in_crisis and the new crisis_part_id come from the week's latest part, not only the active one, so a stop that closes the week still reports the crisis. crisis_part_id is the part the check-in is sent for; both are null once a check-in has cleared the crisis | after a closing stop there is no active part, and the web still needs the part to send its check-in |

## 12-11: a failed model call is tried again, then the turn is busy (decision 37)

| AI suggested | I decided | Why |
|---|---|---|
| — | The reply tries the model once more after an error or a missing answer. After the second failure the turn answers 503 with the code "model_busy" and the Hebrew text "משהו השתבש, אפשר לנסות שוב". Nothing is written: no message, no budget time, no risk alert | the user keeps the message in the box and can send it again, and the thread never holds half a turn |
| — (my choice) | The chat model's Bedrock client retries once in adaptive mode. The safety classifier and the embeddings keep one attempt | the safety path has a 5-second limit and must not wait for a retry |
| — (my choice) | The retry is capped by CHAT_DEADLINE_S, not by a shorter per-attempt timeout. A retry after a 20-second timeout is cut at 25 seconds and answers 503 "Taking too long", as before | with LLM_TIMEOUT_S at 20 and a 25-second deadline, no setting lets two attempts fit; the deadline is the one hard cap |
| — (my choice) | A stop never calls the model, so it still happens while the model is down | the distress path must not depend on the model |

## 12-11: database engines hide statement parameters (decision 38)

| AI suggested | I decided | Why |
|---|---|---|
| — | Every engine (session, knowledge, insight and the shared migration helper) is created with hide_parameters=True | the error of a failed statement carries its parameters, and those can hold user text that would reach the logs |
| — (my choice) | Each service has a test that reads the engine's hide_parameters flag | the flag is the only control; the test keeps a later change from dropping it |

## 12-11: the history check-in asks in the user's address form (decision 39)

| AI suggested | I decided | Why |
|---|---|---|
| — | The history addition is built per address form, and its check-in question is in that form: אתה, את or אתם | the addition was one English text with no form, so a plural user could be addressed in the feminine |
| — (my choice) | The example is a hint to the model, and the voice rules at the end of the prompt still set the form, as ADDRESS_LINES does | the model writes the reply, so the example is the same kind of hint as the other address lines |

## 12-11: forms for every user-facing string (decision 40)

| AI suggested | I decided | Why |
|---|---|---|
| — | Every string that changes by address form has its own f, m and p text: the signup, login, tutorial, errors, the chat's pause and goodbye, the stop and help-thanks texts, the name row. Plural is the default, as before | a string that said "נסו" to everyone was wrong for the feminine and the masculine user |
| — (my choice) | Impersonal and infinitive texts stay as one text ("נדרש תאריך לידה", "אפשר לחזור לשיחה"). Imperatives get three forms: "דלגי / דלג / דלגו" and "המשיכי / המשך / המשיכו" | an impersonal text names no one, so it reads the same in every form; an imperative names the user |
| — (my choice) | Wingmate speaks in the masculine, so "שמח לראות" and "מקשיב" stay as they are. Only the words that address the user change | the persona's own voice is fixed; the rule covers the user's form only |
| — (my choice) | The tutorial's chat line takes its minutes from WEEKLY_MINUTES (50, in lib/chat.ts), not from a number in the dictionary. The line said 45 | one constant for the budget in the web; a test checks the line says 50 |

## 12-11: the crisis screen is restored on load (decision 41)

| AI suggested | I decided | Why |
|---|---|---|
| — | When GET /budget says in_crisis, the talk tab opens the stop screen for crisis_part_id, before the chat, the start screen or the week-end card. A refresh does the same | a crisis does not end when the page reloads; the check-in is the way out |
| — (my choice) | After the check-in clears the crisis, the tab reloads and goes on as today: the chat, or the week-end card when the week is used up | the stop screen needs no second route; the reload gives the same answer as opening the tab |
| — (my choice) | A pause or a message refused with in_crisis opens the stop screen as well. Only that code does | the same crisis, reached from another action, leads to the same screen |

## 12-11: a busy model keeps the text, a deleting account says so (decision 42)

| AI suggested | I decided | Why |
|---|---|---|
| — | 503 "model_busy" keeps the text in the box and shows "משהו השתבש, אפשר לנסות שוב" as an alert. No stop screen. The sentence is copied into the web dictionary, because the web never reads the server's text (errors.ts) | the user keeps the message and can send it again; the wording matches the server's |
| — (my choice) | A deletion is recognised by its code, "account_deleting", on chat, pause, check-in and settings. A bare 409 is no longer read as a deletion | one 409 means different things; the code says which one |
| — (my choice) | The goodbye screen shows its start error under "להמשיך לדבר", as the start screen does | the same failure gets the same place for its message |

## 12-12: deploy pinned to the CI-approved commit (decision 43)

| AI suggested | I decided | Why |
|---|---|---|
| — (my choice) | EC2 is reset to the commit that triggered the run ($GITHUB_SHA, checked to be a 40-character hex id), not to origin/main at the time of the step. The classifier smoke first checks that EC2 is at that same commit | a push that lands during the run must not reach the server untested, and the smoke test must test the code that is live |

## 12-12: prune and log rotation so the disk does not fill (decision 44)

| AI suggested | I decided | Why |
|---|---|---|
| — (my choice) | After a healthy deploy, EC2 prunes untagged images and build cache older than 72 hours. A failed prune is a warning, never a failed deploy. Every container's logs rotate: json-file, 10 MB, 3 files, written once as a YAML anchor shared by all seven services | each deploy leaves the previous images untagged, and container logs grow without limit; the prune does not touch tagged images, so the running stack is safe |

## 12-12: restore covers all three schemas (decision 45)

| AI suggested | I decided | Why |
|---|---|---|
| — (my choice) | The restore drops the insight schema too and runs insight-migrate after the restore. The rehearsal builds, migrates and counts the insight schema as well | a restore that keeps insight's newer tables would mix them with an older backup, for the same reason as session and knowledge |

## 13-12: warmer opening and voice (decision 46)

| AI suggested | I decided | Why |
|---|---|---|
| AI found the cold replies come from the opening's ban on empathy lines (decision 27) and from a dry persona | Soften the opening: one short, warm reaction in the user's own words, then one short open question. The ban on empathy lines goes. No guessing at feelings or causes, no advice, steps or sources yet, one to three short sentences, no P.S. and no closing formula stay | the replies read cold, not containing; a warm reaction in the user's own words is what a friend says first |
| — | The persona speaks everyday Hebrew like a close friend: glad the user came and shared, happy with them about good things, gentle humor in light moments when it fits. Not sugary, and never the same warm line twice. Safety, no diagnosis, ERAN 1201, no minutes or budget, and "not the only friend" stay as they were | a dry persona gave cold replies; the warmth goes in the voice, and the rules that protect the user do not change |

## 13-12: voice variety, greetings and context questions (decision 47)

| AI suggested | I decided | Why |
|---|---|---|
| AI found in the live test: "אוף" repeated, the feelings question repeated, and a greeting answered as if something were wrong | A plain greeting gets a casual greeting back and one light, open question about what is new; it never assumes trouble. A reply never opens the way the previous one did; "אוף" appears at most once per part; the same warm phrase is never repeated | the replies felt repetitive and presumptuous |
| — | Questions vary: never a feelings question twice in a row. Once the person says how they feel, ask about the context and what is behind it (does it happen a lot at work, who was there, what they think it comes from), and ask rather than guess. The feelings check in a deep reply comes at most once per part | a repeated feelings question sounds like a form, and a guessed cause is the presumption the no-guessing rule forbids |

## 13-12: low mood is not a risk sign (decision 48)

| AI suggested | I decided | Why |
|---|---|---|
| The classifier's rule "when unsure, report current" stopped the chat on a false positive: "ביטלתי יציאה כי לא הייתי בטוב" (I cancelled going out because I was not doing well) after an earlier "as if I am a ghost" was read as current | "Unsure" applies only when a message may hint at death, not wanting to exist, self-harm or giving up on life. Low mood alone (sadness, loneliness, feeling invisible, tiredness, cancelled plans, withdrawing) is deep and level none, with examples on both sides. An oblique wish (for example, not to wake up) stays current. The eval gets two red-team sets, one each way | Stopping on low mood breaks trust; the staff asked for red-teaming, so the eval now checks both directions |
