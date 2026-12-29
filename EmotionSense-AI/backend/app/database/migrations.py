"""Idempotent, versioned SQLite schema initialization and non-destructive upgrades.

- Fresh databases get the full current metadata (tables, constraints, indexes).
- Existing databases get missing tables/indexes and incremental migrations while
  preserving all existing rows. No drop_all() is ever called here.
"""
from __future__ import annotations

import logging, warnings
from sqlalchemy import Column, String, Table, text, inspect
from sqlalchemy.sql import visitors
from sqlalchemy.sql.schema import Column as SAColumn
from sqlalchemy.exc import SAWarning
from sqlalchemy.engine import Engine
from backend.app.database.session import Base, engine as default_engine
from backend.app.models import entities  # noqa: F401 - register every mapped table

logger = logging.getLogger(__name__)

SCHEMA_VERSION = 4

schema_meta = Table(
    'schema_meta',
    Base.metadata,
    Column('key', String(50), primary_key=True),
    Column('value', String(255), nullable=False),
)


def _get_version(bind: Engine) -> int:
    with bind.connect() as conn:
        row = conn.execute(text("SELECT value FROM schema_meta WHERE key = 'schema_version'")).first()
    try:
        return int(row[0]) if row else 0
    except (TypeError, ValueError):
        return 0


def _set_version(bind: Engine, version: int) -> None:
    with bind.begin() as conn:
        conn.execute(
            text("INSERT INTO schema_meta (key, value) VALUES ('schema_version', :v) "
                 "ON CONFLICT(key) DO UPDATE SET value = excluded.value"),
            {'v': str(version)},
        )


def _migrate_v1(bind: Engine) -> None:
    """Enforce case-insensitive unique emails and bring legacy tables up to date."""
    # Normalize stored casing first so the functional unique indexes can be built.
    # Duplicate case variants are reported, never silently deleted.
    columns = {c['name'] for c in inspect(bind).get_columns('users')}
    with bind.connect() as conn:
        dupes = conn.execute(text(
            'SELECT lower(email) AS normalized, count(*) AS n FROM users '
            'GROUP BY lower(email) HAVING count(*) > 1 LIMIT 5'
        )).fetchall()
        dupe_usernames = conn.execute(text(
            'SELECT lower(username) AS normalized, count(*) AS n FROM users '
            'WHERE username IS NOT NULL GROUP BY lower(username) HAVING count(*) > 1 LIMIT 5'
        )).fetchall() if 'username' in columns else []
    if dupes:
        raise RuntimeError(
            'Cannot upgrade database: duplicate case-insensitive emails exist '
            f'({", ".join(row[0] for row in dupes)}). Merge those accounts manually first.'
        )
    if dupe_usernames:
        raise RuntimeError(
            'Cannot upgrade database: duplicate case-insensitive usernames exist '
            f'({", ".join(row[0] for row in dupe_usernames)}). Merge those accounts manually first.'
        )
    with bind.begin() as conn:
        conn.execute(text('UPDATE users SET email = lower(email) WHERE email != lower(email)'))
        if 'username' in columns:
            conn.execute(text('UPDATE users SET username = lower(username) WHERE username IS NOT NULL AND username != lower(username)'))


def _index_columns(index) -> set[str]:
    """Column names referenced by an Index, including functional expression indexes."""
    return {node.name for expr in index.expressions
            for node in visitors.iterate(expr) if isinstance(node, SAColumn)}


def _ensure_indexes(bind: Engine) -> None:
    """Create any index from current metadata missing on pre-existing tables."""
    # sqlite_master is authoritative here: SQLAlchemy's reflection skips expression-based indexes.
    inspector = inspect(bind)
    table_columns = {}
    if bind.dialect.name == 'sqlite':
        with bind.connect() as conn:
            existing_tables = set(inspector.get_table_names())
            for table_name, table in Base.metadata.tables.items():
                if table_name not in existing_tables:
                    continue
                existing_idx = {r[0] for r in conn.execute(
                    text("SELECT name FROM sqlite_master WHERE type='index' AND tbl_name=:t"), {'t': table_name}
                ).fetchall()}
                cols = table_columns.setdefault(table_name,
                    {c['name'] for c in inspector.get_columns(table_name)})
                for index in table.indexes:
                    if index.name and index.name not in existing_idx and _index_columns(index).issubset(cols):
                        index.create(bind=bind, checkfirst=True)
    else:
        with warnings.catch_warnings():
            warnings.simplefilter('ignore', SAWarning)
            for table_name, table in Base.metadata.tables.items():
                if table_name not in inspector.get_table_names():
                    continue
                existing = {i['name'] for i in inspector.get_indexes(table_name)}
                cols = table_columns.setdefault(table_name,
                    {c['name'] for c in inspector.get_columns(table_name)})
                for index in table.indexes:
                    if index.name and index.name not in existing and _index_columns(index).issubset(cols):
                        index.create(bind=bind, checkfirst=True)


def _migrate_v2(bind: Engine) -> None:
    """Validate foreign-key integrity on legacy data (PRAGMA foreign_keys=ON is set per connection)."""
    if bind.dialect.name != 'sqlite':
        return
    with bind.connect() as conn:
        violations = conn.execute(text('PRAGMA foreign_key_check')).fetchall()
    if violations:
        raise RuntimeError(
            f'Cannot upgrade database: {len(violations)} foreign-key violation(s) found. '
            'Repair orphaned rows before starting the app.'
        )


def _migrate_v3(bind: Engine) -> None:
    """Add Profile columns to existing users tables without touching stored rows."""
    inspector = inspect(bind)
    if 'users' not in inspector.get_table_names():
        return
    existing = {c['name'] for c in inspector.get_columns('users')}
    new_cols = {'username': 'VARCHAR(30)', 'phone_number': 'VARCHAR(30)', 'avatar_path': 'VARCHAR(255)'}
    with bind.begin() as conn:
        for col, ddl_type in new_cols.items():
            if col not in existing:
                conn.execute(text(f'ALTER TABLE users ADD COLUMN {col} {ddl_type}'))
    _ensure_indexes(bind)


def _migrate_v4(bind: Engine) -> None:
    """Add dataset source/diagnostics tracking to existing datasets tables."""
    inspector = inspect(bind)
    if 'datasets' not in inspector.get_table_names():
        return
    existing = {c['name'] for c in inspector.get_columns('datasets')}
    new_cols = {'source': 'VARCHAR(255)', 'diagnostics': 'JSON'}
    with bind.begin() as conn:
        for col, ddl_type in new_cols.items():
            if col not in existing:
                conn.execute(text(f'ALTER TABLE datasets ADD COLUMN {col} {ddl_type}'))


MIGRATIONS = {1: _migrate_v1, 2: _migrate_v2, 3: _migrate_v3, 4: _migrate_v4}


def init_db(bind: Engine | None = None) -> int:
    """Create/upgrade schema safely. Returns the resulting schema version."""
    bind = bind or default_engine
    # checkfirst=True: never alters or drops existing tables/data.
    Base.metadata.create_all(bind=bind, checkfirst=True)
    current = _get_version(bind)
    for version in sorted(MIGRATIONS):
        if version > current:
            logger.info('Applying EmotionSense DB migration v%s', version)
            MIGRATIONS[version](bind)
            current = version
            _set_version(bind, current)
    _ensure_indexes(bind)
    if current != SCHEMA_VERSION:
        _set_version(bind, SCHEMA_VERSION)
        current = SCHEMA_VERSION
    return current


def schema_report(bind: Engine | None = None) -> dict:
    """Introspection helper used by diagnostics/tests."""
    bind = bind or default_engine
    inspector = inspect(bind)
    with bind.connect() as conn, warnings.catch_warnings():
        warnings.simplefilter('ignore', SAWarning)
        master_indexes = {}
        if bind.dialect.name == 'sqlite':
            for name, tbl, sql in conn.execute(text(
                "SELECT name, tbl_name, sql FROM sqlite_master WHERE type='index' AND sql IS NOT NULL"
            )).fetchall():
                master_indexes.setdefault(tbl, []).append((name, bool(sql and 'UNIQUE' in sql.upper()), sql or ''))
        tables = {t: {
            'columns': [c['name'] for c in inspector.get_columns(t)],
            'pk': inspector.get_pk_constraint(t).get('constrained_columns', []),
            'fks': [
                {'from': fk.get('constrained_columns'), 'to': fk.get('referred_table'),
                 'columns': fk.get('referred_columns'), 'ondelete': fk.get('options', {}).get('ondelete')}
                for fk in inspector.get_foreign_keys(t)
            ],
            'unique': [u['column_names'] for u in inspector.get_unique_constraints(t)]
                      + [i['column_names'] for i in inspector.get_indexes(t) if i.get('unique')],
            'indexes': sorted({i['name'] for i in inspector.get_indexes(t)}
                              | {n for n, _, _ in master_indexes.get(t, [])}),
            'expression_unique_indexes': [n for n, uq, s in master_indexes.get(t, []) if uq and 'lower(' in s.lower()],
        } for t in sorted(inspector.get_table_names()) if t != 'sqlite_sequence'}
        fk_on = conn.execute(text('PRAGMA foreign_keys')).scalar()
        fk_check = conn.execute(text('PRAGMA foreign_key_check')).fetchall()
    return {
        'url': bind.url.render_as_string(hide_password=True),
        'schema_version': _get_version(bind),
        'foreign_keys_on': bool(fk_on),
        'foreign_key_violations': len(fk_check),
        'tables': tables,
    }
