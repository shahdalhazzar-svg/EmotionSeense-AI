from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pathlib import Path
from backend.app.core.config import settings, ROOT
from backend.app.database.session import SessionLocal
from backend.app.database.migrations import init_db
from backend.app.models.entities import ModelVersion
from backend.app.models import entities  # noqa: F401 - register all ORM tables
from backend.app.api.routes import router

# Non-destructive, versioned schema creation/upgrade (never wipes existing data).
init_db()

def restore_active_model_version():
    db = SessionLocal()
    try:
        active = db.query(ModelVersion).filter_by(is_active=True).first()
        if active:
            model_root = (ROOT / 'ai_engine' / 'models').resolve()
            checkpoint = (model_root / active.checkpoint).resolve()
            if model_root in checkpoint.parents and checkpoint.is_dir() and (checkpoint / 'config.json').is_file():
                settings.model_path = str(checkpoint)
    finally:
        db.close()

@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    restore_active_model_version()
    yield

app = FastAPI(
    title=settings.app_name,
    version='1.0.0',
    description='Arabic-English social text emotion analysis. Predictions describe text expressions and are not medical diagnoses.',
    lifespan=lifespan,
)
origins = [x.strip() for x in settings.cors_origins.split(',') if x.strip()]
app.add_middleware(CORSMiddleware, allow_origins=origins, allow_credentials=True, allow_methods=['*'], allow_headers=['*'])
app.include_router(router, prefix='/api/v1')

@app.get('/api')
def api_root():
    return {'name': settings.app_name, 'docs': '/docs', 'api_prefix': '/api/v1'}

frontend = ROOT / 'frontend'
if frontend.exists():
    app.mount('/', StaticFiles(directory=frontend, html=True), name='frontend')
