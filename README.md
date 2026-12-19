# CareerOS

AI-assisted job search tool that finds relevant jobs, explains how they match your profile,
and prepares tailored applications. Nothing is submitted without your review and approval.

Early development. Resume ingestion, profile storage, job discovery, matching,
evidence-backed resume tailoring, and application preparation with human approval are
implemented. Automatic submission is not implemented; approval is required before any
submission can happen.

## Requirements

- Python 3.12+

## Setup

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -e "backend[dev]"
```

Copy `.env.example` to `.env` if you want to change the defaults. SQLite is used by
default; set `DB_HOST`, `DB_NAME`, and `DB_USER` (plus `DB_PASSWORD` if needed) to use
Postgres instead, and install the driver with `pip install -e "backend[postgres]"`.

Start the API:

```powershell
uvicorn app.main:create_app --factory --app-dir backend --reload
```

The API runs at `http://127.0.0.1:8000`. `GET /health` returns `{"status": "ok"}`.

## Tests

Run from `backend/`:

```powershell
python -m pytest
ruff check .
ruff format --check .
```

## Configuration

Settings are read from environment variables or `.env`.

| Variable | Default | Description |
| --- | --- | --- |
| `APP_NAME` | `CareerOS` | Application name |
| `ENVIRONMENT` | `development` | Environment name |
| `LOG_LEVEL` | `INFO` | Log level |
| `DATABASE_URL` | `sqlite+pysqlite:///./storage/careeros.db` | Database connection string |
| `STORAGE_PATH` | `./storage/files` | Directory for uploaded resumes |

To use Postgres, set `DB_HOST`, `DB_NAME`, and `DB_USER` (plus optional `DB_PORT`,
`DB_PASSWORD`, `DB_SSLMODE`); these take precedence over `DATABASE_URL`.

Logs are written to stdout as one JSON object per line.

## API

| Method | Path | Description |
| --- | --- | --- |
| `GET` | `/health` | Health check |
| `POST` | `/api/v1/resumes/upload` | Upload a PDF or DOCX resume (max 5 MB) and create a draft profile |
| `GET` | `/api/v1/resumes` | List uploaded resumes |
| `GET` | `/api/v1/profile` | Get the latest candidate profile |
| `POST` | `/api/v1/profile/confirm` | Confirm all unreviewed profile claims |
| `GET` | `/api/v1/jobs` | List discovered jobs |
| `GET` | `/api/v1/jobs/{id}` | Get one job |
| `POST` | `/api/v1/jobs/discover` | Run enabled job sources and store new listings |
| `POST` | `/api/v1/jobs/{id}/match` | Match a job against the latest profile |
| `POST` | `/api/v1/jobs/{id}/tailor` | Select confirmed evidence and render a reviewable resume draft |
| `POST` | `/api/v1/applications` | Prepare a reviewable application for a job (`{"job_id": ...}`) |
| `GET` | `/api/v1/applications` | List applications, optionally filtered by `job_id` or `status` |
| `GET` | `/api/v1/applications/{id}` | Get one application |
| `POST` | `/api/v1/applications/{id}/approve` | Approve the exact prepared resume for submission |
| `POST` | `/api/v1/applications/{id}/reject` | Reject a prepared application with an optional reason |

## Layout

```text
backend/app/
  api/          HTTP routes and dependencies
  database/     SQLAlchemy models, session, repositories
  domain/       Pydantic domain models and pure logic
  ingestion/    Resume text extraction, section splitting, parsing
  integrations/ Job board adapters (Greenhouse, Lever, Ashby, career pages)
  services/     File storage, resume upload, profile review, discovery, applications
backend/tests/  Unit and API tests
```
