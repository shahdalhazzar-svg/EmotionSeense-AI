from datetime import datetime, timezone
from sqlalchemy import String, Integer, Float, Boolean, DateTime, ForeignKey, Text, JSON, Index, CheckConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship
from backend.app.database.session import Base

def now(): return datetime.now(timezone.utc)
class User(Base):
    __tablename__='users'
    __table_args__=(
        CheckConstraint("role IN ('admin','analyst')", name='ck_users_role'),
    )
    id: Mapped[int]=mapped_column(primary_key=True)
    name: Mapped[str]=mapped_column(String(100))
    email: Mapped[str]=mapped_column(String(254), unique=True, index=True)
    username: Mapped[str|None]=mapped_column(String(30), nullable=True)
    phone_number: Mapped[str|None]=mapped_column(String(30), nullable=True)
    avatar_path: Mapped[str|None]=mapped_column(String(255), nullable=True)
    password_hash: Mapped[str]=mapped_column(String(255))
    role: Mapped[str]=mapped_column(String(20), default='analyst')
    is_active: Mapped[bool]=mapped_column(Boolean, default=True)
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True), default=now)
    analyses: Mapped[list['Analysis']]=relationship(back_populates='user', cascade='all, delete-orphan')
class Analysis(Base):
    __tablename__='analyses'
    id: Mapped[int]=mapped_column(primary_key=True)
    user_id: Mapped[int]=mapped_column(ForeignKey('users.id', ondelete='CASCADE'), index=True)
    text: Mapped[str]=mapped_column(Text)
    language: Mapped[str]=mapped_column(String(10), default='unknown')
    emotion: Mapped[str]=mapped_column(String(20))
    confidence: Mapped[float]=mapped_column(Float)
    probabilities: Mapped[dict]=mapped_column(JSON)
    model_version: Mapped[str]=mapped_column(String(100), default='unavailable')
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True), default=now, index=True)
    batch_id: Mapped[int|None]=mapped_column(ForeignKey('batch_jobs.id', ondelete='SET NULL'), index=True, nullable=True)
    user: Mapped[User]=relationship(back_populates='analyses')
class BatchJob(Base):
    __tablename__='batch_jobs'
    id: Mapped[int]=mapped_column(primary_key=True)
    user_id: Mapped[int]=mapped_column(ForeignKey('users.id', ondelete='CASCADE'), index=True)
    filename: Mapped[str]=mapped_column(String(255))
    total: Mapped[int]=mapped_column(Integer, default=0)
    succeeded: Mapped[int]=mapped_column(Integer, default=0)
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True), default=now)
class Dataset(Base):
    __tablename__='datasets'
    id: Mapped[int]=mapped_column(primary_key=True)
    name: Mapped[str]=mapped_column(String(255))
    path: Mapped[str]=mapped_column(String(500))
    language: Mapped[str]=mapped_column(String(20), default='mixed')
    rows: Mapped[int]=mapped_column(Integer, default=0)
    status: Mapped[str]=mapped_column(String(30), default='uploaded')
    license: Mapped[str|None]=mapped_column(String(255), nullable=True)
    source: Mapped[str|None]=mapped_column(String(255), nullable=True)
    diagnostics: Mapped[dict|None]=mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True), default=now)
class ModelVersion(Base):
    __tablename__='model_versions'
    id: Mapped[int]=mapped_column(primary_key=True)
    name: Mapped[str]=mapped_column(String(150))
    checkpoint: Mapped[str]=mapped_column(String(255))
    version: Mapped[str]=mapped_column(String(80))
    is_active: Mapped[bool]=mapped_column(Boolean, default=False)
    metrics: Mapped[dict|None]=mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True), default=now)
class TrainingRecord(Base):
    __tablename__='training_records'
    id: Mapped[int]=mapped_column(primary_key=True)
    dataset_id: Mapped[int|None]=mapped_column(ForeignKey('datasets.id', ondelete='SET NULL'), nullable=True)
    model_version_id: Mapped[int|None]=mapped_column(ForeignKey('model_versions.id', ondelete='SET NULL'), nullable=True)
    status: Mapped[str]=mapped_column(String(30), default='queued')
    config: Mapped[dict]=mapped_column(JSON, default=dict)
    metrics: Mapped[dict|None]=mapped_column(JSON, nullable=True)
    started_at: Mapped[datetime]=mapped_column(DateTime(timezone=True), default=now)
    finished_at: Mapped[datetime|None]=mapped_column(DateTime(timezone=True), nullable=True)
class ActivityLog(Base):
    __tablename__='activity_logs'
    id: Mapped[int]=mapped_column(primary_key=True)
    user_id: Mapped[int|None]=mapped_column(ForeignKey('users.id', ondelete='SET NULL'), nullable=True, index=True)
    action: Mapped[str]=mapped_column(String(100))
    detail: Mapped[str]=mapped_column(Text, default='')
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True), default=now, index=True)
class UserSetting(Base):
    __tablename__='user_settings'
    id: Mapped[int]=mapped_column(primary_key=True)
    user_id: Mapped[int]=mapped_column(ForeignKey('users.id', ondelete='CASCADE'), unique=True)
    language: Mapped[str]=mapped_column(String(5), default='en')
    theme: Mapped[str]=mapped_column(String(10), default='light')
Index('ix_analysis_user_date', Analysis.user_id, Analysis.created_at)
# Case-insensitive duplicate-email/username prevention enforced by SQLite itself.
Index('uq_users_email_lower', func.lower(User.email), unique=True)
Index('uq_users_username_lower', func.lower(User.username), unique=True)
