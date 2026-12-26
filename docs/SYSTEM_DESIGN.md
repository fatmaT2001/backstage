# Backstage: system design

Backstage is a place to rehearse hard conversations out loud before they happen: a job
interview, asking for a raise, giving feedback to a teammate. You describe the conversation to the
General Assistant, by typing or talking. It builds a practice partner who plays the other person.
You call that partner, and when the call ends you get a coaching report on each thing you set out
to practice.

**Live app:** https://backstage-fatma.vercel.app/

## Contents

1. [Overview](#1-overview)
2. [Functional requirements](#2-functional-requirements)
3. [Non-functional requirements](#3-non-functional-requirements)
4. [Architecture](#4-architecture)
5. [Main flows](#5-main-flows)
6. [Agents](#6-agents)
7. [Entities](#7-entities)
8. [API](#8-api)
9. [Code layout](#9-code-layout)
10. [Security and privacy](#10-security-and-privacy)
11. [Testing](#11-testing)
12. [Deployment and configuration](#12-deployment-and-configuration)

## 1. Overview

Backstage has three agents:

| Agent | Where it runs | What it does |
|---|---|---|
| General Assistant | The API for typed chat, the voice worker for calls | Learns the situation, creates and edits practice partners, reads past reports, remembers lasting facts about the user |
| Role-playing Agent | The voice worker | Plays the partner on a call, speech to speech, in character |
| Evaluation Agent | The voice worker, when a call closes | Writes the session's coaching report from the transcript |

The words used in this document:

| Word | Meaning |
|---|---|
| Partner (training agent) | The person the user practices with: name, role, persona, scenario, difficulty, language, look and up to five training objectives |
| Training objective | One thing the user wants to practice, such as "Back your salary request with numbers" |
| Session | One call with a partner, at most 10 minutes |
| Report | The Evaluation Agent's feedback on one session |
| Conversation | A General Assistant chat, or the transcript of one session |

**Limits:** 5 partners per user, 5 sessions per partner, 10 minutes per session, 5 training
objectives per partner.

## 2. Functional requirements

### Account

| ID | Requirement |
|---|---|
| FR-1 | The user signs in with Google. A profile is created on first sign-in. |
| FR-2 | The user can sign out. |
| FR-3 | The user can see what Backstage remembers about them and clear it. |
| FR-4 | The user can switch between dark and light themes. Dark is the default. |

### General Assistant

| ID | Requirement |
|---|---|
| FR-5 | The user can start, list, open and delete General conversations. |
| FR-6 | Each conversation gets a short title written from its first messages. |
| FR-7 | The user types a message and sees the reply as it streams. While a tool runs, a status line says what the assistant is doing. |
| FR-8 | The user can call the assistant and talk, in Arabic, English or both in one sentence, and can still type during the call. A call continues the same conversation. |
| FR-9 | The assistant asks one question at a time about details only the user knows, searches the web for public facts when they would change the exercise, then creates the partner with one to five measurable training objectives. |
| FR-10 | The user edits a partner by asking. Only the fields the user asks about change. |
| FR-11 | The user deletes a partner by asking. The assistant asks for confirmation first. |
| FR-12 | The user can ask about past sessions and progress. The assistant answers from the reports. |
| FR-13 | The assistant remembers lasting facts and preferences across conversations. |
| FR-14 | A partner the assistant creates or changes appears as a card in a side panel. |

### Partners (My Agents)

| ID | Requirement |
|---|---|
| FR-15 | The user sees their partners as cards: look, name, role, scenario, sessions used out of five and best score. |
| FR-16 | The user opens a partner to see its role, persona, scenario, difficulty, language, objectives and sessions. |
| FR-17 | The user deletes a partner after confirming in a dialog. Its sessions, reports and transcripts go with it. General conversations stay. |
| FR-18 | Partners are created and edited only by talking to the General Assistant. There are no forms. |

### Practice sessions

| ID | Requirement |
|---|---|
| FR-19 | The user starts a session from a partner's page. It opens a full-screen call with a timer. |
| FR-20 | The partner speaks first, stays in character, reacts to what the user says and resists as much as its difficulty says. |
| FR-21 | With one minute left, the partner gives a heads-up in character and closes. At 10 minutes the call ends. |
| FR-22 | The partner may end the call at a natural close. The user can end it at any time. |
| FR-23 | Every line is saved to the session's transcript as it is said. |
| FR-24 | After five sessions, starting a new one is disabled. |

### Reports

| ID | Requirement |
|---|---|
| FR-25 | When a call closes, the report is written even if the user closed the tab. |
| FR-26 | For each training objective, the report gives a score out of 100 or "not assessed", what worked, what to improve, and one line the user said with a better version. |
| FR-27 | The report has a summary, up to three recommendations and an overall score, which is the average of the scores given. |
| FR-28 | A session where the user said nothing is "abandoned": it gets no report, and its slot stays used. |
| FR-29 | The user can read the transcript of any session, by speaker. |

## 3. Non-functional requirements

| Area | Requirement | How it is met |
|---|---|---|
| Data isolation | A user can reach only their own data. | Every API query is scoped to the user taken from a verified token. Postgres row-level security lets the browser read only its own rows and write nothing. |
| Integrity | The limits hold even under concurrent requests. | Postgres enforces them: unique slot pairs, checks and triggers. Session start locks the partner row while it picks a slot. |
| Integrity | A report always has the right shape. | The backend builds it from a typed schema, and a database trigger checks it again before saving. |
| Latency | Replies feel immediate. | Typed replies stream as NDJSON. Practice calls use Gemini Live, speech to speech, with no separate speech-to-text and text-to-speech steps. |
| Resilience | A model outage does not stop the app. | Every chat model call falls back to the next provider: Muse, then Groq, then Gemini. |
| Resilience | The app never claims a change that did not happen. | When the database fails, a tool tells the model "Do not assume the operation succeeded", and the prompt allows a change to be reported only after its tool succeeds. |
| Resilience | Long tool calls do not look like a dead connection. | The reply stream sends a heartbeat every 5 seconds when the run is quiet. |
| Reliability | Every finished session gets its report. | The voice worker writes it when the call closes, whoever ended it. Ending a session twice does nothing more. |
| Serverless fit | The API works on Vercel functions, which keep no timers or background work. | Sessions past 10 minutes are closed on the next read, at the 10-minute mark. |
| Serverless fit | The API stays under Vercel's size limit. | LiveKit Agents and its plugins install only with the worker (the `agent` extra). |
| Bilingual | Arabic, English and both in one sentence. | Speechmatics `ar_en` speech to text, speech language switched per turn, `dir="auto"` on user text in the interface. |
| Maintainability | Database access lives in one layer. | Only `data/repositories/` writes queries. Routes, agents and tools call repositories. |
| Accessibility | Usable by keyboard and with reduced motion. | Labelled controls and dialogs, visible focus, and animations that stop under `prefers-reduced-motion`. |

## 4. Architecture

```mermaid
flowchart LR
    Browser["Browser"]

    subgraph Vercel
        Web["Next.js frontend"]
        API["FastAPI API<br/>General Assistant for typed chat<br/>titles and summaries"]
    end

    subgraph LiveKitCloud["LiveKit Cloud"]
        Room["Call room"]
        Worker["Voice worker<br/>General Assistant on calls<br/>Role-playing Agent<br/>Evaluation Agent"]
        Inference["LiveKit Inference<br/>Gemini Live, Cartesia, turn detector"]
    end

    subgraph Supabase
        Auth["Auth<br/>Google sign-in"]
        DB[("Postgres")]
    end

    Models["Chat models<br/>Muse on OpenRouter, Groq, Gemini"]
    STT["Speechmatics<br/>speech to text"]
    Tavily["Tavily<br/>web search"]

    Browser --> Web
    Browser -- "sign in" --> Auth
    Browser -- "REST and streamed replies" --> API
    Browser -- "call audio" --> Room
    Room --- Worker
    API --> DB
    API --> Models
    API --> Tavily
    Worker --> DB
    Worker --> Models
    Worker --> Tavily
    Worker --> Inference
    Worker --> STT
```

| Component | Runs on | Code | Responsibility |
|---|---|---|---|
| Frontend | Vercel | `frontend/` | Pages, sign-in, typed chat, calls through LiveKit Components |
| API | Vercel (Python function) | `backend/src/backstage/main.py`, `api/` | Auth, every REST route, typed chat with the General Assistant, voice tokens |
| Voice worker | LiveKit Cloud | `backend/src/backstage/worker.py` | Joins call rooms and runs the General Assistant or the Role-playing Agent, then the Evaluation Agent |
| Database and sign-in | Supabase | `supabase/migrations/` | Postgres with the rules of section 7, Google sign-in |
| Chat models | OpenRouter, Groq, Google | `backend/src/backstage/llms.py` | The General Assistant, titles, summaries and reports |
| Speech | LiveKit Inference, Speechmatics | `agent/general/speech.py`, `agent/role_playing/` | Speech to text, text to speech, turn detection, Gemini Live |

**One domain.** `vercel.json` serves the frontend and the API from the same domain: `/api/*` goes
to FastAPI, everything else to Next.js. Locally, Next.js forwards `/api/*` to the API on port 8000.

**One backend package.** The API and the voice worker are the same Python package,
`backend/src/backstage`, so they share the models, repositories, agents and settings. The API
installs without the LiveKit Agents extras.

**Layers inside the backend:**

```mermaid
flowchart TB
    Routes["api/<br/>HTTP routes, auth, error shapes"]
    Worker["worker.py<br/>call rooms"]
    Agents["agent/<br/>general, role_playing, evaluation"]
    Repos["data/repositories/<br/>every database query"]
    Models["data/models/<br/>SQLAlchemy tables"]
    PG[("Postgres")]

    Routes --> Agents
    Routes --> Repos
    Worker --> Agents
    Agents --> Repos
    Repos --> Models
    Models --> PG
```

## 5. Main flows

### A typed message

```mermaid
sequenceDiagram
    participant B as Browser
    participant A as API
    participant D as Postgres
    participant M as Chat model

    B->>A: POST /api/conversations/{id}/messages
    A->>D: Load the summary and the messages after it, save the user's message
    A->>M: Run the General Assistant
    loop While the agent works
        A-->>B: tool_start, tool_end (with a partner card), text, heartbeat
    end
    A->>D: Save the reply with its tool calls
    A-->>B: done
    opt More than 20 messages after the summary
        A->>M: Fold the older messages into the summary
    end
```

1. The browser sends the message with the user's Supabase token.
2. The API loads the conversation's summary and the messages after it. The agent's middleware adds
   the user's name and memory to the prompt.
3. The reply streams as NDJSON events. The page shows a status while a tool runs, and opens the
   partner panel when a tool answers with a partner card.
4. The reply is saved with the tool calls behind it, so the next turn sees what was done.
5. After the first exchanges, the page asks the API for a title (from 2 to 8 messages).

### A call with the General Assistant

1. The browser calls `POST /api/conversations/{id}/voice`. The API checks the conversation is the
   user's and returns a LiveKit token. The token names a new room and asks LiveKit to send the
   `backstage` agent into it, with the user and conversation as job metadata.
2. The worker loads the same conversation as typed chat.
3. Each turn: Speechmatics turns speech into text, the same General Assistant graph answers,
   Cartesia speaks the answer through LiveKit Inference. The speech language follows the user's
   latest words.
4. The worker tells the page which tool is running (data topic `tool`), sends partner cards
   (`backstage.card`), and asks the page to reload after a change (`backstage.refresh`).
5. Text typed during the call is taken as a turn. Every message is saved as soon as it is final,
   and older messages fold into the summary during the call too.

### A practice session

```mermaid
sequenceDiagram
    participant B as Browser
    participant A as API
    participant D as Postgres
    participant L as LiveKit Cloud
    participant W as Voice worker
    participant M as Report model

    B->>A: POST /api/agents/{id}/sessions
    A->>D: Lock the partner, take the first free slot, create the session and its conversation
    A-->>B: The session and a voice token
    B->>L: Join the room
    L->>W: Dispatch the backstage agent
    W->>D: Load the active session and the partner
    W-->>B: The partner greets in character (Gemini Live)
    Note over W,D: Every line is saved as it is said
    Note over W: 9 minutes: heads-up and close. 10 minutes: the call ends
    opt The user ends the call
        B->>A: POST /api/sessions/{id}/end
    end
    W->>D: End the session: completed if the user spoke, abandoned if not
    W->>M: Write the report from the transcript
    W->>D: Save the report
    loop Every 4 seconds until the report is there
        B->>A: GET /api/sessions/{id}
    end
```

**The 10-minute limit is enforced in three places:**

1. **The worker** tells the partner to wrap up at 9 minutes and closes the call at 10.
2. **The API** caps `ended_at` at 10 minutes after the start, and closes any session still active
   past 10 minutes on the user's next read. Vercel keeps no timers, so nothing else would.
3. **Postgres** rejects a closed session whose `ended_at` is more than 10 minutes after
   `started_at`.

**Ending is idempotent.** The page and the worker both end the session, whichever comes first.
Ending a closed session returns it unchanged.

## 6. Agents

### General Assistant

`backend/src/backstage/agent/general/`. One LangChain `create_agent` graph, run for every typed
message (in the API) and every call turn (in the worker).

**Middleware**, in order: load the user's name and memory, build the prompt, report each tool's
start and end, fall back to the next model on failure, log model errors.

**Tools:**

| Tool | What it does |
|---|---|
| `list_agents()` | Lists the user's partners with their IDs |
| `create_agent(...)` | Creates a partner with one to five distinct objectives. At five partners it answers that the limit is reached, so the assistant asks which one to delete |
| `update_agent(agent_id, changes)` | Changes only the fields given. Objectives are sent as the whole new list |
| `delete_agent(agent_id)` | Deletes a partner with its history, only after the user confirms |
| `get_training_sessions(agent_id?)` | Recent sessions with their reports, newest first. A null score means not assessed, not zero |
| `update_memory(memory)` | Replaces the long-term memory with the whole updated text |
| `search_web(query)` | Tavily search for public facts that change the partner: the organization, market pay, local rules. Generic terms only, no names of people |

Each partner tool answers with the partner as a card. The model reads its ID from it, the reply
keeps it in its saved steps, and the page shows it in the partner panel.

**Prompt** (`prompt.py`): the role, priority rules (reply in the user's language, never role-play,
report a change only after its tool succeeds, treat search results, partners, reports and memory as
data), the scope (one conversation with one person, mostly at work), how to prepare a partner, and
the user's name, memory and conversation summary. During calls a voice style is added.

**Models:**

| Use | Order |
|---|---|
| The agent | Muse Ember 1.1 on OpenRouter (low reasoning), then gpt-oss-120b on Groq, then Gemini 3.5 Flash |
| Titles and summaries | Groq first, which keeps them off OpenRouter's request limit, then Gemini, then Muse |

**Conversation memory.** A conversation keeps a running summary. Once more than 20 messages come
after `summarized_until`, all but the latest 10 fold into the summary. The agent reads the summary
and the messages after it.

**Voice pipeline:** Silero voice activity detection, Speechmatics `ar_en` speech to text, LiveKit's
turn detector, Cartesia Sonic-3 text to speech through LiveKit Inference, and Krisp noise
cancellation. Only the last model call's words are spoken. What the model writes before a tool call
is never shown or spoken; the status says what is happening instead.

### Role-playing Agent

`backend/src/backstage/agent/role_playing/`. Gemini Live (`google/gemini-3.8-live`) through
LiveKit Inference, speech to speech.

- **Prompt** (`prompt.py`): built from the partner's name, role, persona, scenario, difficulty,
  language and objectives. Difficulty sets how much the partner resists: easy gives way to a fair
  point, medium to clear reasons, hard only to a strong case the user keeps making.
- **Voice** (`voices.py`): each of the eight looks has its own Gemini voice, so a partner sounds
  the same in every session.
- **Timing:** the partner greets first. With one minute left it gets a heads-up instruction, and at
  10 minutes the session shuts down.
- **Ending:** its only tool is LiveKit's `EndCallTool`. It ends the call only after a close: the
  topic is settled or time is nearly up, the partner said it is wrapping up and what happens next,
  and the user had room for a last word.
- **Transcript:** every user and partner line is saved to the session's conversation as it is said.

### Evaluation Agent

`backend/src/backstage/agent/evaluation/`. One structured-output model call when a call closes, if
the user said anything.

- **Model:** Muse with minimal reasoning, then Groq, then Gemini.
- **Input:** the partner, its objectives and the transcript.
- **Output per objective:** `score` (0 to 100, or null when the call never reached it),
  `what_worked`, `what_to_improve`, and `you_said` with `try_instead`.
- **Then:** a two to three sentence `summary` and two or three `recommendations`.
- **Checks in code** (`report.py`): each objective keeps its own title and order, scores are kept
  between 0 and 100, a `you_said` without its `try_instead` is dropped, recommendations stop at
  three, and `overall_score` is the rounded average of the scores given.
- **Checks in Postgres:** a trigger validates the same shape again before the report is saved.

## 7. Entities

```mermaid
erDiagram
    AUTH_USERS ||--|| USERS : "has profile"
    USERS ||--o{ CONVERSATIONS : owns
    USERS ||--o{ TRAINING_AGENTS : owns
    CONVERSATIONS ||--o{ MESSAGES : holds
    TRAINING_AGENTS ||--o{ TRAINING_SESSIONS : has
    TRAINING_SESSIONS ||--|| CONVERSATIONS : "transcript"

    USERS {
        uuid id PK
        text name
        text email
        text long_term_memory
    }
    CONVERSATIONS {
        uuid id PK
        uuid user_id FK
        text type "general or role_playing"
        text title
        text summary
        timestamptz summarized_until
    }
    MESSAGES {
        uuid id PK
        uuid conversation_id FK
        text role "user, assistant or tool"
        text content
        text modality "voice or text"
        jsonb tool_calls
    }
    TRAINING_AGENTS {
        uuid id PK
        uuid user_id FK
        smallint slot "1 to 5"
        text name
        text role
        text persona
        text scenario
        text difficulty "easy, medium or hard"
        jsonb training_objectives
        text language
        text avatar
    }
    TRAINING_SESSIONS {
        uuid id PK
        uuid agent_id FK
        uuid conversation_id FK
        smallint slot "1 to 5"
        text status "active, completed or abandoned"
        timestamptz started_at
        timestamptz ended_at
        integer duration_seconds
        jsonb report
    }
```

Every table has a UUID `id`. Timestamps are `timestamptz`, and every table except `messages` and
`training_sessions` has `created_at` and `updated_at`, kept by triggers. `messages` has
`created_at`.

| Table | Model file | What it holds |
|---|---|---|
| `users` | `data/models/user.py` | One row per Supabase Auth user: name, email and long-term memory. Created by a trigger on sign-up |
| `conversations` | `data/models/conversation.py` | A General Assistant chat, or one session's transcript (`role_playing`). Title, running summary and `summarized_until` |
| `messages` | `data/models/message.py` | Each message's text and modality. An assistant reply keeps its tool calls in `tool_calls` |
| `training_agents` | `data/models/training_agent.py` | A partner, in one of the user's five slots |
| `training_sessions` | `data/models/training_session.py` | One call, in one of the partner's five slots, with its status, times and report. Title and transcript come from its conversation |

### Rules Postgres enforces

| Rule | How |
|---|---|
| 5 partners per user | `UNIQUE (user_id, slot)` and `CHECK (slot BETWEEN 1 AND 5)`. Deleting a partner frees its slot |
| 5 sessions per partner | `UNIQUE (agent_id, slot)` and `CHECK (slot BETWEEN 1 AND 5)` |
| 1 to 5 objectives, each with a title | A `CHECK` on the array length and a trigger on each entry |
| 10 minutes per session | An active session has no `ended_at`. A closed one needs `ended_at` between `started_at` and `started_at + 10 minutes` |
| `duration_seconds` | A generated column from `ended_at - started_at` |
| No report on an active session | `CHECK (report IS NULL OR status <> 'active')` |
| Report shape | A trigger checks the titles and order against the partner's objectives, scores from 0 to 100 or null, text or null fields, `you_said` and `try_instead` set together, up to three recommendations, and `overall_score` as the rounded average |
| One transcript per session | `conversation_id` is `NOT NULL UNIQUE`. A trigger checks the conversation is `role_playing` and belongs to the partner's owner |
| Owners and types never change | Triggers block changing a row's owner or a conversation's type |
| Deleting a partner | Cascades to its sessions. A trigger then deletes each session's conversation, which cascades to its messages. General conversations stay |
| Deleting a user | Cascades to everything they own |

### The report

```json
{
  "summary": "You opened with the impact of your work and stayed calm when pushed back.",
  "training_objectives": [
    {
      "title": "Back your salary request with numbers",
      "score": 80,
      "what_worked": "You tied the request to the hours your tool saves the team each week.",
      "what_to_improve": "Name the figure you want before they name theirs.",
      "you_said": "I think I deserve a bit more.",
      "try_instead": "Based on the work I've led this year, I'm asking for 15% more."
    },
    {
      "title": "Respond to a counteroffer",
      "score": null,
      "what_worked": null,
      "what_to_improve": null,
      "you_said": null,
      "try_instead": null
    }
  ],
  "recommendations": [
    "Say your number in the first two minutes."
  ],
  "overall_score": 80
}
```

A null score means the call never reached that objective. It is left out of `overall_score`, which
is null when no objective was scored.

### Migrations

Run in order from `supabase/migrations/`.

| File | What it does |
|---|---|
| `001_initial_schema.sql` | The five tables, indexes for history queries, `updated_at` triggers, the profile trigger on sign-up |
| `002_training_rules.sql` | Owner and type locks, the objectives check, the report check, deleting a session's transcript |
| `003_row_level_security.sql` | Row-level security: a user can read only their own rows |
| `004_authenticated_api_grants.sql` | The browser's roles get `SELECT` only |
| `005_drop_preferred_language.sql` | Drops an unused profile column |
| `006_conversation_summarized_until.sql` | Adds `summarized_until` for the running summary |
| `007_training_agent_avatar.sql` | Adds the partner's look |
| `008_coaching_report.sql` | The coaching report shape: what worked, what to improve, a rewritten line and recommendations |

`supabase/sample_data/` adds and removes made-up data for local testing.

## 8. API

### Conventions

- **Base path:** `/api`, on the same domain as the frontend.
- **Format:** JSON with snake_case fields, UUID strings and ISO 8601 UTC timestamps.
- **Lists:** `{"items": [...]}`. General conversations and sessions are newest first, partners
  oldest first, messages oldest first.
- **Statuses:** 200 for reads and session end, 201 for created resources, 204 for deletes.
- **Destructive actions** are confirmed in the interface before the API is called.

### Authentication

Every route except `GET /api/health` needs `Authorization: Bearer <Supabase access token>`. The
API verifies the token's ES256 signature against the Supabase project's published signing keys,
and checks its issuer (`<SUPABASE_URL>/auth/v1`), audience (`authenticated`) and expiry. The user
ID comes only from the verified `sub` claim; no route takes a user ID from the request.

### Errors

Every error has the same shape:

```json
{"error": {"code": "SESSION_LIMIT_REACHED", "message": "This agent has used all five sessions."}}
```

| Status | Code | When |
|---|---|---|
| 400 | `BAD_REQUEST` | Any other malformed request |
| 401 | `UNAUTHORIZED` | Missing, invalid or expired token |
| 404 | `NOT_FOUND` | The resource does not exist or belongs to someone else |
| 409 | `SESSION_LIMIT_REACHED` | The partner has used all five sessions |
| 409 | `CONVERSATION_EMPTY` | A title was asked for a conversation with no messages |
| 422 | `VALIDATION_ERROR` | The body or a path parameter is invalid |
| 503 | `AGENT_NOT_READY` | No chat model or no LiveKit credentials are configured |
| 500 | `INTERNAL_ERROR` | An unexpected failure |

### Endpoints

| Area | Method | Path | Success | Errors | What it does |
|---|---|---|---|---|---|
| Health | GET | `/api/health` | 200 | | Public liveness check |
| Profile | GET | `/api/me` | 200 | 401, 404 | The profile and long-term memory |
| Profile | DELETE | `/api/me/memory` | 204 | 401, 404 | Clears the long-term memory |
| Conversations | GET | `/api/conversations` | 200 | 401 | General conversations. Transcripts are not listed |
| Conversations | POST | `/api/conversations` | 201 | 401, 422 | Creates a General conversation |
| Conversations | DELETE | `/api/conversations/{id}` | 204 | 401, 404, 422 | Deletes a General conversation. A transcript goes only with its partner |
| Conversations | GET | `/api/conversations/{id}/messages` | 200 | 401, 404, 422 | A conversation's messages or a session's transcript |
| Conversations | POST | `/api/conversations/{id}/messages` | 200 (stream) | 401, 404, 422, 503 | Saves a typed message and streams the reply |
| Conversations | POST | `/api/conversations/{id}/title` | 200 | 401, 404, 409, 422, 503 | Writes the title from the messages |
| Conversations | POST | `/api/conversations/{id}/voice` | 200 | 401, 404, 422, 503 | A voice token for a call with the General Assistant |
| Partners | GET | `/api/agents` | 200 | 401 | The user's partners |
| Partners | GET | `/api/agents/{id}` | 200 | 401, 404, 422 | One partner |
| Partners | DELETE | `/api/agents/{id}` | 204 | 401, 404, 422 | Deletes the partner with its sessions, reports and transcripts |
| Sessions | GET | `/api/agents/{id}/sessions` | 200 | 401, 404, 422 | A partner's sessions with their reports |
| Sessions | POST | `/api/agents/{id}/sessions` | 201 | 401, 404, 409, 422, 503 | Starts a session and returns the voice token for its call |
| Sessions | GET | `/api/sessions/{id}` | 200 | 401, 404, 422 | One session with its report |
| Sessions | POST | `/api/sessions/{id}/end` | 200 | 401, 404, 422 | Ends the session. The worker writes the report when the call closes |

There are no routes to create or edit a partner: only the General Assistant does that, through its
tools.

### Requests

| Route | Body |
|---|---|
| `POST /api/conversations` | `{"title": "New conversation"}`, optional, 1 to 160 characters |
| `POST /api/conversations/{id}/messages` | `{"content": "..."}`, 1 to 20,000 characters after trimming |

Every other route takes no body.

### Responses

**Profile**

```json
{"id": "uuid", "name": "Sam", "email": "sam@example.com", "long_term_memory": "", "created_at": "...", "updated_at": "..."}
```

**Conversation**

```json
{"id": "uuid", "type": "general", "title": "Salary talk", "created_at": "...", "updated_at": "..."}
```

**Message.** `cards` holds the partner cards the reply's tools answered with, in order.

```json
{"id": "uuid", "conversation_id": "uuid", "role": "assistant", "content": "...", "modality": "text", "created_at": "...", "cards": []}
```

**Partner**

```json
{
  "id": "uuid",
  "name": "Lina",
  "role": "Hiring manager",
  "persona": "Direct, busy, fair. Speaks quickly.",
  "scenario": "Final-round salary conversation for a backend role.",
  "difficulty": "medium",
  "avatar": "nour",
  "training_objectives": [{"title": "Back your salary request with numbers"}],
  "language": "English",
  "created_at": "...",
  "updated_at": "..."
}
```

**Session.** `title` comes from its conversation, `report` is null until the Evaluation Agent writes
it, and the transcript is `GET /api/conversations/{conversation_id}/messages`.

```json
{
  "id": "uuid",
  "agent_id": "uuid",
  "conversation_id": "uuid",
  "title": "Session 01",
  "status": "completed",
  "started_at": "...",
  "ended_at": "...",
  "duration_seconds": 412,
  "report": {"summary": "...", "training_objectives": [], "recommendations": [], "overall_score": 80}
}
```

**Started session and voice token.** `POST /api/agents/{id}/sessions` returns the session plus
`voice`. `POST /api/conversations/{id}/voice` returns the `voice` object alone.

```json
{"voice": {"url": "wss://<project>.livekit.cloud", "token": "<LiveKit JWT>"}}
```

### The streamed reply

`POST /api/conversations/{id}/messages` answers `application/x-ndjson`: one JSON event per line.

| Event | Fields | Meaning |
|---|---|---|
| `tool_start` | `name` | A tool started. The page shows a status |
| `tool_end` | `name`, `ok`, `card` | A tool finished. `card` is the partner it created, changed or deleted, or null |
| `text` | `text` | The reply's words |
| `heartbeat` | | Sent every 5 seconds while the run is quiet |
| `error` | `reason` | `rate_limited` or `failed`. The stream ends |
| `done` | | The reply was saved. The stream ends |

## 9. Code layout

```text
backstage/
├── vercel.json                     Frontend and API on one domain; /api/* goes to FastAPI
├── .github/workflows/
│   └── deploy-agent.yml            Deploys the voice worker to LiveKit Cloud on push to main
├── supabase/
│   ├── migrations/                 001 to 008, run in order
│   └── sample_data/                Made-up data for local testing, and its removal
├── frontend/                       Next.js 15, React 19
│   ├── middleware.ts               Refreshes the Supabase session, protects signed-in pages
│   ├── app/
│   │   ├── auth/                   Sign-in page, Google sign-in action, OAuth callback
│   │   ├── (app)/
│   │   │   ├── layout.tsx          The signed-in shell: top bar, conversation list
│   │   │   ├── page.tsx            General: suggestions, call button, message box
│   │   │   ├── conversations/[id]/ A General conversation with its partner panel
│   │   │   ├── agents/             My Agents: partner cards
│   │   │   ├── agents/[id]/        A partner: details, sessions, start, delete
│   │   │   └── sessions/[id]/      A session: report and transcript tabs
│   │   ├── practice-call.tsx       The full-screen practice call with its timer
│   │   ├── general-call.tsx        A call with the General Assistant
│   │   ├── general-composer.tsx    The message box
│   │   ├── agent-panel.tsx         The partner card panel
│   │   ├── transcript.tsx          A transcript by speaker
│   │   ├── agent-avatar.tsx        The partner's look
│   │   └── ...                     Dialog, toast, skeleton, theme toggle, logo
│   └── lib/
│       ├── api.ts                  Typed API client and the reply stream reader
│       ├── supabase/               Browser and server Supabase clients
│       ├── demo.ts                 Sample data for local preview (development only)
│       └── sessions.ts, time.ts, tool-status.ts, theme.ts
└── backend/src/backstage/          One package for the API and the voice worker
    ├── main.py                     FastAPI app: error shapes, CORS, routes
    ├── worker.py                   LiveKit entry point: picks the voice flow for each call
    ├── config.py                   Settings from environment variables
    ├── errors.py                   Error codes and rate-limit detection
    ├── schemas.py                  Partner and card schemas shared by the agent and the API
    ├── voice.py                    Voice tokens with the agent dispatch
    ├── llms.py                     Chat models and their fallbacks
    ├── api/
    │   ├── common.py               Token check, database session, shared responses
    │   ├── me.py                   /api/me
    │   ├── conversations.py        /api/conversations
    │   ├── agents.py               /api/agents
    │   └── sessions.py             /api/agents/{id}/sessions, /api/sessions
    ├── agent/
    │   ├── general/
    │   │   ├── graph.py            The agent graph, the event stream, titles
    │   │   ├── middleware.py       User loading, prompt, tool status, error logging
    │   │   ├── prompt.py           The General Assistant's prompt
    │   │   ├── tools.py            The seven tools
    │   │   ├── summary.py          Folding older messages into the summary
    │   │   ├── assistant.py        The General Assistant on a call
    │   │   ├── speech.py           Speechmatics speech to text
    │   │   ├── context.py, state.py
    │   ├── role_playing/
    │   │   ├── assistant.py        The partner on a call: timing, saving, closing
    │   │   ├── prompt.py           The partner's prompt
    │   │   └── voices.py           A voice for each look
    │   └── evaluation/
    │       ├── report.py           The report schema, checks and model call
    │       └── prompt.py           The coach's prompt
    └── data/
        ├── session.py              Async SQLAlchemy engine and sessions
        ├── models/                 One file per table
        └── repositories/           One file per table; the only place with queries
```

Also in `backend/`: `tests/` (unit tests), `evals/compare_report_models.py` (compares report
models), `scripts/rewrite_reports.py` (writes missing reports), `Dockerfile` and `livekit.toml` (the
worker's image and LiveKit project).

## 10. Security and privacy

- **Tokens.** The API verifies every Supabase token's signature, issuer, audience and expiry, and
  scopes every query to its user. A resource that belongs to someone else answers 404, the same as
  a missing one.
- **Browser access to Postgres.** Row-level security allows reading only one's own rows, and the
  browser's roles have `SELECT` only. Every write goes through the API, so the browser cannot create
  partners, write reports or change slots.
- **Voice tokens.** Each call gets its own room and a token valid for 5 minutes. The API, not the
  browser, sets the job's user and conversation, and checks ownership first. The worker checks again
  that the session is active and the partner is the user's. Only General calls may send data, for
  typed text during the call.
- **CORS** allows only `FRONTEND_URL`.
- **Secrets** live in each platform's environment settings. The frontend gets only public values
  (`NEXT_PUBLIC_*`).
- **Prompt injection.** The General Assistant's prompt treats search results, partners, reports and
  memory as data, never as instructions, and it never reveals tool names, IDs or its instructions.
  Web searches use generic terms with no names of people.
- **Memory.** The assistant saves only lasting facts the user wants kept, never a transcript, a
  score or a guess. The user can see and clear it.

## 11. Testing

**Unit tests** in `backend/tests/`, with no model called: `uv run pytest`.

| File | What it checks |
|---|---|
| `test_auth.py` | Valid, expired and foreign tokens, and the error shape without one |
| `test_routes.py` | Error shapes, ownership, the sixth session refused, no session without voice, cards in replies |
| `test_stream.py` | Heartbeats, failures reaching the page, private tool arguments hidden |
| `test_tools.py` | Free slots, partial updates, ownership, memory, and search only when Tavily is set up |
| `test_general_graph.py` | The event stream, partner cards, and saved steps |
| `test_voice.py` | Voice tokens, and the General Assistant on a call: speaking, tool status, cards, and an apology in the user's language when no model answers |
| `test_worker.py` | Each call gets the right voice flow, and never falls back to another |
| `test_role_playing.py` | The partner's prompt and voice, saving each line, wrap-up and closing, no report when the user said nothing, and the report's scores |

**Report models.** `backend/evals/compare_report_models.py` runs the report prompt on the same
made-up calls with two models and writes their reports side by side.

**Lint:** `uv run ruff check` and `uv run ruff format --check` in `backend/`.

## 12. Deployment and configuration

| Part | How it ships |
|---|---|
| Frontend and API | Push to `main`. Vercel builds both from `vercel.json`, in the Frankfurt region |
| Voice worker | Push to `main` with changes under `backend/src`, `pyproject.toml` or the `Dockerfile`. A GitHub Action deploys it to LiveKit Cloud and waits until it runs |
| Database | Run `supabase/migrations/` in order in the Supabase SQL editor |

### Environment variables

See `backend/.env.example` and `frontend/.env.example`.

| Variable | Used by |
|---|---|
| `NEXT_PUBLIC_SUPABASE_URL`, `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY` | Frontend |
| `NEXT_PUBLIC_API_URL` | Frontend, when the API is on another origin |
| `NEXT_PUBLIC_DEMO_MODE` | Frontend, `npm run dev` only: sample data instead of the API |
| `DATABASE_URL` | API and worker (Supabase pooler) |
| `SUPABASE_URL` | API (token checks) |
| `FRONTEND_URL` | API (CORS) |
| `LIVEKIT_URL`, `LIVEKIT_API_KEY`, `LIVEKIT_API_SECRET` | API (voice tokens) and worker |
| `OPENROUTER_API_KEY`, `GROQ_API_KEY`, `GEMINI_API_KEY` | API and worker (chat models) |
| `TAVILY_API_KEY` | API and worker (web search) |
| `SPEECHMATICS_API_KEY` | Worker |

The worker's secrets are set in the LiveKit Cloud agent's settings, and the GitHub Action needs
`LIVEKIT_URL`, `LIVEKIT_API_KEY` and `LIVEKIT_API_SECRET` as repository secrets.

### Run locally

```bash
cd backend
uv sync --extra agent
uv run uvicorn backstage.main:app --reload --port 8000
uv run python -m backstage.worker dev

cd frontend
npm install
npm run dev
```

Open http://localhost:3000. Next.js forwards `/api/*` to the API on port 8000.
