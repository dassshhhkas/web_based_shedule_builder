from __future__ import annotations

from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def new_id() -> str:
    return uuid4().hex


class Semester(Base):
    __tablename__ = "semesters"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=new_id)
    name: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, index=True)
    is_archived: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now
    )

    wishes: Mapped[list["WishEntry"]] = relationship(
        back_populates="semester", cascade="all, delete-orphan"
    )
    runs: Mapped[list["Run"]] = relationship(
        back_populates="semester", cascade="all, delete-orphan"
    )


class WishEntry(Base):
    __tablename__ = "wish_entries"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=new_id)
    semester_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("semesters.id", ondelete="CASCADE"), nullable=False, index=True
    )

    # Identity fields used by the parser/export format.
    teacher: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    discipline: Mapped[str] = mapped_column(String(500), nullable=False)
    lesson_type: Mapped[str] = mapped_column(String(100), nullable=False)

    # Payload fields (JSON-encoded for SQLite simplicity).
    groups_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    fixed_room: Mapped[str | None] = mapped_column(String(255), nullable=True)
    room_campus: Mapped[str | None] = mapped_column(String(100), nullable=True)
    room_type: Mapped[str | None] = mapped_column(String(100), nullable=True)
    capacity: Mapped[int | None] = mapped_column(Integer, nullable=True)
    equipment_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    grid_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    branch: Mapped[str] = mapped_column(String(100), nullable=False, default="Сокол")
    cannot_reason: Mapped[str] = mapped_column(Text, nullable=False, default="")
    notes: Mapped[str] = mapped_column(Text, nullable=False, default="")

    source: Mapped[str] = mapped_column(String(50), nullable=False, default="manual")  # manual/import
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now
    )

    semester: Mapped[Semester] = relationship(back_populates="wishes")


class Run(Base):
    __tablename__ = "runs"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=new_id)
    semester_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("semesters.id", ondelete="CASCADE"), nullable=False, index=True
    )

    status: Mapped[str] = mapped_column(String(32), nullable=False, default="queued", index=True)
    # queued | running | done | failed

    # Solver options.
    strategy: Mapped[str] = mapped_column(String(64), nullable=False, default="two_phase")
    max_time_sec: Mapped[float] = mapped_column(Float, nullable=False, default=900.0)
    parse_room_occupancy: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    # Input file metadata (original names) and stored paths (relative to storage/run dir).
    courses_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    rooms_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    desires_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    pe_name: Mapped[str | None] = mapped_column(String(255), nullable=True)

    run_dir: Mapped[str | None] = mapped_column(Text, nullable=True)
    data_json_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    result_json_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    schedule_xlsx_path: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Result summary / progress.
    progress_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    lessons_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    warnings_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    unplaced_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    errors_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    solve_time_sec: Mapped[float | None] = mapped_column(Float, nullable=True)
    is_partial: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    semester: Mapped[Semester] = relationship(back_populates="runs")
