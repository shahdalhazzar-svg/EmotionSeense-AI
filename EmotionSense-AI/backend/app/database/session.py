from pathlib import Path
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker, DeclarativeBase
from backend.app.core.config import settings, ROOT

# Resolve relative SQLite URLs against the project root, never the current working
# directory or a parent of the project. SQLite also requires the parent dir to exist.
database_url = settings.database_url
if database_url.startswith('sqlite:'):
    connect_args = {'check_same_thread': False, 'timeout': 30}
    raw_path = database_url.removeprefix('sqlite:///').split('?', 1)[0]
    if (database_url.startswith('sqlite:///') and not database_url.startswith('sqlite:////')
            and raw_path not in (':memory:', '') and not raw_path.startswith('file:')):
        db_path = Path(raw_path)
        if not db_path.is_absolute():
            db_path = (ROOT / db_path).resolve()
            database_url = f'sqlite:///{db_path.as_posix()}'
        db_path.parent.mkdir(parents=True, exist_ok=True)
else:
    connect_args = {}

engine = create_engine(database_url, connect_args=connect_args, future=True)
if database_url.startswith('sqlite'):
    @event.listens_for(engine, 'connect')
    def enable_sqlite_foreign_keys(dbapi_connection, connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute('PRAGMA foreign_keys=ON')
        cursor.execute(f'PRAGMA busy_timeout={connect_args.get("timeout", 30) * 1000}')
        cursor.close()
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)

class Base(DeclarativeBase):
    pass

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
