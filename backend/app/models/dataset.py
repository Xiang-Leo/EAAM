"""Published source evidence, kept separate from normalized query fields."""

from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, JSON, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..database import Base


class DatasetRelease(Base):
    __tablename__ = 'dataset_releases'

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(256), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(timezone.utc))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    source_hashes: Mapped[dict] = mapped_column(JSON, nullable=False)
    policies: Mapped[dict] = mapped_column(JSON, nullable=False)
    summary: Mapped[dict] = mapped_column(JSON, nullable=False)


class SampleEvidence(Base):
    __tablename__ = 'sample_evidence'

    sample_id: Mapped[int] = mapped_column(ForeignKey('samples.id', ondelete='CASCADE'), primary_key=True)
    dataset_id: Mapped[str] = mapped_column(ForeignKey('dataset_releases.id'), index=True, nullable=False)
    estimated_year_raw: Mapped[str] = mapped_column(String(256), nullable=False)
    date_status: Mapped[str] = mapped_column(String(64), nullable=False)
    total_fragments: Mapped[int] = mapped_column(Integer, nullable=False)
    classified_fragments: Mapped[int] = mapped_column(Integer, nullable=False)
    flags: Mapped[list] = mapped_column(JSON, nullable=False)
    sheet2: Mapped[dict] = mapped_column(JSON, nullable=False)
    sheet1: Mapped[list] = mapped_column(JSON, nullable=False)

    sample = relationship('Sample', back_populates='evidence')
