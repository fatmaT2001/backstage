# Backstage

Rehearse hard conversations out loud before they happen. Tell Backstage about a conversation that
is coming up, such as a job interview, a salary talk or feedback for a teammate, and it builds a
practice partner who plays the other person. Call the partner, and when the call ends you get a
coaching report on each thing you set out to practice.

**Try it:** https://backstage-fatma.vercel.app/ (sign in with Google)

- Type or talk to the General Assistant, in Arabic, English or both. It asks what it needs, looks
  up public facts when they help, and creates the partner with up to five training objectives.
- Open **My Agents**, pick a partner and press **Start New Session** for a voice call of up to ten
  minutes.
- After the call, the report shows a score for each objective, what worked, what to improve, a
  line you said with a better way to say it, and what to practice next.

## Documentation

| Document | What it covers |
|---|---|
| [`SYSTEM_DESIGN.md`](docs/SYSTEM_DESIGN.md) | Functional and non-functional requirements, architecture, flows, agents, entities, every API route, code layout, security, testing and deployment |

## Stack

| Part | Technology |
|---|---|
| Frontend | Next.js 15, React 19, LiveKit Components |
| API | FastAPI, SQLAlchemy (async) |
| General Assistant | LangChain `create_agent` (LangGraph); Muse Ember 1.1 with Groq and Gemini fallbacks; Tavily web search |
| Practice partner | Gemini Live, speech to speech, through LiveKit Inference |
| Calls with the assistant | LiveKit Agents; Speechmatics speech to text (Arabic and English together), Cartesia text to speech |
| Reports | One structured model call per session |
| Data and sign-in | Supabase (Postgres, Auth) |
| Hosting | Vercel (frontend and API), LiveKit Cloud (voice worker) |

## Repository layout

```text
frontend/            Next.js app
backend/             FastAPI API and the LiveKit voice worker (one package)
supabase/migrations/ Database schema, run in order
docs/                Documentation
```

## Run locally

Copy `backend/.env.example` to `backend/.env` and `frontend/.env.example` to `frontend/.env.local`,
and fill them in. Then:

```bash
cd backend
uv sync --extra agent
uv run uvicorn backstage.main:app --reload --port 8000
uv run python -m backstage.worker dev

cd frontend
npm install
npm run dev
```

Open http://localhost:3000.
