# EmotionSense AI — Delivery status

## Local startup (Windows)

Run `start.bat` from the project folder (see `README.md` for exact steps). It creates `.venv`, initializes `.env` with a generated `SECRET_KEY` via `ensure_secret.py`, installs core dependencies only, and serves the app at `http://127.0.0.1:8000` (`/docs` for the API). Promote the first analyst to administrator with `.venv\Scripts\python.exe make_admin.py user@example.com`.

## Implemented in this source package

- Existing EmotionSense dashboard, analysis, analytics and batch pages retained and their side navigation standardized.
- Matching workspace layouts added for History, Reports, Profile, Settings, User Management, Dataset Management, Model Center and Activity Logs.
- Arabic/English translation keys for every static `data-i18n` key in the HTML pages; RTL/LTR and light/dark theme support retained.
- Profile editing, password change, persisted account preferences, user creation/editing/activation/deletion, dataset upload/validation/deletion, background training jobs, model registry/activation and activity log views.
- FastAPI + SQLAlchemy + SQLite backend with JWT, PBKDF2 password hashing, role checks, user-specific analysis data, upload validation and safe local file paths.
- Single and batch inference endpoints; CSV/TXT upload with CSV text-column selection; history search/filter/sort/pagination/details; dashboard statistics; emotion/language distributions; daily activity trends; date-filtered CSV/PDF exports.
- XLM-RoBERTa-base fine-tuning pipeline, source-aware dataset downloader, six-label mapping, duplicate/conflict removal, source-preserved data partitions, class-weighted training, held-out evaluation and per-language metrics.
- Windows startup and AI download/training scripts; README, dataset/license notes, environment example and administrator bootstrap command.
- Final hardening: `/auth/me`-authoritative RBAC with server-enforced role checks on every protected API, strict request schemas (`extra='forbid'`), ephemeral random `SECRET_KEY` fallback (no hardcoded secret), root-anchored SQLite/model paths and confined dataset/checkpoint path checks, idempotent `SCHEMA_VERSION = 4` migrations, scoped Light/Dark + EN/AR (RTL/LTR) preferences, localized loading/empty/error/validation states, and honest 503 `ModelUnavailable` with zero fabricated predictions.

## Executed checks in this environment

- Python compilation: passed.
- Automated API/preprocessing/RBAC tests (`python -m pytest -q tests`): **18 passed** (includes 3 explicit role-tampering, cross-user isolation and admin-only 403 regression tests).
- JavaScript syntax checks with Node's parser: passed.
- Static local HTML/CSS/JS references: 0 broken local references across 14 HTML pages.
- All application HTML pages and `/docs` served successfully through FastAPI TestClient.
- PDF export endpoint returned a valid PDF file signature.
- Batch upload with a selected CSV column was tested. With no fine-tuned model installed, each row correctly returned an explicit failure instead of fabricated emotion scores.

## Not completed or not verifiable in this environment

- Public dataset files were not downloaded here. Attempts to reach Hugging Face and PyPI from the execution environment failed with `Temporary failure in name resolution`.
- The `FacebookAI/xlm-roberta-base` weights were not downloaded, and no fine-tuned checkpoint was trained or bundled. Without weights, `POST /api/v1/analysis` returns 503 `ModelUnavailable` by design; no mock predictions are generated.
- Therefore, no Accuracy, Precision, Recall, Macro F1, per-class F1 or confusion matrix is claimed. The project creates these metrics only after a real local training run.
- Authentication uses stateless 12-hour JWTs (no server-side revocation on logout/password change); without `.env`, the per-process `SECRET_KEY` invalidates tokens on restart. Forgot password is unavailable in this local demo.
- Browser-based visual/responsive QA could not be run in this environment because Chromium navigation was blocked by the execution environment policy. The responsive styles and page markup are included, but final visual confirmation should be done in the user's browser.

## Required final local AI step

On a machine with working access to Hugging Face and package downloads, run `download_and_train.bat`. It installs the optional AI dependencies, downloads the public corpora, reports the actual retained sample counts, downloads XLM-RoBERTa-base (approximately 1.1 GB), fine-tunes the six-class model and writes actual held-out metrics to `ai_engine/models/active/metrics.json`.

The current public sources have a documented limitation: BRIGHTER does not provide a Neutral class, so neutral examples in the merged corpus come from English GoEmotions. Do not claim balanced Arabic Neutral coverage until an appropriately licensed Arabic neutral dataset is added and evaluated.
