# CareerOS

Human-supervised AI career agent: job discovery, explainable matching, evidence-backed tailored applications, human approval before submission.

## Status

Phase 0 — engineering foundation complete. Phase 1 in progress: candidate domain
models (`backend/app/domain/candidate.py`), resume text extraction
(`backend/app/ingestion/text_extraction.py`), and section detection
(`backend/app/ingestion/sections.py`), parsing into a draft profile
(`backend/app/ingestion/profile_parser.py`), and the end-to-end pipeline
(`backend/app/ingestion/pipeline.py`) done; next persistence.

## Backend (current milestone)

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -e "backend[dev]"
uvicorn app.main:app --app-dir backend --reload
```

`GET /health` returns `{"status": "ok"}`. Logs are structured JSON lines to stdout
(timestamp, level, logger, message); level is set by `LOG_LEVEL` in `.env`
(copy `.env.example` — real `.env` files are git-ignored).

Run tests from `backend/`:

```powershell
python -m pytest
ruff check .
ruff format --check .
```
