# JobMatch

Jobs ranked by how well they fit **you**. Build your profile once (upload a CV, it fills itself in). JobMatch pulls fresh jobs every day from public job boards and gives every job a **match %** with the reasons: which of your skills it wants, what you are missing, and whether the seniority and location fit.

![stack](https://img.shields.io/badge/Next.js-16-black) ![stack](https://img.shields.io/badge/FastAPI-Python-059669) ![stack](https://img.shields.io/badge/SQLite%20%7C%20PostgreSQL-db-336791)

## Features

- **CV upload** (PDF, DOCX, TXT): skills, titles, years of experience and location are extracted. Uses Groq (Llama 3.3) if a key is set, otherwise a rule-based parser. Nothing is saved until you review it.
- **Daily job ingestion** from Remotive, Arbeitnow, Remote OK and Jobicy (free public APIs): HTML cleaned, duplicates across boards removed, skills / seniority / required years / region extracted, old jobs expired.
- **Hybrid match score** for every job, without sending jobs to an LLM:

  | Part | Weight | How |
  |---|---|---|
  | Skills | 35% | share of the job's key skills you have (from a 170+ skill taxonomy with aliases) |
  | Overall fit | 30% | embedding similarity, profile vs full job text (local `bge-small` model, free) |
  | Job title | 20% | your target titles vs job title (normalises "Full-Stack Engineer" = "Full Stack Developer") |
  | Experience | 15% | your years vs the job's level / "3+ years" requirement |

  The result is then multiplied by **location fit** (remote region open to your country, or your city for on-site jobs), **job type** and **minimum salary**.
- **Cheap at scale:** all job embeddings sit in one in-memory numpy matrix, so ranking ~60k jobs is one matrix product plus detailed scoring of the best few hundred. The LLM only writes a short "why this fits you" for your **top 5** jobs, cached per profile version, so cost does not grow with the number of jobs.
- Dashboard with search and filters (remote, date, level, job type, minimum match, sort), job detail page with score breakdown, saved / applied tracking, hide jobs you don't want.

## Project structure

```
jobmatch/
├── api/                      FastAPI backend
│   ├── app/
│   │   ├── main.py           app + routers + CORS
│   │   ├── config.py         settings from .env
│   │   ├── models.py         users, profiles, jobs, user_jobs, match_insights, ingest_runs
│   │   ├── routers/          auth, profile (+ CV upload), jobs (matches, detail, status, stats, admin)
│   │   ├── services/
│   │   │   ├── matching.py   scoring engine + in-memory job index
│   │   │   ├── skills.py     skill taxonomy + one-pass regex extraction
│   │   │   ├── embeddings.py fastembed (bge-small) with hash fallback
│   │   │   ├── cv_parser.py  PDF/DOCX text + LLM or rule-based parsing
│   │   │   ├── text.py       HTML cleaning, level/years/region detection
│   │   │   └── llm.py        tiny Groq client
│   │   ├── ingest/           job sources, pipeline, sample jobs
│   │   └── scheduler.py      daily fetch (APScheduler)
│   └── tests/                20 pytest tests
└── web/                      Next.js 16 + Tailwind v4 frontend
    ├── app/                  /, login, signup, onboarding, dashboard, job, saved, profile
    ├── components/           JobCard, MatchRing, ProfileForm, CVUpload, TagInput, ...
    └── lib/                  api client, auth context, formatting
```

## Run it locally

Needs **Python 3.11+** and **Node 20+**. Use two terminals in VS Code (Terminal → New Terminal, then the split button).

**Terminal 1: API**

```bash
cd api
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env        # optional: add GROQ_API_KEY
uvicorn app.main:app --reload --port 8000
```

On first start the API sees an empty database and fetches real jobs in the background (1 to 3 minutes; the first run also downloads the ~130 MB embedding model once). API docs: http://localhost:8000/docs

No internet or just want to try it? Load 28 sample jobs instead:

```bash
python -m app.ingest.pipeline --sample
```

**Terminal 2: web**

```bash
cd web
cp .env.local.example .env.local
npm install
npm run dev
```

Open http://localhost:3000, create an account, upload your CV, save, and you land on your ranked matches.

### Useful commands

```bash
python -m app.ingest.pipeline                       # fetch all sources now
python -m app.ingest.pipeline --sources remotive    # one source
python -m app.ingest.pipeline --reembed             # after changing the embedding model
pytest -q                                           # run tests (from api/)
```

## Configuration (`api/.env`)

| Variable | Default | Notes |
|---|---|---|
| `DATABASE_URL` | `sqlite:///./jobmatch.db` | Postgres in production: `postgresql+psycopg://...` |
| `JWT_SECRET` | dev value | **Change in production** |
| `CORS_ORIGINS` | `http://localhost:3000` | your frontend URL(s) |
| `ADMIN_EMAILS` | empty | who may press "Fetch jobs now". Empty = everyone (local only) |
| `GROQ_API_KEY` | empty | optional, free at console.groq.com |
| `EMBEDDING_BACKEND` | `auto` | `fastembed`, `hash` or `auto` |
| `ENABLED_SOURCES` | all four | comma-separated |
| `JOB_MAX_AGE_DAYS` | `30` | older jobs are hidden |
| `INGEST_HOUR` / `TIMEZONE` | `6` / `Asia/Karachi` | daily fetch time |

## Deploy

**API (Render or Railway)**
1. New Web Service from this repo, root directory `api`.
2. Build: `pip install -r requirements.txt`. Start: `uvicorn app.main:app --host 0.0.0.0 --port $PORT --workers 1`
3. Add a Postgres database (Render, Railway or Neon) and set `DATABASE_URL`, `JWT_SECRET`, `CORS_ORIGINS=https://your-app.vercel.app`, `ADMIN_EMAILS`, `GROQ_API_KEY`.
4. Keep **one worker**: the daily scheduler runs inside the API process. On a free plan that sleeps, set `SCHEDULER_ENABLED=false` and run `python -m app.ingest.pipeline` as a daily cron job instead.

**Web (Vercel)**
1. Import the repo, root directory `web`.
2. Set `NEXT_PUBLIC_API_URL=https://your-api.onrender.com`. Deploy.

## Adding a job source

Add a `parse_x(data)` and `fetch_x(client)` pair in `api/app/ingest/sources.py` that returns the common dict (see `_job()`), register it in `SOURCES`, and add it to `ENABLED_SOURCES`. Write a parser test with a small JSON sample in `tests/test_sources.py`.

## Credits

Job data comes from the public APIs of [Remotive](https://remotive.com), [Arbeitnow](https://www.arbeitnow.com), [Remote OK](https://remoteok.com) and [Jobicy](https://jobicy.com). Every job links back to its original listing, as their terms ask. Respect each source's rate limits (one fetch per day is well within them).
