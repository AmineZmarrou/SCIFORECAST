"""Persistance PostgreSQL (SQLAlchemy 2). Les types restent portables pour tester avec SQLite.

Tables :
- research_sessions : paramètres, filtre envoyé, statut, coût, statistiques, doublons et exclusions ;
- papers : métadonnées d'un article, partagées entre sessions (mises à jour à chaque collecte) ;
- session_papers : appartenance d'un article à une session, avec rang et statut d'accès observé
  à cette date (le statut peut changer d'une collecte à l'autre) ;
- jobs : exécution d'une tâche (collecte pour J1) avec statut et erreurs.
"""

import uuid
from datetime import date, datetime, timezone

from sqlalchemy import (
    JSON, Boolean, Date, DateTime, Float, ForeignKey, Integer, String, Text, create_engine, select,
)
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, relationship

from ..collect import CollectionResult


class Base(DeclarativeBase):
    pass


def _now() -> datetime:
    return datetime.now(timezone.utc)


class ResearchSessionRow(Base):
    __tablename__ = "research_sessions"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    query: Mapped[str] = mapped_column(Text)
    filters: Mapped[dict] = mapped_column(JSON)
    cutoff: Mapped[date | None] = mapped_column(Date, nullable=True)  # date de coupure (backtesting, J5)
    source: Mapped[str] = mapped_column(String(32))
    request_filter: Mapped[str] = mapped_column(Text)
    request_params: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(16), index=True)
    partial: Mapped[bool] = mapped_column(Boolean, default=False)
    cost_usd: Mapped[float] = mapped_column(Float, default=0.0)
    stats: Mapped[dict] = mapped_column(JSON)
    errors: Mapped[list] = mapped_column(JSON, default=list)
    duplicates: Mapped[list] = mapped_column(JSON, default=list)
    exclusions: Mapped[list] = mapped_column(JSON, default=list)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    papers: Mapped[list["SessionPaperRow"]] = relationship(back_populates="session", cascade="all, delete-orphan")


class PaperRow(Base):
    __tablename__ = "papers"

    openalex_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    doi: Mapped[str | None] = mapped_column(String(255), index=True, nullable=True)
    title: Mapped[str] = mapped_column(Text)
    publication_year: Mapped[int] = mapped_column(Integer, index=True)
    publication_date: Mapped[str | None] = mapped_column(String(10), nullable=True)
    type: Mapped[str | None] = mapped_column(String(32), nullable=True)
    language: Mapped[str | None] = mapped_column(String(8), nullable=True)
    venue: Mapped[str | None] = mapped_column(Text, nullable=True)
    authors: Mapped[list] = mapped_column(JSON, default=list)
    cited_by_count: Mapped[int] = mapped_column(Integer, default=0)
    abstract: Mapped[str | None] = mapped_column(Text, nullable=True)
    oa_status: Mapped[str | None] = mapped_column(String(16), nullable=True)
    oa_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    pdf_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    license: Mapped[str | None] = mapped_column(String(64), nullable=True)
    version: Mapped[str | None] = mapped_column(String(32), nullable=True)
    landing_page_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_retracted: Mapped[bool] = mapped_column(Boolean, default=False)
    is_pulled: Mapped[bool] = mapped_column(Boolean, default=False)
    is_preprint: Mapped[bool] = mapped_column(Boolean, default=False)
    source: Mapped[str] = mapped_column(String(32))
    source_ids: Mapped[dict] = mapped_column(JSON, default=dict)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class SessionPaperRow(Base):
    __tablename__ = "session_papers"

    session_id: Mapped[str] = mapped_column(ForeignKey("research_sessions.id", ondelete="CASCADE"), primary_key=True)
    paper_id: Mapped[str] = mapped_column(ForeignKey("papers.openalex_id"), primary_key=True)
    rank: Mapped[int] = mapped_column(Integer)
    access_status: Mapped[str] = mapped_column(String(24), index=True)
    related_versions: Mapped[list] = mapped_column(JSON, default=list)
    retrieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    session: Mapped[ResearchSessionRow] = relationship(back_populates="papers")
    paper: Mapped[PaperRow] = relationship()


class JobRow(Base):
    __tablename__ = "jobs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    session_id: Mapped[str] = mapped_column(ForeignKey("research_sessions.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(32))
    status: Mapped[str] = mapped_column(String(16))
    errors: Mapped[list] = mapped_column(JSON, default=list)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


def make_engine(url: str) -> Engine:
    return create_engine(url, pool_pre_ping=True)


def init_db(engine: Engine) -> None:
    """Crée les tables manquantes. Les migrations (Alembic) viendront quand le schéma évoluera."""
    Base.metadata.create_all(engine)


def save_collection(engine: Engine, result: CollectionResult) -> str:
    """Enregistre une collecte dans une seule transaction. Retourne l'identifiant du job."""
    s = result.session
    with Session(engine) as db, db.begin():
        db.add(ResearchSessionRow(
            id=s.id,
            query=s.filters.query,
            filters=s.filters.model_dump(mode="json"),
            source=s.source,
            request_filter=s.request_filter,
            request_params=dict(s.request_params),
            status=s.status,
            partial=s.partial,
            cost_usd=s.cost_usd,
            stats=s.stats.model_dump(mode="json"),
            errors=list(s.errors),
            duplicates=[d.model_dump(mode="json") for d in result.duplicates],
            exclusions=[e.model_dump(mode="json") for e in result.exclusions],
            started_at=s.started_at,
            finished_at=s.finished_at,
        ))
        for p in result.papers:
            db.merge(PaperRow(
                openalex_id=p.openalex_id, doi=p.doi, title=p.title,
                publication_year=p.publication_year, publication_date=p.publication_date,
                type=p.type, language=p.language, venue=p.venue, authors=list(p.authors),
                cited_by_count=p.cited_by_count, abstract=p.abstract, oa_status=p.oa_status,
                oa_url=p.oa_url, pdf_url=p.pdf_url, license=p.license, version=p.version,
                landing_page_url=p.landing_page_url, is_retracted=p.is_retracted, is_pulled=p.is_pulled,
                is_preprint=p.is_preprint, source=p.source, source_ids=dict(p.source_ids),
                updated_at=_now(),
            ))
        db.flush()
        for p in result.papers:
            db.add(SessionPaperRow(
                session_id=s.id, paper_id=p.openalex_id, rank=p.rank,
                access_status=p.access_status.value, related_versions=list(p.related_versions),
                retrieved_at=p.retrieved_at,
            ))
        job = JobRow(session_id=s.id, kind="collect", status=s.status, errors=list(s.errors),
                     started_at=s.started_at, finished_at=s.finished_at)
        db.add(job)
        db.flush()
        return job.id


def session_paper_ids(engine: Engine, session_id: str) -> list[str]:
    with Session(engine) as db:
        rows = db.scalars(
            select(SessionPaperRow.paper_id).where(SessionPaperRow.session_id == session_id).order_by(SessionPaperRow.rank)
        )
        return list(rows)
