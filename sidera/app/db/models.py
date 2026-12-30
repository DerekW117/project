"""Initial schema shared by the backend, migrations and tests."""
from datetime import datetime
from typing import ClassVar

from sqlalchemy import CheckConstraint, JSON, Column, UniqueConstraint
from sqlmodel import Field, SQLModel


class Row(SQLModel):
    id: int | None = Field(default=None, primary_key=True)


class Watchlist(Row, table=True):
    symbol: str = Field(unique=True)
    name: str
    position: int
    notes: str = ""
    added_at: datetime


class Source(Row, table=True):
    name: str = Field(unique=True)
    kind: str
    url: str
    language: str
    origin: str
    format: str
    enabled: bool = True


class SourceHealth(Row, table=True):
    __tablename__: ClassVar[str] = "source_health"
    source_id: int = Field(foreign_key="source.id")
    fetched_at: datetime
    success: bool
    count: int
    elapsed_ms: int
    error: str | None = None


class NewsItem(Row, table=True):
    __tablename__: ClassVar[str] = "news_item"
    __table_args__ = (UniqueConstraint("source_id", "url"),)
    source_id: int = Field(foreign_key="source.id")
    title: str
    url: str
    published_at: datetime = Field(index=True)
    fetched_at: datetime
    summary: str = ""
    language: str
    symbols: list[str] = Field(default_factory=list, sa_column=Column(JSON, nullable=False))
    markets: list[str] = Field(default_factory=lambda:["全球"], sa_column=Column(JSON, nullable=False))
    embedding: bytes | None = None
    cluster_id: int | None = Field(default=None, foreign_key="event_cluster.id")


class EventCluster(Row, table=True):
    __tablename__: ClassVar[str] = "event_cluster"
    representative_id: int | None = Field(default=None, foreign_key="news_item.id")
    symbols: list[str] = Field(default_factory=list, sa_column=Column(JSON, nullable=False))
    score: float | None = None
    impact_target: str | None = None
    direction: str | None = None
    stars: int | None = None
    scoring_model: str | None = None


class Digest(Row, table=True):
    kind: str
    window_start: datetime
    window_end: datetime
    generated_at: datetime
    body: str
    model: str | None = None
    delivered_at: datetime | None = None


class DigestItem(Row, table=True):
    __tablename__: ClassVar[str] = "digest_item"
    __table_args__ = (UniqueConstraint("digest_id", "rank"), UniqueConstraint("digest_id", "event_id"))
    digest_id: int = Field(foreign_key="digest.id")
    event_id: int = Field(foreign_key="event_cluster.id")
    rank: int
    section: str


class Quote(Row, table=True):
    symbol: str = Field(unique=True)
    price: float
    percent_change: float | None = None
    session: str
    quoted_at: datetime
    source: str


class CalendarEvent(Row, table=True):
    __tablename__: ClassVar[str] = "calendar_event"
    alert_key: str | None = Field(default=None, unique=True)
    alert_data: dict | None = Field(default=None, sa_column=Column(JSON, nullable=True))
    kind: str
    title: str
    symbols: list[str] = Field(default_factory=list, sa_column=Column(JSON, nullable=False))
    starts_at: datetime
    session: str | None = None
    source: str
    confirmed: bool


class Feedback(Row, table=True):
    provenance: str = "unknown"
    __table_args__ = (CheckConstraint("event_id IS NOT NULL OR news_item_id IS NOT NULL", name="feedback_target"),
                      UniqueConstraint("news_item_id","perspective"),)
    perspective: str = "美股"
    event_id: int | None = Field(default=None, foreign_key="event_cluster.id")
    news_item_id: int | None = Field(default=None, foreign_key="news_item.id")
    label: str
    rating: int | None = None
    impact_correct: bool | None = None
    voice_reason: bool | None = None
    audio_path: str | None = None
    transcript: str | None = None
    created_at: datetime


class LLMCall(Row, table=True):
    origin: str | None = None
    cache_hit: int | None = None
    cache_miss: int | None = None
    billing_state: str = "estimated"
    __tablename__: ClassVar[str] = "llm_call"
    task: str
    model: str
    called_at: datetime
    input_tokens: int
    output_tokens: int
    cost: float
    elapsed_ms: int
    success: bool


class Setting(Row, table=True):
    name: str = Field(unique=True)
    value: str | None = None
    encrypted_value: bytes | None = None
    last_four: str | None = Field(default=None, max_length=4)


class ResearchNote(Row, table=True):
    __tablename__: ClassVar[str] = "research_note"
    kind: str
    content: str
    symbols: list[str] = Field(default_factory=list, sa_column=Column(JSON, nullable=False))
    created_at: datetime


class TrainingScore(SQLModel, table=True):
    __tablename__: ClassVar[str] = "training_score"
    news_item_id: int = Field(primary_key=True, foreign_key="news_item.id")
    perspective: str = Field(default="美股", primary_key=True)
    importance: int
    confidence: float
    impact: str
    model: str
    scored_at: datetime


class ScoreAudit(SQLModel, table=True):
    __tablename__ = "score_audit"
    news_item_id: int = Field(primary_key=True, foreign_key="news_item.id")
    perspective: str = Field(primary_key=True)
    reason: str = ""
    failures: int = 0
    representative: int | None = None
