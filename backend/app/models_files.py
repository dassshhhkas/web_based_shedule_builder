from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base
from .models import new_id, utc_now


class StoredFile(Base):
    """Metadata of an uploaded input file or generated run artifact.

    Kept in a separate module (Backend 1 Week 2) so Week 1 models of other
    backend tracks are not edited. Physical files stay on disk; archiving a
    semester never deletes rows from this table or touches files on disk.
    """

    __tablename__ = "stored_files"
    __table_args__ = (
        Index("ix_stored_files_semester_kind", "semester_id", "kind"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=new_id)
    semester_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("semesters.id", ondelete="CASCADE"), nullable=False, index=True
    )
    run_id: Mapped[str | None] = mapped_column(
        String(64), ForeignKey("runs.id", ondelete="SET NULL"), nullable=True, index=True
    )

    # Logical role: courses | rooms | wishes | pe | data_json | result_json | schedule_xlsx | other
    kind: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    original_name: Mapped[str] = mapped_column(String(255), nullable=False)
    stored_path: Mapped[str] = mapped_column(Text, nullable=False)
    size_bytes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    content_type: Mapped[str | None] = mapped_column(String(255), nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )
