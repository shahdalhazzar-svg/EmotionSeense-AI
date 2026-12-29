# EmotionSense AI

Local-first web application for classifying emotions in short **Arabic and English** social-media text using exactly six labels: **Joy, Sadness, Anger, Fear, Surprise, Neutral**. Results describe text expressions; they are not medical or psychological diagnoses.

## Architecture

- **Frontend:** HTML5, CSS3, vanilla JavaScript (no Node.js build step), served as static files by FastAPI (`frontend/`).
- **Backend:** Python, FastAPI, SQLAlchemy 2, Pydantic 2, JWT auth, PBKDF2 password hashing (`backend/app/`).
- **Database:** SQLite at `database/emotionsense.db`, with idempotent versioned migrations (`SCHEMA_VERSION = 4`).
- **Security:** role-based access control (`admin` / `analyst`) enforced on every protected API route and page; strict request schemas reject unexpected fields; user-scoped queries isolate all analysis/history/report/settings data.
- **AI (optional, separate):** PyTorch + Hugging Face Transformers, `FacebookAI/xlm-roberta-base` fine-tuning and lazy inference (`ai_engine/`). Web startup does **not** install or download AI packages/weights.

## Exact Windows startup steps

1. Install 64-bit Python 3.10 or 3.11 (with the `py` launcher or `python` on `PATH`) and extract the project to a writable folder.
2. Double-click `start.bat` (or run `.\start.bat` in PowerShell from the project folder). It:
   - creates `.venv` if missing,
   - copies `.env.example` to `.env` if missing and runs `ensure_secret.py` to generate a unique random `SECRET_KEY`,
   - creates `database/` if missing,
   - installs `requirements-core.txt` if core packages are missing (with a trusted-host retry for local SSL certificate-chain errors),
   - starts `uvicorn backend.app.main:app --host 127.0.0.1 --port 8000`.
3. Open the app at **http://127.0.0.1:8000** and interactive API docs at **http://127.0.0.1:8000/docs**.
4. Register the first account: registration always creates an **Analyst**, never an Administrator.
5. Promote a trusted account to Administrator from a terminal in the project folder:

```powershell
.venv\Scripts\python.exe make_admin.py user@example.com
```

This local CLI updates the account role directly in `database/emotionsense.db`. Once an Administrator exists, all further role changes are made through **Users Management** (`POST/PATCH /api/v1/admin/users`). Do not expose this local development server to the public internet.

`DATABASE_URL` and `MODEL_PATH` default to absolute paths anchored at the project root; `.env.example` leaves them commented out so startup works regardless of the current working directory. Uncomment them in `.env` only if you need custom locations.

## Completed features

- Registration, login, `/auth/me`-authoritative RBAC, protected pages, localized EN/AR validation and auth errors, 401 session-expiry redirect, logout and browser-Back/bfcache guard.
- Profile (name, optional username/phone, validated PNG avatar upload/replace/delete, password change) and user-scoped theme/language preferences.
- Single-text and CSV/TXT bulk analysis (upload validation, text-column selection, results table, formula-safe CSV export), History (search/filter/sort/pagination), Analytics (period filter, distributions, daily trend), Dashboard.
- Reports: date-filtered statistics plus CSV and PDF exports with proper Arabic RTL rendering and CSV formula-injection mitigation; strictly user-scoped.
- Administrator pages: workspace overview (`/admin/overview`), Users Management, Dataset Management (CSV validation diagnostics, source/status tracking), Model Center (versions, job status, logs, safe activation), Activity Logs (search/filter, read-only).
- Arabic RTL / English LTR i18n, light/dark themes, responsive shared workspace navigation; versioned non-destructive SQLite migrations.

## AI setup and downloads (optional)

AI dependencies and weights are deliberately separate so the web app starts without large downloads. Approximate sizes: AI Python packages several hundred MB (PyTorch largest); `FacebookAI/xlm-roberta-base` ~1.1 GB; public datasets a few to tens of MB (exact counts written by the downloader to `datasets/public_emotions.metadata.json`).

Guided one-step path on a machine with working internet:

```powershell
.\download_and_train.bat
```

Manual steps:

```powershell
.venv\Scripts\python.exe -m pip install -r requirements-ai.txt
.venv\Scripts\python.exe -m ai_engine.preprocessing.download_public_datasets --output datasets/public_emotions.csv
.venv\Scripts\python.exe -m ai_engine.training.train --data datasets/public_emotions.csv --epochs 2 --batch-size 2 --output ai_engine/models/active
```

Review `DATASETS.md` for source links, licenses, label mapping, and limitations. For administrator-managed training, upload a canonical CSV in Dataset Management, start a background training job in Model Center, and activate the resulting version. Activation checks `config.json`, `num_labels == 6`, and exact `label_order.json`.

### Dataset CSV format for uploads

UTF-8 CSV with `text,label` columns:

```csv
text,label
"I am so happy today",Joy
"I am worried about the result",Fear
```

Labels must be exactly `Joy`, `Sadness`, `Anger`, `Fear`, `Surprise`, `Neutral`; at least 10 unique examples per class are required for training. Conflicting duplicate texts, unknown labels, and missing classes are flagged for review.

## Known limitations

- **No bundled AI weights or datasets.** `POST /api/v1/analysis` honestly returns **503 `ModelUnavailable`** until a fine-tuned six-class checkpoint is placed in `ai_engine/models/active`; batch/bulk rows return explicit per-row failures with `succeeded: 0`. No mock scores are fabricated and no Accuracy/F1 metrics are claimed until a real training run writes `ai_engine/models/active/metrics.json`.
- **Data caveats:** BRIGHTER Arabic subsets (`arq`, `ary`) have no Neutral class, so Neutral examples come only from English GoEmotions; Arabic Neutral coverage is not represented. BRIGHTER covers specific dialect varieties, GoEmotions is Reddit English, `disgust` is excluded, and mapping multi-label taxonomies to six single-label classes is a documented project decision. Evaluate by language; do not claim equal Arabic/English accuracy.
- **Stateless JWTs** (12 hours by default): logout and password change clear browser tokens but do not revoke already-issued tokens server-side. Without `.env`, the per-process `SECRET_KEY` invalidates existing tokens on server restart (`start.bat` creates a persistent `.env`).
- **Forgot password** is unavailable in this local demo; contact the workspace administrator.
- **Local development only:** HTTPS, rate limiting, secret rotation, backup policy, and a reviewed privacy policy are required before any public deployment.

## Tests

```powershell
.venv\Scripts\python.exe -m pip install pytest httpx
.venv\Scripts\python.exe -m pytest -q
```

Tests cover API startup, registration/login, role protection, account isolation, settings, exports, text preprocessing, and the explicit unavailable-model response; they do not claim model inference passed when no fine-tuned checkpoint is present.

## Local files

- SQLite: `database/emotionsense.db` (gitignored)
- Dataset uploads/downloads: `datasets/`
- Active model: `ai_engine/models/active/`
- Training logs: `training_output/`
- Environment secrets: `.env` (gitignored; never commit)

Do not upload raw user analyses or model files to a public repository.

## Delivery verification

See `DELIVERY_STATUS.md` for the exact local test results and the outstanding external dependency: public data/model downloads must be completed on a machine with working internet before genuine inference metrics can be reported.
