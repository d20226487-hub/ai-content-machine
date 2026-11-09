"""Projects — the business grouping a bulk table belongs to.

Every new bulk table is created inside a project (picked from a searchable
dropdown), which lets the Stats page attribute generation, publishing and
spend per project. Admins and SEO managers maintain the list in
Settings → Projects; anyone can pick from it.

``is_test`` marks projects meant only for test tables (shown with a
"Только для тестов" label everywhere the project is picked). The migration
seeds one such project.
"""
from __future__ import annotations

from sqlalchemy import Boolean, ForeignKey, String, false
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin


class Project(Base, TimestampMixin):
    __tablename__ = "projects"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False, unique=True)
    is_test: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=false()
    )
    created_by_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
