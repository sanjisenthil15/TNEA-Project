# TNEA Career Insight Navigator

A comprehensive student-focused career guidance and Tamil Nadu Engineering Admissions (TNEA) counselling navigation platform.

## Overview

**TNEA Career Insight Navigator** empowers engineering aspirants with data-driven college search, cutoff analysis, career interest assessments, personalized recommendations, automated choice list planning, secure certificate storage, and an AI Career Assistant powered by Retrieval-Augmented Generation (RAG).

## Key Features

- **Authentication & Security**: Secure student signup, login, CSRF protection, rate-limited endpoints, session management, and profile customization.
- **Career Assessment & Profiling**: Interactive interest-based assessments to discover personalized engineering career tracks.
- **College Search & Cutoff Analysis**: Multi-year (2023, 2024, 2025) cutoff trends, branch filtering, community-based analysis, and seat matrix insights.
- **Intelligent College Recommendations**: Multi-tier recommendation engine categorized by Dream, Target, Moderate, and Safe colleges.
- **College Comparison**: Side-by-side comparison of engineering institutions across infrastructure, cutoffs, placements, and branches (up to 2 free, up to 5 premium).
- **Interactive Choice List & Planner**: Choice filling strategy builder with priority reordering and admission opportunity classification.
- **AI Career Assistant with RAG**: Semantic retrieval over TNEA guidelines, college directory, and career roadmaps using persistent ChromaDB / TF-IDF vector search and Gemini/OpenAI LLM integration.
- **Counselling Journey & Private Document Vault**: Step-by-step counselling milestone tracker and secure certificate repository backed by private object storage / PostgreSQL persistence.

## Tech Stack

- **Backend**: Python 3.13, Flask, Gunicorn
- **Databases**:
  - **Public College Reference Data**: Read-only SQLite (`database/tnea_reference.db`) containing colleges, branches, and 2023–2025 cutoffs
  - **Persistent Student & User Data**: PostgreSQL via `DATABASE_URL` in production (SQLite `database/tnea.db` fallback for local development)
- **Frontend**: Jinja2, HTML5, CSS3, Bootstrap 5, JavaScript (ES6+)
- **AI & RAG Engine**: OpenAI-compatible Gemini LLM integration with fallback, Persistent ChromaDB + 2048-dim TF-IDF semantic embeddings
- **Private Document Vault**: Supabase Storage private bucket (`SUPABASE_URL` + `SUPABASE_SERVICE_ROLE_KEY`), PostgreSQL blob fallback, or local private disk (`storage/vault/`) in development

## Project Structure

```
TNEA_career_navigator/
├── app.py                        # Main Flask application, security guards, and API routes
├── gunicorn.conf.py              # Production WSGI server settings (1 worker, 4 threads, 120s timeout)
├── render.yaml                   # Render Blueprint deployment configuration
├── requirements.txt              # Python production dependencies
├── .python-version               # Pinned Python runtime (3.13)
├── .env.example                  # Environment variable template (placeholders only)
├── .github/workflows/ci.yml      # GitHub Actions CI quality gate
├── database/
│   ├── tnea_reference.db         # Clean read-only public TNEA college/cutoff reference DB
│   └── vector_db/                # Generated ChromaDB + TF-IDF index (built at deploy time)
├── datasets/                     # Verified TNEA dataset files (CSV)
├── models/                       # AI Assistant, RAG Engine, Career Engine, DB, Vault Storage
├── scripts/
│   ├── build_reference_db.py     # Builds clean database/tnea_reference.db
│   └── ingest_knowledge.py       # RAG vector database ingestion script
├── static/                       # CSS stylesheets, JavaScript files, and UI assets
├── templates/                    # Jinja2 HTML templates
└── storage/vault/                # Local dev document vault directory
```

## Local Development Setup

1. **Clone & Setup Virtual Environment**
   ```bash
   git clone https://github.com/sanjisenthil15/TNEA-Project.git
   cd TNEA-Project
   python -m venv venv
   # Windows: venv\Scripts\activate
   # macOS/Linux: source venv/bin/activate
   pip install -r requirements.txt
   ```

2. **Configure Environment Variables**
   ```bash
   cp .env.example .env
   ```
   Set `SECRET_KEY`, `GEMINI_API_KEY` (and optional `GEMINI_API_KEY_2`, `TAVILY_API_KEY`). Leave `DATABASE_URL` empty to use local SQLite (`database/tnea.db`).

3. **Build Knowledge Index & Run**
   ```bash
   python scripts/ingest_knowledge.py
   python app.py
   ```
   Open `http://127.0.0.1:5000`.

## Running Automated Tests Safely

Tests that modify user tables should always run against an isolated database copy via `TNEA_DB_PATH`:

```bash
cp database/tnea_reference.db /tmp/test_tnea.db
TNEA_DB_PATH=/tmp/test_tnea.db python -m unittest test_production_readiness.py test_regression.py test_compare_limits.py test_premium_flow.py test_document_vault.py -v
```

## Production Deployment (Render + Persistent PostgreSQL & Storage)

- **Build Command**: `pip install -r requirements.txt && python scripts/ingest_knowledge.py`
- **Start Command**: `gunicorn -c gunicorn.conf.py app:app`
- **Health Check Path**: `/health`
- **Auto-Deploy**: Configured via `render.yaml` (`autoDeployTrigger: checksPass` on `main`), so Render deploys automatically only after `.github/workflows/ci.yml` succeeds.

### Required Production Environment Variables
- `FLASK_ENV=production`
- `SECRET_KEY` (generated cryptographically, preserved across deploys)
- `DATABASE_URL` (PostgreSQL connection string from Neon / Supabase)
- `GEMINI_API_KEY` (and optional `GEMINI_API_KEY_2`, `OPENAI_BASE_URL`, `OPENAI_MODEL`, `FALLBACK_AI_MODEL`)
- Optional private object storage for Document Vault: `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, `SUPABASE_VAULT_BUCKET=student-vault` (if omitted, files persist in PostgreSQL `student_document_blobs`)

### Updating & Rollback
- **Future Updates**: Push or merge changes to `main`. GitHub Actions runs the CI test suite; on pass, Render automatically builds and deploys the new commit while preserving PostgreSQL data and private storage objects.
- **Rollback**: In the Render Dashboard -> **Events** / **Deploys**, select the last known healthy deploy and click **Rollback to this deploy** (or `git revert <commit>` on `main`). Because schema initialization is non-destructive (`CREATE TABLE IF NOT EXISTS`), student data in PostgreSQL remains intact.

## License

This project is licensed under the MIT License.
